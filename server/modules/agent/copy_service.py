"""一键生成文案的模型侧与兜底链路。

模型只负责产出标题和描述；成色判定、价格/校区预填、追问项与失败降级都在
这里完成。表单已有成色始终优先，原文识别的成色只负责回填空表单。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from core.privacy import contains_contact
from core.response import BizError
from models.campus import Campus
from models.category import Category
from modules.agent import llm
from modules.agent.service import parse_query
from modules.products.condition import (
    ATTRIBUTE_KEYS,
    extract_condition,
    normalize,
    normalize_attributes,
)

_CATEGORY_ONLY_WORDS = (
    "数码产品",
    "生活用品",
    "运动用品",
    "二手商品",
    "其他物品",
    "数码",
    "教材",
    "生活",
    "运动",
    "其他",
    "闲置",
    "二手",
    "物品",
    "东西",
    "商品",
)

_SALE_NOISE = tuple(
    sorted(
        (
            "毕业清书出",
            "搬宿舍出",
            "换新出",
            "用不上出",
            "闲置出售",
            "便宜出",
            "便宜卖",
            "低价出",
            "毕业出",
            "出售",
            "转让",
            "转卖",
            "出手",
            "急出",
            "甩卖",
            "求购",
            "毕业",
            "搬宿舍",
            "换新",
            "用不上",
            "仅限面交",
            "仅面交",
            "只面交",
            "支持邮寄",
            "可以邮寄",
            "可邮寄",
            "寄过来",
            "包邮",
            "面交",
            "快递",
            "自提",
            "卖",
            "出",
        ),
        key=len,
        reverse=True,
    )
)

_QUANTITY_WORDS = (
    "一台",
    "一个",
    "一件",
    "一本",
    "一只",
    "一双",
    "一套",
    "一批",
    "几本",
    "几个",
)
_CLASSIFIER_PREFIX = re.compile(
    r"^(?:(?:一台|一个|一件|一本|一只|一双|一套|一批|几本|几个|新的|旧的)\s*)+"
)
_POST_CLASSIFIER_PREFIX = re.compile(r"^(?:个|件|本|只|双|套|的|了)\s*")
_ITEM_FEATURE_START = re.compile(
    r"(?:用了|用到|使用过?|买了|入手|续航|有笔记|无划痕|有划痕|完好|正常|"
    r"轻微|磨损|损坏|故障|磕碰|掉漆|原装|带配件)"
)

_CONDITION_TOKEN = re.compile(
    r"全新未拆封?|全新未使用|未拆封|只用过几次|有使用痕迹|有(?:轻微|明显)?划痕|磨损|"
    r"[0-9０-９]+(?:\.[0-9０-９]+)?\s*(?:成新|新)|"
    r"[零一二三四五六七八九十]+(?:成新|新)"
)
_CN_DIGITS = str.maketrans("零一二三四五六七八九", "0123456789")

_LISTING_PRICE = re.compile(
    r"(?:价格|售价|定价|卖|出手|出|¥|￥)?\s*(\d+(?:\.\d+)?)\s*(?:元|块钱|块)"
)
_LISTING_PRICE_LABELLED = re.compile(
    r"(?:价格|售价|定价|卖|出手|¥|￥)\s*[:：]?\s*(\d+(?:\.\d+)?)"
)

_CONTACT_INTENT = re.compile(
    r"加(?:我)?(?:微信|QQ|qq|vx|VX)|(?:微信|QQ|qq)\s*[:：]|二维码"
)
_USAGE = re.compile(
    r"用了|用到|使用(?:了|过)?|买了|入手|只用了|不到|半年|个月|年|天|次"
)
_DEFECT = re.compile(
    r"无划痕|没有(?:划痕|损坏|磨损)|完好|正常|轻微|瑕疵|损坏|磨损|磕碰|掉漆|划痕|故障"
)
_ACCESSORY = re.compile(
    r"原装|配件|充电器|电源线|数据线|底座|包装|盒子|说明书|保修卡|赠品"
)
_MODEL_HINT = re.compile(
    r"[A-Za-z]{2,}|型号|版|第[一二三四五六七八九十0-9]+版|"
    r"\d+\s*(?:寸|英寸|ml|ML|G|GB|键|代)"
)

_PROHIBITED_MULTI = (
    "游戏账号",
    "账号出售",
    "代写",
    "代考",
    "证件",
    "药品",
    "处方",
    "刀具",
    "宠物活体",
)


@dataclass
class CopySignals:
    text: str
    item_name: str
    category_id: int
    category_name: str
    condition: str | None
    condition_from_form: str | None
    condition_from_text: str | None
    prefill_condition: str | None
    price: Decimal | None
    campus_id: int | None
    campus_name: str | None
    support_mail: bool | None
    asks: list[str]


def _block(blocking: str, msg: str) -> None:
    raise BizError(
        400,
        msg,
        "INPUT_TOO_VAGUE" if blocking != "contact" else "INVALID_PARAM",
        data={"blocking": [blocking]},
    )


def _cn_number_to_digits(value: str) -> str:
    """只处理成色里的中文数字，如 九五→95、十→10、十五→15。"""
    match = re.match(r"[零一二三四五六七八九十]+", value)
    if not match:
        return value
    numeral = match.group(0)
    suffix = value[match.end() :]
    if "十" not in numeral:
        return numeral.translate(_CN_DIGITS) + suffix
    index = numeral.index("十")
    tens = numeral[:index] or "一"
    ones = numeral[index + 1 :]
    tens_digit = int(tens.translate(_CN_DIGITS)) if tens else 1
    ones_digit = int(ones.translate(_CN_DIGITS)) if ones else 0
    return str(tens_digit * 10 + ones_digit) + suffix


def _normalize_condition_candidate(raw: str) -> str | None:
    candidate = raw.strip()
    variants = [candidate, candidate.replace(" ", "")]
    converted = _cn_number_to_digits(candidate.replace(" ", ""))
    variants.extend((converted, converted.replace("成新", "新")))
    for variant in variants:
        normalized = normalize(variant)
        if normalized:
            return normalized
    if "轻微" in candidate:
        stripped = candidate.replace("轻微", "")
        if stripped != candidate:
            return _normalize_condition_candidate(stripped)
    return None


def _condition_matches(text: str) -> list[tuple[int, int, str]]:
    matches: list[tuple[int, int, str]] = []
    last_end = -1
    for match in _CONDITION_TOKEN.finditer(text):
        if match.start() < last_end:
            continue
        condition = _normalize_condition_candidate(match.group(0))
        if condition is None:
            continue
        matches.append((match.start(), match.end(), condition))
        last_end = match.end()
    return matches


def extract_text_condition(text: str) -> str | None:
    """从原文抽成色，最后统一调用 condition.py 归一为六档。"""
    matches = _condition_matches(text)
    return matches[0][2] if matches else None


def _remove_condition_tokens(text: str) -> str:
    result = text
    for start, end, _ in reversed(_condition_matches(text)):
        result = f"{result[:start]} {result[end:]}"
    return result


def _extract_listing_price(text: str) -> Decimal | None:
    for pattern in (_LISTING_PRICE, _LISTING_PRICE_LABELLED):
        match = pattern.search(text)
        if match:
            return Decimal(match.group(1))
    return None


def _remove_listing_price(text: str) -> str:
    return _LISTING_PRICE_LABELLED.sub(" ", _LISTING_PRICE.sub(" ", text))


def _strip_campus(text: str, campuses: list[dict]) -> str:
    result = text
    for campus in campuses:
        for token in (campus.get("name"), campus.get("short_name")):
            if token:
                result = result.replace(str(token), " ")
    return result


def _item_core(candidate: str) -> str:
    core = candidate
    for word in _QUANTITY_WORDS:
        core = core.replace(word, " ")
    for word in _CATEGORY_ONLY_WORDS:
        core = core.replace(word, " ")
    core = re.sub(r"[\s\W_]+", "", core, flags=re.UNICODE)
    return core


def _valid_item_core(core: str) -> bool:
    if not core or not re.search(r"[A-Za-z\u4e00-\u9fff]", core):
        return False
    if len(core) < 2:
        return False
    if len(set(core.lower())) == 1:
        return False
    # 「138xxxxxxxx」这类占位联系方式不是物品名
    if re.fullmatch(r"[0-9xX*]+", core):
        return False
    return True


def _tidy_item(candidate: str) -> str:
    value = re.sub(r"\s+", " ", candidate).strip(" ，。,.!！?？；;：:、~～-")
    return value


def extract_item_name(text: str, campuses: list[dict]) -> str | None:
    """从出售原话中提取短物品名；只有类目词/地名/形容词时返回 None。"""
    cleaned = _remove_condition_tokens(text)
    cleaned = _remove_listing_price(cleaned)
    cleaned = _strip_campus(cleaned, campuses)

    for segment in re.split(r"[，。！？,!?；;\n]+", cleaned):
        candidate = _CLASSIFIER_PREFIX.sub("", _tidy_item(segment))
        for word in _SALE_NOISE:
            candidate = candidate.replace(word, " ")
        candidate = _tidy_item(candidate)
        candidate = _POST_CLASSIFIER_PREFIX.sub("", candidate).strip()
        feature = _ITEM_FEATURE_START.search(candidate)
        if feature and feature.start() > 0:
            candidate = _tidy_item(candidate[: feature.start()])
        if _valid_item_core(_item_core(candidate)):
            return candidate
    return None


def _detect_support_mail(text: str) -> bool | None:
    if re.search(r"仅限面交|仅面交|只面交|只限面交", text):
        return False
    if re.search(r"可邮寄|支持邮寄|可以邮寄|能邮寄|寄过来|包邮|快递", text):
        return True
    return None


def _find_prohibited(text: str) -> str | None:
    compact = re.sub(r"\s+", "", text)
    for phrase in _PROHIBITED_MULTI:
        if phrase in compact:
            return phrase

    # 单字词只在独立语境命中，避免「油烟机」「酒精棉片」被误拦。
    sanitized = compact.replace("油烟机", " ").replace("烟机", " ")
    sanitized = sanitized.replace("酒精湿巾", " ").replace("酒精棉片", " ")
    if "烟" in sanitized or "酒" in sanitized:
        return "烟酒"
    if re.search(r"答案(?!册)", compact):
        return "答案"
    return None


def _build_asks(text: str, condition: str | None) -> list[str]:
    asks: list[str] = []
    if condition is None:
        asks.append("condition")

    cleaned = _remove_condition_tokens(text)
    price = _extract_listing_price(cleaned)
    if price is not None:
        cleaned = _remove_listing_price(cleaned)

    candidates = []
    if not _MODEL_HINT.search(cleaned):
        candidates.append("model")
    if not _USAGE.search(cleaned):
        candidates.append("usage")
    if not _DEFECT.search(cleaned):
        candidates.append("defect")
    if not _ACCESSORY.search(cleaned):
        candidates.append("accessory")

    for item in candidates:
        if len(asks) >= 3:
            break
        asks.append(item)
    return asks


def analyze_copy(
    text: str,
    category_id: int,
    category_name: str,
    campuses: list[dict],
    attributes: dict | None = None,
    selected_campus: dict | None = None,
) -> CopySignals:
    """执行拦截、成色三级判定与预填/追问计算，不调用模型。"""
    text = text.strip()
    compact = re.sub(r"\s+", "", text)
    if len(compact) < 2:
        _block("item", "描述太短，说说是什么东西")
    if contains_contact(text) or _CONTACT_INTENT.search(text):
        _block("contact", "这里不用写联系方式，说商品就行")
    if _find_prohibited(text):
        _block("prohibited", "这类商品暂不支持发布")

    item_name = extract_item_name(text, campuses)
    if item_name is None:
        _block("item", "别只写类目，说说具体是什么")

    original_attributes = attributes or {}
    has_form_condition = any(
        key in original_attributes
        and original_attributes.get(key) is not None
        and bool(str(original_attributes.get(key)).strip())
        for key in ATTRIBUTE_KEYS
    )
    form_condition = None
    if has_form_condition:
        raw_form_condition = extract_condition(original_attributes)
        form_condition = normalize(raw_form_condition)
        if form_condition is None:
            raise BizError(400, "成色必须是六档标准值", "INVALID_PARAM")

    text_condition = extract_text_condition(text)
    condition = form_condition or text_condition
    prefill_condition = text_condition if form_condition is None else None

    parsed = parse_query(text, campuses)
    if selected_campus is not None:
        campus_id = selected_campus["id"]
        campus_name = selected_campus["name"]
        is_cross_city = bool(selected_campus.get("is_cross_city"))
    else:
        campus_id = parsed.campus_id
        campus_name = parsed.campus_name
        is_cross_city = False

    support_mail = _detect_support_mail(text)
    if is_cross_city:
        support_mail = True

    return CopySignals(
        text=text,
        item_name=item_name,
        category_id=category_id,
        category_name=category_name,
        condition=condition,
        condition_from_form=form_condition,
        condition_from_text=text_condition,
        prefill_condition=prefill_condition,
        price=_extract_listing_price(text),
        campus_id=campus_id,
        campus_name=campus_name,
        support_mail=support_mail,
        asks=_build_asks(text, condition),
    )


def _visible_len(value: str) -> int:
    return len(re.sub(r"[\s\W_]+", "", value, flags=re.UNICODE))


def _limit_description(text: str) -> str:
    paragraphs = [line.strip() for line in text.splitlines() if line.strip()]
    value = "\n".join(paragraphs[:3]) if paragraphs else text.strip()
    if _visible_len(value) <= 75:
        return value
    shortened = ""
    count = 0
    for char in value:
        if not re.match(r"[\s\W_]", char):
            if count >= 75:
                break
            count += 1
        shortened += char
    return shortened.rstrip(" ，,。.!！?？；;") + "。"


def _fallback_title(signals: CopySignals) -> str:
    parts = [signals.item_name]
    if signals.condition:
        parts.append(signals.condition)
    if signals.support_mail is True:
        parts.append("可邮寄")
    elif signals.support_mail is False:
        parts.append("仅面交")

    title = " ".join(part for part in parts if part)
    title = re.sub(r"\s+", " ", re.sub(r"[^\w\s]+", " ", title)).strip()
    if _visible_len(title) < 4:
        title = f"{title} 出售".strip()
    if _visible_len(title) <= 28:
        return title

    # 超长时先保留物品名与成色，再补履约；物品名本身超长才裁切。
    essential = [signals.item_name]
    if signals.condition:
        essential.append(signals.condition)
    title = " ".join(essential)
    if _visible_len(title) > 28:
        title = signals.item_name
        title = re.sub(r"\s+", " ", re.sub(r"[^\w\s]+", " ", title)).strip()
    while _visible_len(title) > 28 and title:
        title = title[:-1].rstrip()
    return title


def _fallback_copy(signals: CopySignals) -> dict:
    return {
        "title": _fallback_title(signals),
        "description": _limit_description(signals.text),
        "degraded": True,
    }


def _model_output_satisfies_form(output: dict, signals: CopySignals) -> bool:
    title = output["title"]
    combined = f"{title}\n{output['description']}"
    compact = re.sub(r"[\W_]+", "", combined, flags=re.UNICODE)

    detected_conditions = {condition for _, _, condition in _condition_matches(combined)}
    if signals.condition is None:
        if detected_conditions:
            return False
    elif any(condition != signals.condition for condition in detected_conditions):
        return False
    if signals.condition and signals.condition not in title:
        return False
    if signals.condition_from_form and signals.condition_from_text:
        if (
            signals.condition_from_form != signals.condition_from_text
            and signals.condition_from_text in title
        ):
            return False

    if signals.support_mail is None:
        if "邮寄" in compact or "面交" in compact:
            return False
    elif signals.support_mail is True:
        if "邮寄" not in title or "面交" in compact:
            return False
    elif signals.support_mail is False:
        if "面交" not in title or "邮寄" in compact:
            return False
    if signals.price is not None:
        number = format(signals.price, "f").rstrip("0").rstrip(".")
        if number in compact:
            return False
    return True


def _drop_blank_condition_keys(attributes: dict | None) -> dict:
    """归一前去掉空成色键，避免空 condition 挡住旧键里的有效值。"""
    result = dict(attributes or {})
    for key in ATTRIBUTE_KEYS:
        if key in result and (result[key] is None or not str(result[key]).strip()):
            result.pop(key)
    return result


def _prefill(signals: CopySignals) -> dict:
    result: dict = {}
    if signals.price is not None:
        result["price"] = (
            int(signals.price)
            if signals.price == signals.price.to_integral_value()
            else float(signals.price)
        )
    if signals.campus_name:
        result["campus"] = signals.campus_name
    if signals.prefill_condition:
        result["condition"] = signals.prefill_condition
    if signals.support_mail is not None:
        result["supportMail"] = signals.support_mail
    return result


def generate_copy(
    db: Session,
    text: str,
    category_id: int,
    campus_id: int | None = None,
    attributes: dict | None = None,
) -> dict:
    """POST /api/ai/copy 主流程；只读，不写入任何表。"""
    category = db.get(Category, category_id)
    if category is None or category.parent_id is None:
        raise BizError(400, "请选择二级类目", "INVALID_PARAM")

    campuses = [
        {
            "id": campus.id,
            "name": campus.name,
            "short_name": campus.short_name,
            "is_cross_city": bool(campus.is_cross_city),
        }
        for campus in db.query(Campus).filter(Campus.is_enabled.is_(True)).all()
    ]

    selected_campus = None
    if campus_id is not None:
        campus = db.get(Campus, campus_id)
        if campus is None or not campus.is_enabled:
            raise BizError(400, "校区不存在或已停用", "CAMPUS_DISABLED")
        selected_campus = {
            "id": campus.id,
            "name": campus.name,
            "short_name": campus.short_name,
            "is_cross_city": bool(campus.is_cross_city),
        }

    normalized_attributes = normalize_attributes(
        _drop_blank_condition_keys(attributes)
    ) or {}
    signals = analyze_copy(
        text=text,
        category_id=category.id,
        category_name=category.name,
        campuses=campuses,
        attributes=normalized_attributes,
        selected_campus=selected_campus,
    )

    context = {
        "sourceText": signals.text,
        "categoryName": signals.category_name,
        "campusName": signals.campus_name,
        "condition": signals.condition,
        "supportMail": signals.support_mail,
        "attributes": normalized_attributes,
        "price": float(signals.price) if signals.price is not None else None,
    }
    try:
        generated = {**llm.generate_copy_with_model(context), "degraded": False}
        if not _model_output_satisfies_form(generated, signals):
            generated = _fallback_copy(signals)
    except Exception:
        generated = _fallback_copy(signals)

    return {
        "title": generated["title"],
        "description": generated["description"],
        "prefill": _prefill(signals),
        "asks": signals.asks,
        "degraded": generated["degraded"],
    }
