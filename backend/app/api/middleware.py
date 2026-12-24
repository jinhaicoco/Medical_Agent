"""HTTP 中间件：请求体大小限制、CORS 与安全响应头。

执行顺序（Starlette 后注册先执行）：安全请求头/请求 ID → 请求体大小限制 → CORS → 路由。
"""

import re
import uuid

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config.config import Settings


# 合法的 X-Request-ID 只允许字母数字、下划线和短横线，最多 64 位，防止日志注入。
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")


class _BodyTooLarge(Exception):
    """内部信号：流式读取请求体时累计字节数超过上限，用于中断下游处理。"""


def _payload_too_large_response() -> JSONResponse:
    """构造统一的 413 响应。"""
    return JSONResponse({"detail": "请求体超过大小限制"}, status_code=413)


class MaxBodySizeMiddleware:
    """ASGI 请求体大小限制中间件。

    两层防护：
    1. 请求头带 ``Content-Length`` 且超限时直接返回 413，避免读取请求体；
    2. 对分块传输等没有可信 ``Content-Length`` 的请求，在 ``receive`` 包装层
       累计实际读取字节数，超限时抛出 ``_BodyTooLarge`` 并转成 413。
    """

    def __init__(self, app, max_bytes: int):
        """记录被包装的 ASGI 应用与请求体字节上限。"""
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        """ASGI 入口：非 HTTP 连接（如 websocket/lifespan）原样放行。"""
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        # 第一层：快速拒绝声明超限的请求。
        for key, value in scope.get("headers", []):
            if key.lower() == b"content-length":
                try:
                    if int(value) > self.max_bytes:
                        return await _payload_too_large_response()(scope, receive, send)
                except ValueError:
                    # 非法 Content-Length 不在这里报错，交给下游按实际读取量判断。
                    pass

        total = 0
        response_started = False

        async def limited_receive():
            """包装 ASGI receive：累计请求体字节数，超限时中断本次请求。"""
            nonlocal total
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > self.max_bytes:
                    raise _BodyTooLarge()
            return message

        async def tracked_send(message):
            """包装 ASGI send：记录响应是否已开始，避免重复发送 413。"""
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            return await self.app(scope, limited_receive, tracked_send)
        except _BodyTooLarge:
            # 只有在响应尚未开始写回时才能替换为 413，否则只能断开连接。
            if not response_started:
                await _payload_too_large_response()(scope, receive, send)


def configure_middlewares(app: FastAPI, settings: Settings) -> None:
    """为应用注册 CORS、请求体限制与安全响应头中间件。

    CORS 允许携带凭证时不能使用通配符 ``*``，因此这里显式判断来源列表。
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_origins != ["*"],
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Internal-Token", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(MaxBodySizeMiddleware, max_bytes=settings.MAX_REQUEST_BYTES)

    @app.middleware("http")
    async def security_headers(request, call_next):
        """为每个请求生成/透传请求 ID，并追加基础安全响应头。

        - 外部传入的 ``X-Request-ID`` 校验格式后复用，否则生成 UUID；
        - 请求 ID 写入 ``request.state.request_id``，供异常处理器和日志关联；
        - 健康数据属于敏感信息，统一禁止缓存（``no-store``）与页面嵌套。
        """
        incoming_request_id = request.headers.get("x-request-id", "")
        request_id = (
            incoming_request_id
            if _REQUEST_ID_PATTERN.fullmatch(incoming_request_id)
            else uuid.uuid4().hex
        )
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response
