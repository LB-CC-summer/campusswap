import traceback
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse

from core.response import BizError

# 错误码登记：HTTP 码 -> 可选 bizCode 集合，口径取自《03-核心接口设计说明书》2.3 节
ERROR_REGISTRY: dict[int, list[str]] = {
    400: ["INVALID_PARAM", "CAMPUS_DISABLED", "INPUT_TOO_VAGUE"],
    401: ["UNAUTHORIZED"],
    403: ["NO_PERMISSION", "NOT_PARTICIPANT", "CANNOT_BUY_OWN", "ACCOUNT_DISABLED"],
    404: ["PRODUCT_NOT_FOUND", "TRADE_NOT_FOUND", "CONVERSATION_NOT_FOUND", "NOT_FOUND"],
    409: ["PRODUCT_LOCKED", "ORDER_DUPLICATED", "TRADE_STATUS_CONFLICT",
          "EXCHANGE_ALREADY_ACTIVE", "GRANT_ALREADY_ACTIVE", "ACCOUNT_EXISTS",
          "INVALID_STATE"],
    429: ["RATE_LIMITED"],
    500: ["SERVER_ERROR"],
    502: ["UPSTREAM_ERROR"],
    504: ["UPSTREAM_TIMEOUT"],
}


def _body(
    status: int,
    msg: str,
    biz_code: str | None,
    trace_id: str | None,
    data=None,
) -> dict:
    return {
        "code": status,
        "msg": msg,
        "data": data,
        "bizCode": biz_code,
        "traceId": trace_id,
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def trace_middleware(request: Request, call_next):
        trace_id = request.headers.get("X-Trace-Id") or uuid.uuid4().hex
        request.state.trace_id = trace_id
        response = await call_next(request)
        response.headers["X-Trace-Id"] = trace_id
        return response

    @app.exception_handler(BizError)
    async def biz_error_handler(request: Request, exc: BizError):
        headers = {}
        # 429 带 Retry-After：前端不必解析中文文案，压测脚本也能照此退避
        retry_after = getattr(exc, "retry_after", None)
        if retry_after is not None:
            headers["Retry-After"] = str(max(1, int(round(retry_after))))
        return JSONResponse(
            status_code=exc.status,
            content=_body(
                exc.status,
                exc.msg,
                exc.biz_code,
                getattr(request.state, "trace_id", None),
                getattr(exc, "data", None),
            ),
            headers=headers or None,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=400,
            content=_body(400, "参数不合法", "INVALID_PARAM", getattr(request.state, "trace_id", None)),
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(request: Request, exc: HTTPException):
        biz_code = "NO_PERMISSION" if exc.status_code == 403 else None
        return JSONResponse(
            status_code=exc.status_code,
            content=_body(exc.status, str(exc.detail), biz_code, getattr(request.state, "trace_id", None)),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        traceback.print_exc()
        return JSONResponse(
            status_code=500,
            content=_body(500, "服务端异常", "SERVER_ERROR", getattr(request.state, "trace_id", None)),
        )
