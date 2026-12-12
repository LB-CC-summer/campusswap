"""价格与条件抽取的单元测试。

被测对象：`modules.agent.service._extract_price` 与 `parse_query`。
这两步是「智能找物」的第一道关口，抽错一个数就整条检索失准，
所以用参数化把常见写法逐条钉死，不依赖数据库、不依赖模型。
"""

from decimal import Decimal

import pytest

from modules.agent.service import _extract_price, parse_query

CAMPUSES = [
    {"id": 1, "name": "大学城校区", "short_name": "大学城"},
    {"id": 2, "name": "龙洞校区", "short_name": "龙洞"},
]


# ---------------------------------------------------------------- 价格抽取

@pytest.mark.parametrize(
    "text,expected",
    [
        ("300 以内", (None, Decimal("300"))),
        ("300以内", (None, Decimal("300"))),
        ("预算 500", (None, Decimal("500"))),
        ("不超过 800 块", (None, Decimal("800"))),
        ("至少 200", (Decimal("200"), None)),
        ("500 元", (None, Decimal("500"))),
        ("100-200 的键盘", (Decimal("100"), Decimal("200"))),
        ("100 到 200", (Decimal("100"), Decimal("200"))),
        ("150.5 以内", (None, Decimal("150.5"))),
    ],
)
def test_extract_price_recognizes_common_phrasings(text, expected):
    price_min, price_max, _ = _extract_price(text)
    assert (price_min, price_max) == expected


def test_extract_price_removes_price_fragment_from_text():
    # 价格片段必须从文本里摘掉，否则「300」会混进关键词，标题匹配全线失准
    _, price_max, rest = _extract_price("300 以内能写代码的显示器")
    assert price_max == Decimal("300")
    assert "300" not in rest


def test_extract_price_returns_text_untouched_when_no_price():
    text = "求一个显示器"
    price_min, price_max, rest = _extract_price(text)
    assert (price_min, price_max) == (None, None)
    assert rest == text


def test_extract_price_range_wins_over_upper_bound():
    # 区间写法要优先于单值，否则「100-200」会被读成上限 100
    price_min, price_max, _ = _extract_price("100-200")
    assert (price_min, price_max) == (Decimal("100"), Decimal("200"))


def test_extract_price_ignores_screen_size_spec():
    price_min, price_max, rest = _extract_price("27 寸显示器")
    assert (price_min, price_max) == (None, None)
    assert rest == "27 寸显示器"


def test_extract_price_keeps_plain_sale_price_when_number_is_at_end():
    price_min, price_max, rest = _extract_price("显示器 300")
    assert (price_min, price_max) == (None, Decimal("300"))
    assert "300" not in rest

    price_min, price_max, _ = _extract_price("27 寸显示器 300")
    assert (price_min, price_max) == (None, Decimal("300"))


def test_parse_query_does_not_treat_edition_year_as_price():
    cond = parse_query("教材 2025 版", CAMPUSES)
    assert cond.price_min is None
    assert cond.price_max is None
    assert "教材" in (cond.keyword or "")


# ---------------------------------------------------------------- 条件解析

def test_parse_query_extracts_campus_by_full_name():
    cond = parse_query("大学城校区 300 以内的显示器", CAMPUSES)
    assert cond.campus_id == 1
    assert cond.campus_name == "大学城校区"
    assert cond.price_max == Decimal("300")


def test_parse_query_extracts_campus_by_short_name():
    cond = parse_query("龙洞 有没有二手机箱", CAMPUSES)
    assert cond.campus_id == 2


def test_parse_query_keeps_campus_none_when_not_mentioned():
    cond = parse_query("300 以内的显示器", CAMPUSES)
    assert cond.campus_id is None


def test_parse_query_recognizes_purpose():
    cond = parse_query("能写代码的笔记本", CAMPUSES)
    assert cond.purpose == "编程"
    # 用途词只用于文案与排序，不留在关键词里重复过滤
    assert "写代码" not in (cond.keyword or "")


def test_parse_query_recognizes_multiple_purposes_without_crash():
    cond = parse_query("考研复习用的平板", CAMPUSES)
    assert cond.purpose == "考研"


def test_parse_query_strips_stop_words_from_keyword():
    cond = parse_query("帮我找一个二手机箱谢谢", CAMPUSES)
    assert cond.keyword == "机箱"


def test_parse_query_returns_none_keyword_when_only_noise():
    cond = parse_query("找一台", CAMPUSES)
    assert cond.keyword is None


def test_parse_query_strips_residual_digits_from_keyword():
    # 残余数字不能进关键词：LIKE '%123%' 会把标题带数字的无关商品全捞进来
    cond = parse_query("显示器 27 寸 500 以内", CAMPUSES)
    assert cond.price_max == Decimal("500")
    assert "27" not in (cond.keyword or "")


@pytest.mark.parametrize("query", ["", "   ", "，。！"])
def test_parse_query_handles_blank_input(query):
    cond = parse_query(query, CAMPUSES)
    assert cond.keyword is None
    assert cond.campus_id is None
    assert cond.price_max is None
