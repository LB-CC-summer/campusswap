"""SQL 条件拼装的单元测试。

被测对象：`escape_like` 与 `_base_where`。
`_base_where` 是全系统唯一的「硬过滤」出口——只查在售、价格与校区由 SQL 执行。
这两条一旦被绕过，模型抽错条件就会把下架商品、越界价格带进结果，
所以这里既测「该加的加了」，也测「不该出现的没出现」。
"""

from decimal import Decimal

import pytest

from modules.agent.service import AiCondition, _base_where, escape_like


# ---------------------------------------------------------------- LIKE 转义

@pytest.mark.parametrize(
    "raw,escaped",
    [
        ("机箱", "机箱"),
        ("50%", "50\\%"),
        ("a_b", "a\\_b"),
        ("c\\d", "c\\\\d"),
        ("%_\\", "\\%\\_\\\\"),
    ],
)
def test_escape_like_neutralizes_wildcards(raw, escaped):
    assert escape_like(raw) == escaped


def test_escape_like_keeps_plain_text_intact():
    # 中文与常规字符不能被改动，否则正常关键词也搜不到
    assert escape_like("显示器 27 寸") == "显示器 27 寸"


# ---------------------------------------------------------------- 硬过滤

def test_base_where_always_filters_on_sale():
    where, _ = _base_where(AiCondition())
    assert "p.status = 'on_sale'" in where


def test_base_where_keeps_on_sale_even_when_other_conditions_present():
    cond = AiCondition(
        keyword="显示器",
        campus_id=1,
        price_max=Decimal("300"),
    )
    where, _ = _base_where(cond)
    assert "p.status = 'on_sale'" in where


def test_base_where_binds_params_instead_of_string_concat():
    # 参数必须走绑定，不能把用户文本拼进 SQL
    cond = AiCondition(keyword="显示器' OR 1=1 --")
    where, params = _base_where(cond)
    assert "显示器' OR 1=1 --" not in where
    assert params["kw"].startswith("%")
    assert "1=1" in params["kw"]


def test_base_where_builds_price_bounds():
    cond = AiCondition(price_min=Decimal("100"), price_max=Decimal("300"))
    where, params = _base_where(cond)
    assert "p.price >= :price_min" in where
    assert "p.price <= :price_max" in where
    assert params["price_min"] == Decimal("100")
    assert params["price_max"] == Decimal("300")


def test_base_where_escapes_keyword_inside_like_pattern():
    cond = AiCondition(keyword="50%")
    _, params = _base_where(cond)
    assert params["kw"] == "%50\\%%"


def test_base_where_skips_absent_conditions():
    where, params = _base_where(AiCondition())
    assert "campus_id" not in where
    assert "price_max" not in where
    assert "LIKE" not in where
    assert params == {}


def test_base_where_does_not_filter_by_purpose():
    # purpose 只用于文案与排序加权，进 SQL 会误杀（docs/04 第 7.1 节）
    cond = AiCondition(purpose="编程", keyword="笔记本")
    where, _ = _base_where(cond)
    assert "purpose" not in where


def test_base_where_campus_and_category_are_exact_match():
    cond = AiCondition(campus_id=2, category_id=7)
    where, params = _base_where(cond)
    assert "p.campus_id = :campus_id" in where
    assert "p.category_id = :category_id" in where
    assert params == {"campus_id": 2, "category_id": 7}


def test_base_where_keyword_searches_title_and_description():
    where, _ = _base_where(AiCondition(keyword="显示器"))
    assert "p.title LIKE :kw" in where
    assert "COALESCE(p.description, '') LIKE :kw" in where


def test_base_where_keeps_zero_price_bound():
    # 0 元是合法边界，不能被 `if price` 这类真值判断吞掉
    where, params = _base_where(AiCondition(price_max=Decimal("0")))
    assert "p.price <= :price_max" in where
    assert params["price_max"] == Decimal("0")


def test_base_where_every_bound_parameter_has_a_placeholder():
    cond = AiCondition(
        keyword="50%",
        campus_id=2,
        category_id=7,
        price_min=Decimal("10"),
        price_max=Decimal("300"),
    )
    where, params = _base_where(cond)
    assert set(params) == {"kw", "campus_id", "category_id", "price_min", "price_max"}
    for name in params:
        assert f":{name}" in where
