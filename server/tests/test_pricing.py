"""定价聚合（9 条）。

被测对象：`modules.products.pricing` 的纯函数部分——
`percentile` / `summarize` / `choose_comparable` / `build_payload`。
数据库查询 `suggest()` 依赖真实 MySQL，放到联调里验，不在这里造 mock。

口径依据《api-pricing-copy》2.2–2.4：中位数作建议价、P25/P75 作区间、
样本不足返回 null 而不是报错。
"""

from modules.products.pricing import (
    build_payload,
    choose_comparable,
    percentile,
    summarize,
)


def test_percentile_interpolates_between_neighbors():
    # [1,2,3,4] 的中位数 = 2.5，P25 = 1.75，P75 = 3.25
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.5) == 2.5
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.25) == 1.75
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.75) == 3.25


def test_percentile_single_value_returns_itself():
    assert percentile([42.0], 0.5) == 42.0
    assert percentile([42.0], 0.25) == 42.0


def test_percentile_empty_returns_none():
    assert percentile([], 0.5) is None


def test_summarize_uses_median_not_mean():
    # 长尾：一件 5000 的笔记本不该把建议价拉飞
    prices = [10, 20, 30, 40, 5000]
    result = summarize(prices)
    assert result["suggested"] == 30
    assert result["low"] <= result["suggested"] <= result["high"]
    assert result["sampleSize"] == 5


def test_summarize_returns_integers_and_ordered_bounds():
    result = summarize([23, 25, 27, 30, 35])
    for key in ("suggested", "low", "high"):
        assert isinstance(result[key], int)
    assert result["low"] <= result["suggested"] <= result["high"]


def test_summarize_ignores_zero_and_negative_prices():
    result = summarize([0, -5, 100, 200])
    assert result["sampleSize"] == 2
    assert result["suggested"] == 150


def test_summarize_empty_pool_returns_all_none():
    result = summarize([])
    assert result == {"suggested": None, "low": None, "high": None, "sampleSize": 0}


def test_choose_comparable_takes_three_nearest():
    rows = [
        {"productId": 1, "title": "A", "price": 100, "status": "on_sale"},
        {"productId": 2, "title": "B", "price": 310, "status": "sold"},
        {"productId": 3, "title": "C", "price": 280, "status": "on_sale"},
        {"productId": 4, "title": "D", "price": 340, "status": "sold"},
        {"productId": 5, "title": "E", "price": 900, "status": "on_sale"},
    ]
    picked = choose_comparable(rows, target=300)
    assert [row["productId"] for row in picked] == [2, 3, 4]
    assert all(isinstance(row["price"], int) for row in picked)


def test_choose_comparable_without_target_returns_empty():
    rows = [{"productId": 1, "title": "A", "price": 100, "status": "on_sale"}]
    assert choose_comparable(rows, target=None) == []


def test_build_payload_carries_scope_and_fallback_flags():
    rows = [
        {"productId": 1, "title": "A", "price": 250, "status": "on_sale"},
        {"productId": 2, "title": "B", "price": 300, "status": "sold"},
        {"productId": 3, "title": "C", "price": 350, "status": "on_sale"},
    ]
    payload = build_payload(rows, scope="campus", condition="九成新", condition_fallback=False)
    assert payload["scope"] == "campus"
    assert payload["condition"] == "九成新"
    assert payload["conditionFallback"] is False
    assert payload["sampleSize"] == 3
    assert len(payload["comparable"]) == 3
