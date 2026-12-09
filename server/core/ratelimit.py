"""进程内滑动窗口限频。

为什么不做成 ASGI 中间件：额度是按接口定的（定价 60 次/分、文案 5 次/分、
智能检索 3 次/10 秒），中间件只拿得到 path，还得在里面维护一张 path→额度
的匹配表；做成路由依赖，额度就写在路由声明旁边，改额度不用翻第二个文件。

为什么不做成装饰器：FastAPI 的依赖注入能先跑鉴权、拿到当前用户再计数，
装饰器要在函数体里自己解析 Authorization 头，等于把鉴权抄一遍。

单进程内有效：uvicorn 单 worker 足够；多 worker / 多实例各算各的。
上多实例时把 `_hits` 换成 Redis 计数即可（《03》6.1 的既定口径），
调用方不用改——接口只有 `SlidingWindowLimiter.check(key)` 一个。
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Callable

from fastapi import Depends, Request

from core.response import BizError
from core.security import get_current_user
from models.user import User


class SlidingWindowLimiter:
    """按 key 计数的滑动窗口。

    时间用单调钟（monotonic），不用 wall clock：机器对时会让 `time.time()`
    往回跳，窗口一倒退，旧记录就永远滑不出去，等于把用户永久封了。
    测试里通过 `now` 参数注入假时钟，不 sleep。
    """

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        now: Callable[[], float] | None = None,
    ):
        if limit <= 0:
            raise ValueError("limit 必须为正整数")
        if window_seconds <= 0:
            raise ValueError("window_seconds 必须为正数")
        self.limit = limit
        self.window_seconds = float(window_seconds)
        self._now = now or time.monotonic
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, float]:
        """记一次请求。返回 (是否放行, 需要等待的秒数)。"""
        now = self._now()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            # 窗口是左闭右开：正好满 window 秒的记录算过期
            while hits and now - hits[0] >= self.window_seconds:
                hits.popleft()
            if len(hits) >= self.limit:
                retry_after = self.window_seconds - (now - hits[0])
                return False, max(retry_after, 0.0)
            hits.append(now)
            return True, 0.0

    def reset(self, key: str | None = None) -> None:
        """清空计数。测试与运维手动解封用。"""
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)

    def remaining(self, key: str) -> int:
        """当前窗口还剩几次额度（不记请求）。"""
        now = self._now()
        with self._lock:
            hits = self._hits.get(key)
            if not hits:
                return self.limit
            while hits and now - hits[0] >= self.window_seconds:
                hits.popleft()
            return max(self.limit - len(hits), 0)


_LIMITERS: dict[str, SlidingWindowLimiter] = {}
_REGISTRY_LOCK = threading.Lock()


def get_limiter(
    name: str,
    limit: int,
    window_seconds: float = 60.0,
    now: Callable[[], float] | None = None,
) -> SlidingWindowLimiter:
    """按名字取（必要时创建）限频器。

    同一个名字必须是同一份额度：模块被重复 import、路由被两个文件各自声明时，
    如果每次都 new 一个，计数就从 1 重新开始，限频形同虚设。
    """
    with _REGISTRY_LOCK:
        limiter = _LIMITERS.get(name)
        if limiter is None:
            limiter = SlidingWindowLimiter(limit, window_seconds, now=now)
            _LIMITERS[name] = limiter
            return limiter
        if limiter.limit != limit or limiter.window_seconds != float(window_seconds):
            raise RuntimeError(
                f"限频器 {name} 已以 {limiter.limit} 次/{limiter.window_seconds:g} 秒注册，"
                f"不能再改成 {limit} 次/{window_seconds:g} 秒；不同额度请换个名字"
            )
        return limiter


def reset_all_limiters() -> None:
    """清空全部计数（测试之间隔离用）。"""
    with _REGISTRY_LOCK:
        for limiter in _LIMITERS.values():
            limiter.reset()


def rate_limit(
    name: str,
    limit: int,
    window_seconds: float = 60.0,
    key: str = "user",
    message: str | None = None,
):
    """路由依赖工厂。

    用法（一行，额度跟着接口走）：

        @router.post("/api/ai/copy", dependencies=[Depends(rate_limit("ai:copy", 5, 60))])

    key="user"：按登录用户计数，需配合 `get_current_user`（未登录会先被 401 拦下）；
    key="ip"：按来源 IP 计数，用于未登录入口（如登录接口防撞库）。
    """
    if key not in ("user", "ip"):
        raise ValueError("key 只支持 'user' 或 'ip'")

    limiter = get_limiter(name, limit, window_seconds)

    def _key_of(request: Request, current: User) -> str:
        if key == "ip":
            client = request.client.host if request.client else "unknown"
            return f"ip:{client}"
        return f"user:{current.id}"

    def dependency(
        request: Request,
        current: User = Depends(get_current_user),
    ) -> None:
        allowed, retry_after = limiter.check(_key_of(request, current))
        if allowed:
            return
        seconds = max(1, math.ceil(retry_after))
        raise BizError(
            429,
            message or f"操作太频繁，请 {seconds} 秒后再试",
            "RATE_LIMITED",
            retry_after=retry_after,
        )

    return dependency
