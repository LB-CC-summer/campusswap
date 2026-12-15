"""多轮条件继承、卡片组装与序列化的单元测试。

被测对象：`merge_conditions`、`build_cards`、`_build_condition_tags`、`_json_safe`。
多轮找物的语义是「说新条件就换，不提就沿用上一轮」，
这条规则错了，用户第二轮说「再便宜点」会把校区丢掉，所以单独钉死。
"""

from decimal import Decimal

from modules.agent.service import (
    AiCondition,
    _build_condition_tags,
    _json_safe,
    build_cards,
    merge_conditions,
)


# ---------------------------------------------------------------- 多轮合并

def test_merge_keeps_previous_value_when_new_is_none():
    old = {"campus_id": 1, "price_max": 500}
    new = {"campus_id": None, "price_max": None}
    assert merge_conditions(old, new) == old


def test_merge_keeps_previous_value_when_new_is_empty_string():
    old = {"keyword": "显示器"}
    new = {"keyword": ""}
    assert merge_conditions(old, new) == old


def test_merge_overrides_with_new_value():
    old = {"price_max": 500, "campus_id": 1}
    new = {"price_max": 300}
    assert merge_conditions(old, new) == {"price_max": 300, "campus_id": 1}


def test_merge_does_not_mutate_inputs():
    old = {"price_max": 500}
    new = {"price_max": 300}
    merged = merge_conditions(old, new)
    assert old == {"price_max": 500}
    assert new == {"price_max": 300}
    assert merged is not old


def test_merge_adds_new_key():
    assert merge_conditions({"campus_id": 1}, {"purpose": "编程"}) == {
        "campus_id": 1,
        "purpose": "编程",
    }


def test_merge_preserves_false_and_zero_values():
    merged = merge_conditions(
        {"support_mail": True},
        {"support_mail": False, "price_min": 0},
    )
    assert merged["support_mail"] is False
    assert merged["price_min"] == 0


# ---------------------------------------------------------------- 卡片组装

def _row(**overrides):
    base = {
        "id": 11,
        "title": "罗技 K380 键盘",
        "price": Decimal("120.00"),
        "status": "on_sale",
        "campus_id": 1,
        "campus_name": "大学城校区",
        "campus_short_name": "大学城",
        "support_mail": True,
        "attributes": None,
        "description": None,
        "cover_url": None,
    }
    base.update(overrides)
    return base


def test_build_cards_reports_missing_fields_in_whitelist():
    cards = build_cards([_row()], AiCondition())
    assert cards[0]["missingFields"] == ["成色", "实拍图", "描述"]


def test_build_cards_drops_missing_fields_outside_whitelist():
    # attributes 缺失只会推出「成色」，不会把任意字段名塞进 missingFields
    cards = build_cards([_row(attributes={"condition": "九成新"}, cover_url="/u/1.jpg",
                                description="自用一年"), ], AiCondition())
    assert cards[0]["missingFields"] == []


def test_build_cards_matched_tags_are_deduplicated():
    cond = AiCondition(price_max=Decimal("300"), keyword="键盘")
    cards = build_cards([_row()], cond)
    tags = cards[0]["matchedTags"]
    assert len(tags) == len(set(tags))
    assert "300元以内" in tags


def test_build_cards_price_is_number_not_string():
    cards = build_cards([_row()], AiCondition())
    assert isinstance(cards[0]["price"], float)
    assert cards[0]["price"] == 120.0


def test_build_cards_marks_mail_vs_face_to_face():
    with_mail = build_cards([_row(support_mail=True)], AiCondition())[0]
    without_mail = build_cards([_row(support_mail=False)], AiCondition())[0]
    assert "支持邮寄" in with_mail["explanation"]
    assert "仅面交" in without_mail["explanation"]


def test_build_cards_explanation_is_truncated():
    long_title = "超长标题" * 20
    card = build_cards([_row(title=long_title)], AiCondition())[0]
    assert len(card["explanation"]) <= 60


def test_build_cards_handles_broken_attributes_json():
    # attributes 是 TEXT 列，历史数据可能不是合法 JSON，不能因此 500
    card = build_cards([_row(attributes="{not json")], AiCondition())[0]
    assert "成色" in card["missingFields"]


def test_build_cards_reads_legacy_chinese_condition_key():
    row = _row(
        attributes={"成色": "九成新"},
        cover_url="/u/1.jpg",
        description="自用一年",
    )
    card = build_cards([row], AiCondition())[0]
    assert "成色" not in card["missingFields"]
    assert "九成新" in card["matchedTags"]


def test_build_cards_reads_legacy_condition_description_key():
    row = _row(
        attributes={"condition_description": "95新"},
        cover_url="/u/1.jpg",
        description="只用过几次",
    )
    card = build_cards([row], AiCondition())[0]
    assert "成色" not in card["missingFields"]
    assert "几乎全新" in card["matchedTags"]


# ---------------------------------------------------------------- 条件标签

def test_condition_tags_use_human_readable_labels():
    tags = _build_condition_tags(
        {
            "keyword": "显示器",
            "campus_id": 1,
            "campus_name": "大学城校区",
            "price_max": Decimal("300.00"),
            "purpose": "编程",
        }
    )
    labels = [tag["label"] for tag in tags]
    assert "关键词：显示器" in labels
    assert "大学城校区" in labels
    assert "预算≤300元" in labels
    assert "用途：编程" in labels


def test_condition_tags_fall_back_to_id_when_name_missing():
    tags = _build_condition_tags({"campus_id": 3})
    assert tags[0]["label"] == "校区3"


def test_condition_tags_empty_when_no_condition():
    assert _build_condition_tags({}) == []


# ---------------------------------------------------------------- 序列化

def test_json_safe_converts_decimal_to_float():
    assert _json_safe(Decimal("300.50")) == 300.5
    assert isinstance(_json_safe(Decimal("300.50")), float)


def test_json_safe_walks_nested_structures():
    payload = {"price": Decimal("1.50"), "list": [Decimal("2.50")]}
    assert _json_safe(payload) == {"price": 1.5, "list": [2.5]}


def test_json_safe_leaves_plain_values_alone():
    assert _json_safe("文本") == "文本"
    assert _json_safe(None) is None
    assert _json_safe(7) == 7
