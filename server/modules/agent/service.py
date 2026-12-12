"""智能找物核心服务。

先尝试用大模型把自然语言解析成结构化条件（任务 2）；模型未配置、
超时或输出非法时，自动降级为 SQL 规则解析并标记 `degraded=true`（任务 3）。
解析出的硬条件（校区 / 价格 / 关键词）一律由后端 SQL 执行；
`purpose` 只用于文案与后续排序加权，不进入 SQL 过滤。
"""

import json
import re
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from core.response import BizError
from models.agent_session import AgentSession
from models.campus import Campus
from modules.agent import llm
from modules.products.condition import extract_condition

# 排序白名单：只允许枚举值，禁止把用户输入拼进 ORDER BY。
SORT_CLAUSES = {
    "latest": "p.published_at DESC, p.id DESC",
    "price_asc": "p.price ASC, p.id ASC",
    "price_desc": "p.price DESC, p.id DESC",
    "popular": "p.view_count DESC, p.id DESC",
}

# 偏好条件：只用于文案与排序加权，不参与 SQL 过滤（docs/04 第 7.1 节）。
PURPOSE_WORDS = {
    "编程": ("写代码", "敲代码", "编程", "开发"),
    "考研": ("考研", "复习", "四六级", "四级", "六级", "专四", "专八"),
    "设计": ("设计", "画图", "修图", "剪视频"),
    "游戏": ("打游戏", "电竞", "开黑"),
    "日常": ("日常", "宿舍", "生活", "自用"),
}

# 从 query 里剔除的噪音词；先删长词再删短词，避免「不超过」被拆成「不」+「超过」。
STOP_WORDS = (
    "不超过", "不高于", "之内", "以内", "以下", "块钱", "希望", "有没有",
    "一个", "一台", "一件", "二手", "预算", "价格", "左右", "上下", "谢谢",
    "帮我", "我想", "我要", "想要", "只要", "最好", "宿舍", "块钱",
    "找", "的", "要", "想", "用", "元", "块", "个", "台", "件",
)

# missingFields 只允许出现在这个白名单内（docs/04 第 6.2 节）。
MISSING_FIELD_WHITELIST = {"成色", "实拍图", "描述", "校区", "价格"}


@dataclass
class AiCondition:
    keyword: str | None = None
    campus_id: int | None = None
    campus_name: str | None = None
    category_id: int | None = None
    category_name: str | None = None
    price_min: Decimal | None = None
    price_max: Decimal | None = None
    purpose: str | None = None

    def to_dict(self) -> dict:
        return {
            "keyword": self.keyword,
            "campus_id": self.campus_id,
            "campus_name": self.campus_name,
            "category_id": self.category_id,
            "category_name": self.category_name,
            "price_min": self.price_min,
            "price_max": self.price_max,
            "purpose": self.purpose,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AiCondition":
        def to_decimal(value):
            return None if value is None else Decimal(str(value))

        return cls(
            keyword=data.get("keyword"),
            campus_id=data.get("campus_id"),
            campus_name=data.get("campus_name"),
            category_id=data.get("category_id"),
            category_name=data.get("category_name"),
            price_min=to_decimal(data.get("price_min")),
            price_max=to_decimal(data.get("price_max")),
            purpose=data.get("purpose"),
        )


_PRICE_RANGE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:-|~|—|到|至)\s*(\d+(?:\.\d+)?)"
)
_PRICE_MAX_AFTER = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:元|块钱|块)?\s*(?:以内|以下|之内|最多|不超过)"
)
_PRICE_MAX_BEFORE = re.compile(
    r"(?:预算|价格|不超过|不高于|最多|≤|以内|以下|之内)\s*(\d+(?:\.\d+)?)"
)
_PRICE_MIN_BEFORE = re.compile(r"(?:至少|不低于|≥|以上|起)\s*(\d+(?:\.\d+)?)")
_PRICE_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:元|块钱|块)")
_BARE_NUMBER = re.compile(r"(?:^|\s)(\d+(?:\.\d+)?)(?=\s|$|，|。|,|！|？|!)")


