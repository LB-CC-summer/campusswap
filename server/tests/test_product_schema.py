"""发布入参的单元测试。

被测对象：`modules.products.schemas._to_price` 与 `ListingDraftIn`。
价格是唯一一个前端可能传字符串、数字、布尔三种类型的字段；
归一化做在这里，写库前就统一成两位小数的字符串，后面所有 SQL 与展示才可比。
"""

import pytest
from pydantic import ValidationError

from modules.products.schemas import ListingDraftIn, _to_price


# ---------------------------------------------------------------- 价格归一化

@pytest.mark.parametrize(
    "raw,expected",
    [
        (260, "260.00"),
        (260.0, "260.00"),
        ("260", "260"),
        ("260.00", "260.00"),
        ("260.5", "260.5"),
        ("0", "0"),
        (0, "0.00"),
    ],
)
def test_to_price_normalizes_input(raw, expected):
    assert _to_price(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [True, False, "abc", "-1", "1.234", "123456789", "", None, "1,000"],
)
def test_to_price_rejects_invalid_values(raw):
    with pytest.raises(ValueError):
        _to_price(raw)


# ---------------------------------------------------------------- 草稿入参

def _payload(**overrides):
    base = {
        "title": "罗技 K380 键盘",
        "price": 120,
        "categoryId": 7,
        "campusId": 1,
    }
    base.update(overrides)
    return base


def test_draft_accepts_camel_case_and_normalizes_price():
    draft = ListingDraftIn(**_payload())
    assert draft.price == "120.00"
    assert draft.category_id == 7
    assert draft.campus_id == 1


def test_draft_defaults_to_draft_status_and_no_images():
    draft = ListingDraftIn(**_payload())
    assert draft.status == "draft"
    assert draft.images == []


def test_draft_rejects_unknown_status():
    with pytest.raises(ValidationError):
        ListingDraftIn(**_payload(status="sold"))


def test_draft_accepts_on_sale_status():
    assert ListingDraftIn(**_payload(status="on_sale")).status == "on_sale"


def test_draft_rejects_empty_title():
    with pytest.raises(ValidationError):
        ListingDraftIn(**_payload(title=""))


def test_draft_rejects_title_over_80_chars():
    with pytest.raises(ValidationError):
        ListingDraftIn(**_payload(title="标" * 81))


def test_draft_rejects_more_than_nine_images():
    with pytest.raises(ValidationError):
        ListingDraftIn(**_payload(images=[f"/u/{i}.jpg" for i in range(10)]))


def test_draft_ignores_unknown_extra_fields():
    # 前端 payload 带了额外字段（如 productId）时不能整单 422
    draft = ListingDraftIn(**_payload(productId=99))
    assert draft.title == "罗技 K380 键盘"
