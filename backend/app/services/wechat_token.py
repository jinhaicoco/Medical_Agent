"""Shared WeChat server access-token cache.

WeChat may invalidate older tokens when a new one is requested, so every
component must reuse this single cache instead of fetching independently.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Optional

import httpx

from app.config.config import settings


_access_token: Optional[str] = None
_access_token_expires_at = datetime.min
_token_lock: Optional[asyncio.Lock] = None


def _lock() -> asyncio.Lock:
    """加锁。

    返回：
        asyncio.Lock：变量 _token_lock 的值。
    """
    global _token_lock
    if _token_lock is None:
        _token_lock = asyncio.Lock()
    return _token_lock


async def get_wechat_access_token(force_refresh: bool = False) -> str:
    """获取微信访问令牌。

    参数：
        force_refresh (bool)：force刷新。

    返回：
        str：变量 _access_token 的值。

    异常：
        RuntimeError：微信 AppID/AppSecret 未配置。
        RuntimeError：微信 access_token 获取失败。
        RuntimeError：运行环境或状态异常时抛出。
    """
    global _access_token, _access_token_expires_at
    async with _lock():
        if (
            not force_refresh
            and _access_token
            and datetime.now() < _access_token_expires_at
        ):
            return _access_token
        if not settings.WECHAT_APPID or not settings.WECHAT_SECRET:
            raise RuntimeError("微信 AppID/AppSecret 未配置")
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                "https://api.weixin.qq.com/cgi-bin/token",
                data={
                    "grant_type": "client_credential",
                    "appid": settings.WECHAT_APPID,
                    "secret": settings.WECHAT_SECRET,
                },
            )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not payload.get("access_token"):
            raise RuntimeError("微信 access_token 获取失败")
        _access_token = payload["access_token"]
        _access_token_expires_at = datetime.now() + timedelta(
            seconds=max(60, int(payload.get("expires_in", 7200)) - 120)
        )
        return _access_token
