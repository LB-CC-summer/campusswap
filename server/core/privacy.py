import re

# 与《01-系统设计说明书》7.9.2 的打码口径一致：手机号 / 微信号 / QQ 号
_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_WECHAT = re.compile(
    r"(wxid_[A-Za-z0-9_-]{4,}"
    r"|微信号?\s*[:：]?\s*[A-Za-z][-_A-Za-z0-9]{5,19})"
)
_QQ = re.compile(r"(?:QQ|qq)\s*[:：]?\s*[1-9]\d{4,10}")


def contains_contact(*texts: str | None) -> bool:
    """判断文本里是否出现联系方式。

    发布场景不做静默打码：命中即拒绝，要求用户自己改（《03》4.11 要点 1）。
    """
    for text in texts:
        if not text:
            continue
        if _PHONE.search(text) or _WECHAT.search(text) or _QQ.search(text):
            return True
    return False
