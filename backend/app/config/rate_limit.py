import asyncio
import time
from collections import defaultdict, deque
from typing import Optional

from app.config.config import settings


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after
        super().__init__("请求过于频繁")


class LoginRateLimiter:
    """进程内登录限流；多实例部署应在网关/Nginx/Redis 再做一层限流。"""

    def __init__(self):
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self._blocked_until: dict[str, float] = {}
        # Python 3.9 在没有运行事件循环的线程中无法于导入时创建 asyncio.Lock。
        self._lock: Optional[asyncio.Lock] = None

    @property
    def lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def check(self, key: str) -> None:
        async with self.lock:
            now = time.monotonic()
            blocked_until = self._blocked_until.get(key, 0)
            if blocked_until > now:
                raise RateLimitExceeded(max(1, int(blocked_until - now)))
            attempts = self._attempts[key]
            while attempts and attempts[0] < now - settings.LOGIN_RATE_WINDOW_SECONDS:
                attempts.popleft()
            if len(attempts) >= settings.LOGIN_MAX_ATTEMPTS:
                self._blocked_until[key] = now + settings.LOGIN_BLOCK_SECONDS
                raise RateLimitExceeded(settings.LOGIN_BLOCK_SECONDS)
            if len(self._attempts) > 10000:
                self._cleanup(now)

    async def record_failure(self, key: str) -> None:
        async with self.lock:
            now = time.monotonic()
            attempts = self._attempts[key]
            while attempts and attempts[0] < now - settings.LOGIN_RATE_WINDOW_SECONDS:
                attempts.popleft()
            attempts.append(now)

    async def clear(self, key: str) -> None:
        async with self.lock:
            self._attempts.pop(key, None)
            self._blocked_until.pop(key, None)

    def _cleanup(self, now: float) -> None:
        expired = [key for key, until in self._blocked_until.items() if until <= now]
        for key in expired:
            self._blocked_until.pop(key, None)
        for key in list(self._attempts):
            attempts = self._attempts[key]
            while attempts and attempts[0] < now - settings.LOGIN_RATE_WINDOW_SECONDS:
                attempts.popleft()
            if not attempts:
                self._attempts.pop(key, None)


class SlidingWindowLimiter:
    """按固定窗口消费配额的进程内限流器。"""

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock: Optional[asyncio.Lock] = None

    @property
    def lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def acquire(self, key: str) -> None:
        async with self.lock:
            now = time.monotonic()
            events = self._events[key]
            while events and events[0] <= now - self.window_seconds:
                events.popleft()
            if len(events) >= self.max_requests:
                retry_after = max(1, int(events[0] + self.window_seconds - now) + 1)
                raise RateLimitExceeded(retry_after)
            events.append(now)
            if len(self._events) > 10000:
                self._cleanup(now)

    def _cleanup(self, now: float) -> None:
        for key in list(self._events):
            events = self._events[key]
            while events and events[0] <= now - self.window_seconds:
                events.popleft()
            if not events:
                self._events.pop(key, None)


login_rate_limiter = LoginRateLimiter()
ai_rate_limiter = SlidingWindowLimiter(settings.AI_MAX_REQUESTS, settings.AI_RATE_WINDOW_SECONDS)
vision_rate_limiter = SlidingWindowLimiter(settings.VISION_MAX_REQUESTS, settings.VISION_RATE_WINDOW_SECONDS)


async def enforce_limit(limiter: SlidingWindowLimiter, key: str) -> None:
    try:
        await limiter.acquire(key)
    except RateLimitExceeded as exc:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=429,
            detail="请求过于频繁，请稍后再试",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