def _extract_price(text_q: str) -> tuple[Decimal | None, Decimal | None, str]:
    """识别价格区间 / 上限 / 下限 / 孤立数字，并返回移除价格片段后的文本。"""
    match = _PRICE_RANGE.search(text_q)
    if match:
        return (
            Decimal(match.group(1)),
            Decimal(match.group(2)),
            _PRICE_RANGE.sub(" ", text_q, count=1),
        )

    match = _PRICE_MAX_AFTER.search(text_q)
    if match:
        return (
            None,
            Decimal(match.group(1)),
            _PRICE_MAX_AFTER.sub(" ", text_q, count=1),
        )

    match = _PRICE_MAX_BEFORE.search(text_q)
    if match:
        return (
            None,
            Decimal(match.group(1)),
            _PRICE_MAX_BEFORE.sub(" ", text_q, count=1),
        )

    match = _PRICE_MIN_BEFORE.search(text_q)
    if match:
        return (
            Decimal(match.group(1)),
            None,
            _PRICE_MIN_BEFORE.sub(" ", text_q, count=1),
        )

    match = _PRICE_UNIT.search(text_q)
    if match:
        return (
            None,
            Decimal(match.group(1)),
            _PRICE_UNIT.sub(" ", text_q, count=1),
        )

    for match in _BARE_NUMBER.finditer(text_q):
        # 「27 寸」「2025 版」是商品规格，不是售价；裸数字后接规格单位时跳过。
        suffix = text_q[match.end() :].lstrip()
        if re.match(
            r"(?:寸|英寸|ml|ML|G|GB|键|代|版|款|年|成新)",
            suffix,
        ):
            continue
        return (
            None,
            Decimal(match.group(1)),
            f"{text_q[: match.start()]} {text_q[match.end() :]}",
        )

    return None, None, text_q


def parse_query(query: str, campuses: list[dict]) -> AiCondition:
    """把自然语言按规则解析为结构化条件（任务 1 的 SQL 版解析器）。"""
    cond = AiCondition()
    text_q = query.strip()

    # 1. 校区硬条件：命中校区全称或简称。
    for campus in campuses:
        for token in (campus.get("name"), campus.get("short_name")):
            if token and token in text_q:
                cond.campus_id = campus["id"]
                cond.campus_name = campus.get("name")
                text_q = text_q.replace(token, " ")
                break
        if cond.campus_id is not None:
            break

    # 2. 价格硬条件，同时把价格片段从文本中移除，避免污染关键词。
    price_min, price_max, text_q = _extract_price(text_q)
    cond.price_min = price_min
    cond.price_max = price_max

    # 3. 用途偏好：只用于解释文案与排序加权。
    for purpose, words in PURPOSE_WORDS.items():
        for word in words:
            if word in text_q:
                cond.purpose = purpose
                text_q = text_q.replace(word, " ")
                break
        if cond.purpose:
            break

    # 4. 关键词：剔除噪音词、残余数字与标点后剩余的中英文。
    for word in STOP_WORDS:
        text_q = text_q.replace(word, " ")
    text_q = re.sub(r"\d+", " ", text_q)
    text_q = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text_q, flags=re.UNICODE)
    keyword = re.sub(r"\s+", " ", text_q).strip()
    cond.keyword = keyword or None
    return cond


def escape_like(value: str) -> str:
    """转义 LIKE 通配符；MySQL 默认转义字符为反斜杠。"""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _base_where(cond: AiCondition) -> tuple[str, dict]:
    clauses = ["p.status = 'on_sale'"]
    params: dict = {}

    if cond.campus_id is not None:
        clauses.append("p.campus_id = :campus_id")
        params["campus_id"] = cond.campus_id
    if cond.category_id is not None:
        clauses.append("p.category_id = :category_id")
        params["category_id"] = cond.category_id
    if cond.price_min is not None:
        clauses.append("p.price >= :price_min")
        params["price_min"] = cond.price_min
    if cond.price_max is not None:
        clauses.append("p.price <= :price_max")
        params["price_max"] = cond.price_max
    if cond.keyword:
        pattern = "%" + escape_like(cond.keyword) + "%"
        clauses.append("(p.title LIKE :kw OR COALESCE(p.description, '') LIKE :kw)")
        params["kw"] = pattern

    return " AND ".join(clauses), params


