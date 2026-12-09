"""限频器与限频依赖的单元测试。

被测对象：`core.ratelimit` 的 `SlidingWindowLimiter`、依赖工厂 `rate_limit`、
注册表 `get_limiter`。

限频是那种「写错了不报错、只在演示现场或被打时炸」的模块：
窗口算错会把用户永久封住，每次请求新建一实例会让额度形同虚设。
所以这里注入假时钟，不 sleep、不依赖真实时间，几毫秒跑完。
"""

import math

import pytest
from starlette.requests import Request

from core.ratelimit import (
    SlidingWindowLimiter,
    get_limiter,
    rate_limit,
    reset_all_limiters,
)
from core.response import BizError


class FakeClock:
    def __init__(self, start: float = 1000.0):
        self.value = start

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


class FakeUser:
    def __init__(self, user_id: int = 1):
        self.id = user_id


def make_request(host: str = "10.0.0.1") -> Request:
    return Request({"type": "http", "client": (host, 12345), "headers": []})


@pytest.fixture(autouse=True)
def _clean_registry():
    reset_all_limiters()
    yield
    reset_all_limiters()


# ---------------------------------------------------------------- 计数器（10 条）

def test_allows_requests_under_limit():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=3, window_seconds=10, now=clock)
    for _ in range(3):
        allowed, retry_after = limiter.check("u:1")
        assert allowed is True
        assert retry_after == 0.0


def test_blocks_request_over_limit():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=3, window_seconds=10, now=clock)
    for _ in range(3):
        limiter.check("u:1")
    allowed, retry_after = limiter.check("u:1")
    assert allowed is False
    assert 0 < retry_after <= 10


def test_window_slides_after_full_window():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=3, window_seconds=10, now=clock)
    for _ in range(3):
        limiter.check("u:1")
    clock.advance(10.0)  # 正好满窗口，左闭右开，旧记录全部过期
    assert limiter.check("u:1")[0] is True


def test_window_keeps_recent_hits():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=2, window_seconds=10, now=clock)
    limiter.check("u:1")          # t=1000
    clock.advance(4)
    limiter.check("u:1")          # t=1004
    clock.advance(4)
    # t=1008：两次都在窗口内，第 3 次应被拒
    assert limiter.check("u:1")[0] is False
    clock.advance(3)              # t=1011，1000 那条过期，放行一次
    assert limiter.check("u:1")[0] is True


def test_different_keys_do_not_share_quota():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window_seconds=10, now=clock)
    assert limiter.check("u:1")[0] is True
    assert limiter.check("u:1")[0] is False
    assert limiter.check("u:2")[0] is True


def test_remaining_counts_down_and_recovers():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=3, window_seconds=10, now=clock)
    assert limiter.remaining("u:1") == 3
    limiter.check("u:1")
    assert limiter.remaining("u:1") == 2
    clock.advance(10)
    assert limiter.remaining("u:1") == 3


def test_remaining_never_negative():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window_seconds=10, now=clock)
    limiter.check("u:1")
    assert limiter.remaining("u:1") == 0


def test_reset_single_key_keeps_others():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, now=clock)
    limiter.check("u:1")
    limiter.check("u:2")
    limiter.reset("u:1")
    assert limiter.check("u:1")[0] is True
    assert limiter.check("u:2")[0] is False


def test_reset_all_keys():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, now=clock)
    limiter.check("u:1")
    limiter.check("u:2")
    limiter.reset()
    assert limiter.check("u:1")[0] is True
    assert limiter.check("u:2")[0] is True


def test_rejects_non_positive_limit():
    with pytest.raises(ValueError):
        SlidingWindowLimiter(limit=0, window_seconds=10)


def test_rejects_non_positive_window():
    with pytest.raises(ValueError):
        SlidingWindowLimiter(limit=1, window_seconds=0)


# ---------------------------------------------------------------- 注册表（4 条）

def test_same_name_returns_same_limiter():
    a = get_limiter("ai:copy", limit=5, window_seconds=60)
    b = get_limiter("ai:copy", limit=5, window_seconds=60)
    assert a is b


def test_same_name_with_different_quota_is_rejected():
    get_limiter("ai:copy", limit=5, window_seconds=60)
    with pytest.raises(RuntimeError):
        get_limiter("ai:copy", limit=10, window_seconds=60)


def test_limiter_counts_survive_repeated_factory_calls():
    # 路由被重复声明或模块重复 import 时，计数不能从 0 重新开始
    rate_limit("pricing:suggest", 2, 60)
    dep = rate_limit("pricing:suggest", 2, 60)
    request = make_request()
    dep(request=request, current=FakeUser(1))
    dep(request=request, current=FakeUser(1))
    with pytest.raises(BizError):
        dep(request=request, current=FakeUser(1))


def test_reset_all_limiters_clears_counters():
    dep = rate_limit("test:reset", 1, 10)
    request = make_request()
    dep(request=request, current=FakeUser(1))
    with pytest.raises(BizError):
        dep(request=request, current=FakeUser(1))
    reset_all_limiters()
    dep(request=request, current=FakeUser(1))  # 不应抛错


# ---------------------------------------------------------------- 依赖（5 条）

def test_dependency_raises_429_with_biz_code():
    dep = rate_limit("test:429", 1, 60)
    request = make_request()
    dep(request=request, current=FakeUser(7))
    with pytest.raises(BizError) as exc_info:
        dep(request=request, current=FakeUser(7))
    err = exc_info.value
    assert err.status == 429
    assert err.biz_code == "RATE_LIMITED"


def test_dependency_message_tells_seconds_to_wait():
    dep = rate_limit("test:msg", 1, 30)
    request = make_request()
    dep(request=request, current=FakeUser(7))
    with pytest.raises(BizError) as exc_info:
        dep(request=request, current=FakeUser(7))
    assert "秒" in exc_info.value.msg
    # 文案里的秒数必须是不小于 1 的整数，不能出现「请 0 秒后再试」
    seconds = int(exc_info.value.msg.split("请")[1].split("秒")[0].strip())
    assert seconds >= 1


def test_dependency_carries_retry_after_metadata():
    dep = rate_limit("test:retry", 1, 60)
    request = make_request()
    dep(request=request, current=FakeUser(7))
    with pytest.raises(BizError) as exc_info:
        dep(request=request, current=FakeUser(7))
    assert 0 < exc_info.value.retry_after <= 60


def test_dependency_supports_custom_message():
    dep = rate_limit("test:custom", 1, 60, message="别点太快")
    request = make_request()
    dep(request=request, current=FakeUser(7))
    with pytest.raises(BizError) as exc_info:
        dep(request=request, current=FakeUser(7))
    assert exc_info.value.msg == "别点太快"


def test_ip_key_isolates_clients():
    dep = rate_limit("test:ip", 1, 60, key="ip")
    dep(request=make_request("1.1.1.1"), current=FakeUser(1))
    with pytest.raises(BizError):
        dep(request=make_request("1.1.1.1"), current=FakeUser(1))
    dep(request=make_request("2.2.2.2"), current=FakeUser(1))  # 换 IP 应放行


def test_rejects_unknown_key_kind():
    with pytest.raises(ValueError):
        rate_limit("test:bad", 1, 60, key="token")


def test_retry_after_rounds_up_for_message():
    # 内部用 math.ceil 取整，界面不出现「请 0.4 秒后再试」这种文案
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window_seconds=0.4, now=clock)
    limiter.check("u:1")
    allowed, retry_after = limiter.check("u:1")
    assert allowed is False
    assert math.ceil(retry_after) == 1
