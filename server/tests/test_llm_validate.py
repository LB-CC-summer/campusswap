"""模型输出的清洗与校验。

被测对象：`modules.agent.llm._extract_json` 与 `_validate`。
模型返回的是不可信输入：可能带 markdown 围栏、可能在 JSON 前后加解释、
可能把校区编成一个库里没有的 id、可能给出反了的区间。
这一层是「宁可置空，也不让模型放宽硬条件」的最后一道闸。
"""

import pytest

from modules.agent.llm import _extract_json, _to_int, _to_number, _validate

CAMPUS_IDS = {1, 2, 3}


# ---------------------------------------------------------------- JSON 提取

def test_extract_json_reads_plain_object():
    assert _extract_json('{"keyword": "显示器"}') == {"keyword": "显示器"}


def test_extract_json_strips_markdown_fence():
    raw = '```json\n{"keyword": "显示器", "priceMax": 300}\n```'
    assert _extract_json(raw) == {"keyword": "显示器", "priceMax": 300}


def test_extract_json_finds_object_inside_prose():
    raw = '好的，解析结果如下：{"keyword": "键盘"} 希望有帮助'
    assert _extract_json(raw) == {"keyword": "键盘"}


def test_extract_json_raises_on_garbage():
    with pytest.raises(ValueError):
        _extract_json("抱歉，我无法理解这句话。")


# ---------------------------------------------------------------- 类型收敛

@pytest.mark.parametrize(
    "raw,expected",
    [(None, None), ("", None), (300, 300.0), ("300", 300.0), (0, 0.0)],
)
def test_to_number(raw, expected):
    assert _to_number(raw) == expected


def test_to_int_rejects_non_numeric():
    with pytest.raises(ValueError):
        _to_int("大学城")


def test_to_int_rejects_boolean_values():
    # JSON 里的 true 经 Python 会变成 bool，不能悄悄当成 campusId=1
    with pytest.raises(ValueError):
        _to_int(True)


@pytest.mark.parametrize("raw", [1.5, "1.5", "1 2", object()])
def test_to_int_rejects_fractional_or_wrong_types(raw):
    with pytest.raises(ValueError):
        _to_int(raw)


def test_to_int_accepts_integral_float_and_numeric_string():
    assert _to_int(2.0) == 2
    assert _to_int(" 3 ") == 3


@pytest.mark.parametrize("raw", [float("nan"), float("inf"), float("-inf")])
def test_to_number_rejects_non_finite_values(raw):
    with pytest.raises(ValueError):
        _to_number(raw)


def test_to_number_rejects_boolean_values():
    with pytest.raises(ValueError):
        _to_number(True)


# ---------------------------------------------------------------- 输出校验

def test_validate_drops_campus_id_not_in_database():
    cond = _validate({"campusId": 99}, CAMPUS_IDS)
    assert cond["campus_id"] is None


def test_validate_keeps_campus_id_in_database():
    assert _validate({"campusId": 2}, CAMPUS_IDS)["campus_id"] == 2


def test_validate_drops_unknown_purpose():
    assert _validate({"purpose": "买菜"}, CAMPUS_IDS)["purpose"] is None


def test_validate_drops_non_string_purpose():
    assert _validate({"purpose": ["编程"]}, CAMPUS_IDS)["purpose"] is None


def test_validate_keeps_allowed_purpose():
    assert _validate({"purpose": "编程"}, CAMPUS_IDS)["purpose"] == "编程"


def test_validate_clears_inverted_price_range():
    # 模型给反了区间时整体置空，交给降级规则重算，而不是留一个恒空结果
    cond = _validate({"priceMin": 800, "priceMax": 300}, CAMPUS_IDS)
    assert cond["price_min"] is None
    assert cond["price_max"] is None


def test_validate_keeps_normal_price_range():
    cond = _validate({"priceMin": 100, "priceMax": 300}, CAMPUS_IDS)
    assert (cond["price_min"], cond["price_max"]) == (100.0, 300.0)


def test_validate_clears_negative_price_bounds_individually():
    cond = _validate({"priceMin": -1, "priceMax": 300}, CAMPUS_IDS)
    assert cond["price_min"] is None
    assert cond["price_max"] == 300.0


def test_validate_truncates_overlong_keyword():
    cond = _validate({"keyword": "显示器" * 100}, CAMPUS_IDS)
    assert len(cond["keyword"]) == 80


def test_validate_turns_blank_keyword_into_none():
    assert _validate({"keyword": "   "}, CAMPUS_IDS)["keyword"] is None


def test_validate_drops_non_string_keyword():
    assert _validate({"keyword": ["显示器"]}, CAMPUS_IDS)["keyword"] is None


def test_validate_handles_empty_model_output():
    cond = _validate({}, CAMPUS_IDS)
    assert cond == {
        "keyword": None,
        "campus_id": None,
        "category_id": None,
        "price_min": None,
        "price_max": None,
        "purpose": None,
    }


def test_validate_ignores_extra_keys_from_model():
    cond = _validate({"keyword": "键盘", "sql": "DROP TABLE product"}, CAMPUS_IDS)
    assert "sql" not in cond
    assert cond["keyword"] == "键盘"
