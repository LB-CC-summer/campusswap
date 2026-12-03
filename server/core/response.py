from typing import Any, Optional

from pydantic import BaseModel


class Result(BaseModel):
    """统一返回外壳，字段顺序与《03-核心接口设计说明书》2.2 节一致。"""

    code: int = 200
    msg: str = "success"
    data: Any = None
    bizCode: Optional[str] = None
    traceId: Optional[str] = None


class BizError(Exception):
    """业务异常：携带 HTTP 状态码、可展示文案与细分 bizCode。"""

    def __init__(self, status: int, msg: str, biz_code: Optional[str] = None):
        self.status = status
        self.msg = msg
        self.biz_code = biz_code
        super().__init__(msg)


def fail(status: int, msg: str, biz_code: Optional[str] = None) -> None:
    """在路由或服务层抛业务错误，由全局异常处理器统一输出外壳。"""
    raise BizError(status, msg, biz_code)


def ok(data: Any = None, msg: str = "success") -> dict:
    return {"code": 200, "msg": msg, "data": data, "bizCode": None, "traceId": None}
