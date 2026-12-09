"""错误码登记表与统一异常外壳的测试。

被测对象：`core.errors.ERROR_REGISTRY` 与 `register_exception_handlers`。

登记表的价值在「查得到」：代码里抛了 `INPUT_TOO_VAGUE`，表里没有，
前端按 `bizCode` 分支时就落进 default，只能弹一句兜底文案。
这里同时盯三件事——新码已登记、同一个码不挂在两个 HTTP 状态下、
429 的 `Retry-After` 头真的写进了响应。
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.errors import ERROR_REGISTRY, register_exception_handlers
from core.response import BizError

# 《03》2.3 错误码表里、本期会真实抛出的码
EXPECTED_CODES = {
    400: {"INVALID_PARAM", "CAMPUS_DISABLED", "INPUT_TOO_VAGUE"},
    401: {"UNAUTHORIZED"},
    403: {"NO_PERMISSION", "NOT_PARTICIPANT", "CANNOT_BUY_OWN", "ACCOUNT_DISABLED"},
    404: {"PRODUCT_NOT_FOUND", "TRADE_NOT_FOUND", "CONVERSATION_NOT_FOUND", "NOT_FOUND"},
    429: {"RATE_LIMITED"},
}


def _app_with_handler() -> FastAPI:
    app = FastAPI()

    register_exception_handlers(app)

    @app.get("/boom-429")
    def boom_429():
        raise BizError(429, "操作太频繁，请 3 秒后再试", "RATE_LIMITED", retry_after=2.6)

    @app.get("/boom-403")
    def boom_403():
        raise BizError(403, "账号已禁用，请联系管理员", "ACCOUNT_DISABLED")

    return app


# ---------------------------------------------------------------- 登记表（6 条）

def test_beta_code_input_too_vague_is_registered():
    # 发布文案契约新增的拦截码；漏登记则前端查不到
    assert "INPUT_TOO_VAGUE" in ERROR_REGISTRY[400]


def test_not_found_is_registered():
    # 《03》4.x 的类目 / 校区不存在返回 404 NOT_FOUND，alpha 表里漏了
    assert "NOT_FOUND" in ERROR_REGISTRY[404]


def test_invalid_state_is_registered():
    # 状态机非法迁移（草稿重复上架、终态再迁移）返回 409 INVALID_STATE
    assert "INVALID_STATE" in ERROR_REGISTRY[409]


def test_rate_limited_is_registered():
    assert "RATE_LIMITED" in ERROR_REGISTRY[429]


def test_expected_codes_are_all_registered():
    for status, codes in EXPECTED_CODES.items():
        for code in codes:
            assert code in ERROR_REGISTRY[status], f"{code} 应登记在 {status}"


def test_no_code_appears_under_two_statuses():
    seen: dict[str, int] = {}
    for status, codes in ERROR_REGISTRY.items():
        for code in codes:
            assert code not in seen, f"{code} 同时登记在 {seen.get(code)} 与 {status}"
            seen[code] = status


def test_registry_entries_are_non_empty():
    for status, codes in ERROR_REGISTRY.items():
        assert codes, f"{status} 登记了空列表"


# ---------------------------------------------------------------- 响应外壳（3 条）

def test_429_response_carries_retry_after_header():
    client = TestClient(_app_with_handler())
    response = client.get("/boom-429")
    assert response.status_code == 429
    # 2.6 秒向上取整为 3，前端/压测脚本不用解析中文文案
    assert response.headers["Retry-After"] == "3"


def test_429_body_keeps_unified_shell():
    client = TestClient(_app_with_handler())
    body = client.get("/boom-429").json()
    assert body["code"] == 429
    assert body["bizCode"] == "RATE_LIMITED"
    assert body["data"] is None
    assert body["traceId"]


def test_403_body_reports_biz_code():
    client = TestClient(_app_with_handler())
    body = client.get("/boom-403").json()
    assert body["code"] == 403
    assert body["bizCode"] == "ACCOUNT_DISABLED"