def search_products(
    db: Session,
    cond: AiCondition,
    page: int,
    page_size: int,
    sort: str,
) -> tuple[list[dict], int]:
    where_sql, where_params = _base_where(cond)
    order_sql = SORT_CLAUSES.get(sort, SORT_CLAUSES["latest"])

    count_sql = f"""
        SELECT COUNT(*) AS cnt
        FROM product p
        JOIN campus c ON c.id = p.campus_id
        JOIN category cat ON cat.id = p.category_id
        WHERE {where_sql}
    """
    total = int(db.execute(text(count_sql), where_params).scalar_one())

    rows_sql = f"""
        SELECT p.id, p.title, p.price, p.status, p.campus_id, p.category_id,
               p.support_mail, p.published_at, p.view_count, p.attributes, p.description,
               c.name AS campus_name, c.short_name AS campus_short_name,
               cat.name AS category_name,
               (SELECT pi.url
                FROM product_image pi
                WHERE pi.product_id = p.id
                ORDER BY pi.sort_no ASC, pi.id ASC
                LIMIT 1) AS cover_url
        FROM product p
        JOIN campus c ON c.id = p.campus_id
        JOIN category cat ON cat.id = p.category_id
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT :limit OFFSET :offset
    """
    rows_params = dict(where_params)
    rows_params["limit"] = page_size
    rows_params["offset"] = (page - 1) * page_size
    rows = db.execute(text(rows_sql), rows_params).mappings().all()
    return [dict(row) for row in rows], total


def _safe_attributes(value) -> dict:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError):
        return {}


def fmt_money(value) -> str:
    text_value = format(Decimal(str(value)), "f")
    if "." in text_value:
        text_value = text_value.rstrip("0").rstrip(".")
    return text_value


def _explain(row: dict, attrs: dict, missing: list[str]) -> str:
    text = f"{row['title']}，价格 {fmt_money(row['price'])} 元，在{row['campus_short_name']}校区"
    text += "，支持邮寄" if row["support_mail"] else "，仅面交"
    if missing:
        text += f"；未填{'、'.join(missing)}，建议先问清"
    return (text + "。")[:60]


def build_cards(rows: list[dict], cond: AiCondition) -> list[dict]:
    cards: list[dict] = []
    for row in rows:
        attrs = _safe_attributes(row.get("attributes"))
        condition = extract_condition(attrs)

        missing: list[str] = []
        if condition is None:
            missing.append("成色")
        if not row.get("cover_url"):
            missing.append("实拍图")
        if not row.get("description"):
            missing.append("描述")
        missing = [m for m in missing if m in MISSING_FIELD_WHITELIST]

        matched: list[str] = []
        if cond.price_max is not None:
            matched.append(f"{fmt_money(cond.price_max)}元以内")
        if row.get("campus_short_name"):
            matched.append(row["campus_short_name"])
        if condition:
            matched.append(condition)
        if cond.keyword and cond.keyword in (row.get("title") or ""):
            matched.append(cond.keyword)

        cards.append(
            {
                "productId": row["id"],
                "title": row["title"],
                "price": float(row["price"]),
                "coverUrl": row.get("cover_url"),
                "campusId": row["campus_id"],
                "campusName": row["campus_name"],
                "campusShortName": row["campus_short_name"],
                "supportMail": bool(row["support_mail"]),
                "status": row["status"],
                "matchedTags": list(dict.fromkeys(matched)),
                "missingFields": missing,
                "explanation": _explain(row, attrs, missing),
            }
        )
    return cards


def _build_condition_tags(cond: dict) -> list[dict]:
    tags: list[dict] = []
    if cond.get("keyword"):
        tags.append({"key": "keyword", "label": f"关键词：{cond['keyword']}", "value": cond["keyword"]})
    if cond.get("campus_id"):
        label = cond.get("campus_name") or f"校区{cond['campus_id']}"
        tags.append({"key": "campus", "label": label, "value": str(cond["campus_id"])})
    if cond.get("price_max") is not None:
        tags.append({"key": "priceMax", "label": f"预算≤{fmt_money(cond['price_max'])}元", "value": fmt_money(cond["price_max"])})
    if cond.get("category_id"):
        label = cond.get("category_name") or f"分类{cond['category_id']}"
        tags.append({"key": "category", "label": label, "value": str(cond["category_id"])})
    if cond.get("purpose"):
        tags.append({"key": "purpose", "label": f"用途：{cond['purpose']}", "value": cond["purpose"]})
    return tags


