"""成色六档归一（6 条）。

被测对象：`modules.products.condition`。
归一函数是纯函数，定价、文案、发布三处共用——它错了，三处一起错，
所以这是本期唯一必须逐条覆盖的小模块。
"""

import pytest

from modules.products.condition import (
    CONDITIONS,
    extract_condition,
    is_valid,
    normalize,
    normalize_attributes,
)


def test_six_canonical_values_pass_through():
    """六档标准值原样返回，一个不多一个不少。"""
    for value in CONDITIONS:
        assert normalize(value) == value
    assert len(CONDITIONS) == 6


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("95新", "几乎全新"),
        ("9.5成新", "几乎全新"),
        ("9.5 新", "几乎全新"),
        ("10成新", "全新"),
        ("未拆封", "全新"),
        ("6成新", "有使用痕迹"),
        ("有划痕", "有使用痕迹"),
    ],
)
def test_alias_maps_to_canonical(raw, expected):
    """别名归一到同一档：95新 与 9.5成新 必须落在一起。"""
    assert normalize(raw) == expected


@pytest.mark.parametrize("raw", ["９成新", "９０新", "８成新"])
def test_fullwidth_digits_are_normalized(raw):
    """前端输入法可能给全角数字，不转就会漏档。"""
    assert normalize(raw) is not None


@pytest.mark.parametrize("raw", ["九成新左右", "随便", "", "   ", None, "99新"])
def test_invalid_values_return_none(raw):
    """不在六档也不在别名表里 → None，由调用方决定 400 还是忽略。"""
    assert normalize(raw) is None
    assert is_valid(raw) is False


def test_normalize_attributes_collapses_legacy_keys():
    """写入前把 成色 / condition_description 收拢到 condition。"""
    assert normalize_attributes({"成色": "9成新"}) == {"condition": "九成新"}
    assert normalize_attributes({"condition_description": "95新"}) == {"condition": "几乎全新"}
    assert normalize_attributes({"condition": "八成新", "color": "白"}) == {
        "condition": "八成新",
        "color": "白",
    }


def test_extract_condition_prefers_english_key():
    """读取优先级：condition > 成色 > condition_description。"""
    assert extract_condition({"condition": "九成新", "成色": "八成新"}) == "九成新"
    assert extract_condition({"成色": "8成新"}) == "八成新"
    assert extract_condition({}) is None
    assert extract_condition(None) is None
