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
    """业务异常：携带 HTTP 状态码、可展示文案、细分 bizCode 与可选响应头。

    `retry_after` 只给 429 用：全局异常处理器会把它写成 `Retry-After` 头，
    前端拦截器与压测脚本不必解析中文文案就知道等多久。
    """

    def __init__(
        self,
        status: int,
        msg: str,
        biz_code: Optional[str] = None,
        retry_after: Optional[float] = None,
        data: Any = None,
    ):
        self.status = status
        self.msg = msg
        self.biz_code = biz_code
        self.retry_after = retry_after
        self.data = data
        super().__init__(msg)


def fail(
    status: int,
    msg: str,
    biz_code: Optional[str] = None,
    retry_after: Optional[float] = None,
    data: Any = None,
) -> None:
    """在路由或服务层抛业务错误，由全局异常处理器统一输出外壳。"""
    raise BizError(status, msg, biz_code, retry_after=retry_after, data=data)


def ok(data: Any = None, msg: str = "success") -> dict:
    return {"code": 200, "msg": msg, "data": data, "bizCode": None, "traceId": None}
