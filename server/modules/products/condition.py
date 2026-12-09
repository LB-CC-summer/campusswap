"""成色六档：全项目唯一一份枚举与别名归一。

定价（pricing.py）、文案（agent）、发布（router.py）三处共用这一个模块，
不允许各自维护一套映射——同义词一旦散开，聚合时就等于没分档。

存储位置：`product.attributes.condition`（英文键，中文值）。
读取兼容 `condition` / `成色` / `condition_description` 三种键（见《api-pricing-copy》2.2.2）。
"""

from __future__ import annotations

CONDITIONS = ("全新", "几乎全新", "九成新", "八成新", "七成新", "有使用痕迹")

# 读写时认的键，顺序即优先级：英文键优先
ATTRIBUTE_KEYS = ("condition", "成色", "condition_description")

_FULLWIDTH = str.maketrans("０１２３４５６７８９．", "0123456789.")

_ALIAS = {
    # 全新
    "全新": "全新",
    "全新未拆": "全新",
    "未拆封": "全新",
    "全新未使用": "全新",
    "10成新": "全新",
    "十成新": "全新",
    "100新": "全新",
    # 几乎全新
    "95新": "几乎全新",
    "9.5成新": "几乎全新",
    "9.5新": "几乎全新",
    "只用过几次": "几乎全新",
    # 九成新
    "9成新": "九成新",
    "90新": "九成新",
    "九成": "九成新",
    # 八成新
    "8成新": "八成新",
    "80新": "八成新",
    "八成": "八成新",
    # 七成新
    "7成新": "七成新",
    "70新": "七成新",
    "七成": "七成新",
    # 有使用痕迹
    "6成新": "有使用痕迹",
    "六成新": "有使用痕迹",
    "六成新及以下": "有使用痕迹",
    "5成新": "有使用痕迹",
    "有划痕": "有使用痕迹",
    "磨损": "有使用痕迹",
}


def _canon_key(raw: str) -> str:
    """去空白、全角转半角、去掉尾部标点，得到查表用的键。"""
    text = str(raw).strip().replace(" ", "").replace("\u3000", "")
    text = text.translate(_FULLWIDTH)
    return text.rstrip("。.,，;；")


def normalize(raw: str | None) -> str | None:
    """任意写法 → 六档之一；不在六档（含别名表）里返回 None。

    返回 None 表示「非法值」，调用方自行决定是 400 还是忽略——
    定价入参选择 400，发布链路选择保留原值不拦。
    """
    if raw is None:
        return None
    key = _canon_key(raw)
    if not key:
        return None
    if key in CONDITIONS:
        return key
    return _ALIAS.get(key)


def is_valid(raw: str | None) -> bool:
    return normalize(raw) is not None


def extract_condition(attributes: dict | None) -> str | None:
    """按 condition → 成色 → condition_description 顺序取值并归一。"""
    if not attributes:
        return None
    for key in ATTRIBUTE_KEYS:
        if key in attributes:
            value = attributes.get(key)
            if value:
                return normalize(str(value)) or str(value)
    return None


def normalize_attributes(attributes: dict | None) -> dict | None:
    """写入前统一键名：三种键任一命中都收拢到 `condition`。

    - 识别得出六档：写标准值
    - 识别不出：保留原文（发布场景不拦，避免用户填「九成新左右」时整单失败）
    - 三个键都没有：原样返回
    """
    if not attributes:
        return attributes
    result = dict(attributes)
    raw = None
    for key in ATTRIBUTE_KEYS:
        if key in result:
            raw = result.get(key)
            break
    if raw is None:
        return result
    for key in ATTRIBUTE_KEYS:
        result.pop(key, None)
    result["condition"] = normalize(str(raw)) or str(raw)
    return result
