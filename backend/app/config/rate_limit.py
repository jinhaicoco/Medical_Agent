"""进程内接口限流：登录失败封禁 + 滑动窗口配额。

实现说明：
- 所有计数保存在当前进程内存中，多 worker / 多实例部署时每个进程独立计数，
  生产环境仍应在网关或 Redis 层再做一层全局限流；
- 时间戳统一使用 ``time.monotonic()``，不受系统时钟回拨影响；
- ``asyncio.Lock`` 采用惰性创建，避免在无事件循环的线程（如导入或单测）中报错。
"""
import asyncio
import time
from collections import defaultdict, deque
from typing import Optional

from app.config.config import settings


class RateLimitExceeded(Exception):
    """触发限流时抛出的内部异常，携带建议的重试等待秒数。"""

    def __init__(self, retry_after: int):
        """记录建议的重试等待秒数，供 HTTP 429 的 Retry-After 头使用。"""
        self.retry_after = retry_after
        super().__init__("请求过于频繁")


class LoginRateLimiter:
    """登录接口限流器：滑动窗口统计失败次数，超限后在封禁期内直接拒绝。

    键通常由「客户端 IP」和「账号」组合而成（见路由层 ``_rate_keys``），
    既防止单 IP 爆破多个账号，也防止分布式 IP 撞库单个账号。
    """

    def __init__(self):
        """初始化失败计数、封禁表与惰性锁占位。"""
        # key -> 窗口内失败时间戳队列（左端最旧）
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        # key -> 封禁截止时间（monotonic 时间戳）
        self._blocked_until: dict[str, float] = {}
        # Python 3.9 在没有运行事件循环的线程中无法于导入时创建 asyncio.Lock。
        self._lock: Optional[asyncio.Lock] = None

    @property
    def lock(self) -> asyncio.Lock:
        """惰性创建并返回保护内部字典的异步锁。"""
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def check(self, key: str) -> None:
        """登录前检查该键是否仍处于封禁状态。

        只有「此前已在窗口内失败达到上限」的键才会被封禁；仅查询不会计入失败，
        真正的失败由 ``record_failure`` 记录。

        异常：
            RateLimitExceeded：处于封禁期，或当前窗口失败次数已达上限（此时
            开始封禁并立即拒绝）。
        """
        async with self.lock:
            now = time.monotonic()
            blocked_until = self._blocked_until.get(key, 0)
            if blocked_until > now:
                raise RateLimitExceeded(max(1, int(blocked_until - now)))
            attempts = self._attempts[key]
            # 丢弃滑动窗口之外的旧失败记录。
            while attempts and attempts[0] < now - settings.LOGIN_RATE_WINDOW_SECONDS:
                attempts.popleft()
            if len(attempts) >= settings.LOGIN_MAX_ATTEMPTS:
                self._blocked_until[key] = now + settings.LOGIN_BLOCK_SECONDS
                raise RateLimitExceeded(settings.LOGIN_BLOCK_SECONDS)
            # 键数量过多时顺带清理过期项，防止内存无限增长。
            if len(self._attempts) > 10000:
                self._cleanup(now)

    async def record_failure(self, key: str) -> None:
        """记录一次登录失败（密码错误等），放入当前滑动窗口。"""
        async with self.lock:
            now = time.monotonic()
            attempts = self._attempts[key]
            while attempts and attempts[0] < now - settings.LOGIN_RATE_WINDOW_SECONDS:
                attempts.popleft()
            attempts.append(now)

    async def clear(self, key: str) -> None:
        """登录成功后清空该键的失败记录与封禁状态。"""
        async with self.lock:
            self._attempts.pop(key, None)
            self._blocked_until.pop(key, None)

    def _cleanup(self, now: float) -> None:
        """清理已过封禁期的键，以及窗口内已无失败记录的键（调用方需持锁）。"""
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
    """通用滑动窗口限流器：任意 ``window_seconds`` 秒内最多 ``max_requests`` 次。

    用于 AI 对话、图片识别、文章刷新等接口的按用户配额控制。
    """

    def __init__(self, max_requests: int, window_seconds: int):
        """初始化配额与窗口长度（小于 1 的值会被钳制为 1）。"""
        # 至少允许 1 次、窗口至少 1 秒，避免配置为 0 导致所有请求被拒或除零。
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        # key -> 窗口内成功获取配额的时间戳队列（左端最旧）
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock: Optional[asyncio.Lock] = None

    @property
    def lock(self) -> asyncio.Lock:
        """惰性创建并返回保护内部字典的异步锁。"""
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def acquire(self, key: str) -> None:
        """尝试为 ``key`` 占用一次配额；成功即记录时间戳，超限则抛异常。

        异常：
            RateLimitExceeded：窗口内配额已用完，``retry_after`` 为最早一条
            记录滑出窗口所需的秒数（向上取整且至少 1 秒）。
        """
        async with self.lock:
            now = time.monotonic()
            events = self._events[key]
            # 移除已滑出窗口的记录，只保留当前仍计入配额的请求。
            while events and events[0] <= now - self.window_seconds:
                events.popleft()
            if len(events) >= self.max_requests:
                retry_after = max(1, int(events[0] + self.window_seconds - now) + 1)
                raise RateLimitExceeded(retry_after)
            events.append(now)
            if len(self._events) > 10000:
                self._cleanup(now)

    def _cleanup(self, now: float) -> None:
        """清理窗口内已无有效记录的键（调用方需持锁）。"""
        for key in list(self._events):
            events = self._events[key]
            while events and events[0] <= now - self.window_seconds:
                events.popleft()
            if not events:
                self._events.pop(key, None)


# 模块级单例：登录限流与各业务接口限流器（配额来自配置）。
login_rate_limiter = LoginRateLimiter()
ai_rate_limiter = SlidingWindowLimiter(settings.AI_MAX_REQUESTS, settings.AI_RATE_WINDOW_SECONDS)
vision_rate_limiter = SlidingWindowLimiter(settings.VISION_MAX_REQUESTS, settings.VISION_RATE_WINDOW_SECONDS)
article_refresh_rate_limiter = SlidingWindowLimiter(
    settings.ARTICLE_REFRESH_MAX_REQUESTS, settings.ARTICLE_REFRESH_WINDOW_SECONDS
)


async def enforce_limit(limiter: SlidingWindowLimiter, key: str) -> None:
    """消费一次配额，超限时转换为带 ``Retry-After`` 头的 HTTP 429。

    异常：
        HTTPException(429)：请求过于频繁，请稍后再试。
    """
    try:
        await limiter.acquire(key)
    except RateLimitExceeded as exc:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=429,
            detail="请求过于频繁，请稍后再试",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
