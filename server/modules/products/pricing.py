"""智能定价：按同类商品的价格分布给出建议价与区间。

口径见《api-pricing-copy》2.2–2.4：
- 样本池：同二级类目、status IN (on_sale, sold)、price > 0，不限时间
- 统计量：中位数作建议价，P25/P75 作区间，不用平均值与极值
- 降级：校区+成色(≥3) → 校区(≥5) → 全校(≥5) → 返回 null + reason
- 任何异常都返回 200 + suggested=null，不让发布页看到红字
"""

from __future__ import annotations

import logging

from sqlalchemy import func
from sqlalchemy.orm import Session

from models.product import Product
from modules.products.condition import extract_condition

logger = logging.getLogger(__name__)

MIN_WITH_CONDITION = 3  # 成色维度样本本来就碎，卡 5 会让成色形同虚设
MIN_PER_SCOPE = 5  # 校区/全校维度
SAMPLE_LIMIT = 200  # 防御性上限，避免异常数据把全表拉进内存

SAMPLE_STATUSES = ("on_sale", "sold")


# ---------------------------------------------------------------- 纯函数（可单测）
def percentile(values: list[float], ratio: float) -> float | None:
    """线性插值分位数，values 需已排序。"""
    n = len(values)
    if n == 0:
        return None
    if n == 1:
        return float(values[0])
    position = (n - 1) * ratio
    low_index = int(position)
    high_index = min(low_index + 1, n - 1)
    fraction = position - low_index
    low = float(values[low_index])
    high = float(values[high_index])
    return low + (high - low) * fraction


def summarize(prices: list[float]) -> dict:
    """价格列表 → 建议价与区间（整数元）。空列表返回全 None。"""
    values = sorted(float(p) for p in prices if p and float(p) > 0)
    if not values:
        return {"suggested": None, "low": None, "high": None, "sampleSize": 0}

    median = percentile(values, 0.5)
    p25 = percentile(values, 0.25)
    p75 = percentile(values, 0.75)
    suggested = int(round(median))
    low = min(int(round(p25)), suggested)
    high = max(int(round(p75)), suggested)
    return {"suggested": suggested, "low": low, "high": high, "sampleSize": len(values)}


def choose_comparable(rows: list[dict], target: int | None, limit: int = 3) -> list[dict]:
    """按价格靠近 target 取前 N 条作参照；target 为 None 时不返回参照。"""
    if target is None or not rows:
        return []
    ordered = sorted(
        rows,
        key=lambda row: (abs(float(row["price"]) - target), float(row["price"])),
    )
    return [
        {
            "productId": row["productId"],
            "title": row["title"],
            "price": int(round(float(row["price"]))),
            "status": row["status"],
        }
        for row in ordered[:limit]
    ]


def build_payload(
    rows: list[dict],
    *,
    scope: str,
    condition: str | None,
    condition_fallback: bool,
) -> dict:
    stats = summarize([row["price"] for row in rows])
    return {
        "suggested": stats["suggested"],
        "low": stats["low"],
        "high": stats["high"],
        "sampleSize": stats["sampleSize"],
        "scope": scope,
        "condition": condition,
        "conditionFallback": condition_fallback,
        "comparable": choose_comparable(rows, stats["suggested"]),
    }


# ---------------------------------------------------------------- 查询
def _condition_column():
    """三种历史键的兼容读取（《api-pricing-copy》2.2.2）。"""
    return func.coalesce(
        func.json_unquote(func.json_extract(Product.attributes, '$."成色"')),
        func.json_unquote(func.json_extract(Product.attributes, "$.condition")),
        func.json_unquote(func.json_extract(Product.attributes, "$.condition_description")),
    )


def _fetch(
    db: Session,
    *,
    category_id: int,
    campus_id: int | None = None,
    condition: str | None = None,
) -> list[dict]:
    query = db.query(
        Product.id, Product.title, Product.price, Product.status, Product.attributes
    ).filter(
        Product.status.in_(SAMPLE_STATUSES),
        Product.category_id == category_id,
        Product.price > 0,
    )
    if campus_id is not None:
        query = query.filter(Product.campus_id == campus_id)
    if condition is not None:
        query = query.filter(_condition_column() == condition)

    rows = query.limit(SAMPLE_LIMIT).all()
    return [
        {
            "productId": pid,
            "title": title,
            "price": price,
            "status": status,
            "condition": extract_condition(attributes),
        }
        for pid, title, price, status, attributes in rows
    ]


def empty_payload(condition: str | None, reason: str) -> dict:
    return {
        "suggested": None,
        "low": None,
        "high": None,
        "sampleSize": 0,
        "scope": "campus",
        "condition": condition,
        "conditionFallback": False,
        "comparable": [],
        "reason": reason,
    }


def suggest(
    db: Session,
    *,
    category_id: int,
    campus_id: int,
    condition: str | None = None,
) -> dict:
    """三级降级链，任何异常都落到 200 + suggested=null。"""
    try:
        if condition:
            rows = _fetch(db, category_id=category_id, campus_id=campus_id, condition=condition)
            if len(rows) >= MIN_WITH_CONDITION:
                return build_payload(
                    rows, scope="campus", condition=condition, condition_fallback=False
                )

        rows = _fetch(db, category_id=category_id, campus_id=campus_id)
        if len(rows) >= MIN_PER_SCOPE:
            return build_payload(
                rows, scope="campus", condition=None, condition_fallback=bool(condition)
            )

        rows = _fetch(db, category_id=category_id, campus_id=None)
        if len(rows) >= MIN_PER_SCOPE:
            return build_payload(
                rows, scope="global", condition=None, condition_fallback=bool(condition)
            )

        return empty_payload(condition, "SAMPLE_TOO_SMALL")
    except Exception:  # noqa: BLE001 —— 定价失败不能影响发布
        logger.exception("pricing suggest failed: category=%s campus=%s", category_id, campus_id)
        return empty_payload(condition, "UNAVAILABLE")
