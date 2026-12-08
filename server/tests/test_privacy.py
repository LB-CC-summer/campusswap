"""联系方式识别的单元测试。

被测对象：`core.privacy.contains_contact`。
发布与检索文案都会走这里：命中即拒绝发布，不做静默打码（docs/03 §4.11）。
两类错误都要防——漏判会把手机号公开到列表页，误判会让正常商品发不出去。
"""

import pytest

from core.privacy import contains_contact


@pytest.mark.parametrize(
    "text",
    [
        "手机 13800138000 联系我",
        "电话：13800138000",
        "有意加微信：abc12345",
        "微信号 abc_def123",
        "wxid_abcd1234",
        "QQ: 123456789",
        "qq 87654321",
    ],
)
def test_detects_contact_info(text):
    assert contains_contact(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "九成新显示器，价格 300",
        "订单号 2023123456789012",
        "原价 1299 元，现价 899",
        "宿舍自提，晚上七点后",
        "型号 K380，成色 95 新",
    ],
)
def test_does_not_flag_normal_listing_text(text):
    assert contains_contact(text) is False


def test_detects_contact_in_secondary_field():
    # 标题干净、描述里带号码，同样要拦
    assert contains_contact("罗技键盘", None, "加我 13912345678") is True


def test_ignores_empty_and_none_fields():
    assert contains_contact(None, "", "  ") is False


def test_returns_false_without_arguments():
    assert contains_contact() is False