def _build_raw_conditions(cond: dict) -> dict:
    def num(value):
        return None if value is None else float(Decimal(str(value)))

    return {
        "campusId": cond.get("campus_id"),
        "campusName": cond.get("campus_name"),
        "categoryId": cond.get("category_id"),
        "priceMax": num(cond.get("price_max")),
        "keyword": cond.get("keyword"),
        "purpose": cond.get("purpose"),
    }


def get_or_create_session(
    db: Session, user_id: int, session_id: str | None
) -> AgentSession:
    if session_id:
        try:
            sid = int(session_id)
        except ValueError:
            raise BizError(404, "会话不存在", "SESSION_NOT_FOUND")

        session = db.get(AgentSession, sid)
        if session is None or session.status != "active":
            raise BizError(410, "会话已过期，请重新开始", "SESSION_EXPIRED")
        if session.user_id != user_id:
            raise BizError(403, "会话不属于当前用户", "SESSION_FORBIDDEN")
        return session

    session = AgentSession(user_id=user_id, context={}, status="active")
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def merge_conditions(old: dict, new: dict) -> dict:
    """增量合并：本轮出现的有效值覆盖，缺失/空值保留上一轮（docs/04 第 4.3 节）。"""
    merged = dict(old)
    for key, value in new.items():
        if value is None or value == "":
            continue
        merged[key] = value
    return merged


def _aggregate_missing(cards: list[dict]) -> list[str]:
    seen: list[str] = []
    for card in cards:
        for field in card["missingFields"]:
            if field not in seen:
                seen.append(field)
    return seen


def _json_safe(value):
    """把 Decimal 转成 JSON 可序列化的 number，金额入 JSON 列前必须先走这里。"""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def search(
    db: Session,
    user_id: int,
    query: str,
    session_id: str | None,
    page: int,
    page_size: int,
    sort: str,
) -> dict:
    """主流程：会话落库 → 模型解析（失败降级）→ 硬条件 SQL 查询 → 组装前端结构。"""
    if sort not in SORT_CLAUSES:
        raise BizError(400, "sort 参数不合法", "INVALID_PARAM")

    session = get_or_create_session(db, user_id, session_id)
    campuses = [
        {"id": c.id, "name": c.name, "short_name": c.short_name}
        for c in db.query(Campus).filter(Campus.is_enabled.is_(True)).all()
    ]

    old_context = session.context or {}
    old_conditions = old_context.get("conditions") or {}

    degraded = False
    try:
        new_conditions = llm.parse_with_model(query, campuses)
    except Exception:
        new_conditions = parse_query(query, campuses).to_dict()
        degraded = True

    merged = merge_conditions(old_conditions, new_conditions)
    cond = AiCondition.from_dict(merged)
    if cond.campus_id is not None:
        cond.campus_name = next(
            (c["name"] for c in campuses if c["id"] == cond.campus_id), None
        )
    merged["campus_name"] = cond.campus_name

    session.context = {
        "conditions": _json_safe(merged),
        "turns": int(old_context.get("turns", 0)) + 1,
        "last_query": query,
    }
    db.commit()

    if not (
        cond.keyword
        or cond.campus_id
        or cond.category_id
        or cond.price_min is not None
        or cond.price_max is not None
    ):
        return {
            "sessionId": str(session.id),
            "reply": "请再说明一下想找什么，比如物品名称、预算或校区。",
            "conditions": _build_condition_tags(merged),
            "rawConditions": _build_raw_conditions(merged),
            "cards": [],
            "total": 0,
            "page": page,
            "pageSize": page_size,
            "missingFields": [],
            "degraded": degraded,
        }

    rows, total = search_products(db, cond, page, page_size, sort)
    cards = build_cards(rows, cond)

    if not cards:
        reply = f"没有找到符合条件的在售商品，试试放宽预算或改为不限校区。"
    else:
        reply = f"找到 {total} 件符合条件在售商品，当前展示 {len(cards)} 件。"

    return {
        "sessionId": str(session.id),
        "reply": reply,
        "conditions": _build_condition_tags(merged),
        "rawConditions": _build_raw_conditions(merged),
        "cards": cards,
        "total": total,
        "page": page,
        "pageSize": page_size,
        "missingFields": _aggregate_missing(cards),
        "degraded": degraded,
    }
