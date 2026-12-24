"""HTTP middleware registration for the FastAPI application."""

import re
import uuid

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config.config import Settings


class _BodyTooLarge(Exception):
    """_BodyTooLarge 业务异常类：请求体TooLarge类。"""
    pass


class MaxBodySizeMiddleware:
    """Max请求体Size中间件类：Max请求体Size中间件。"""
    def __init__(self, app, max_bytes: int):
        """初始化实例属性。

        功能说明：初始化实例属性。

        参数：
            app：应用。
            max_bytes（int）：入参 max_bytes。

        返回：
            无返回值（None）。
        """
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        """使实例可像函数一样被调用。

        功能说明：使实例可像函数一样被调用。

        参数：
            scope：范围。
            receive：接收。
            send：发送。

        返回：
            返回处理结果。

        异常：
            _BodyTooLarge：出现该错误时抛出，具体条件见函数内 raise 语句。
        """
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        for key, value in scope.get("headers", []):
            if key.lower() == b"content-length":
                try:
                    if int(value) > self.max_bytes:
                        response = JSONResponse(
                            {"detail": "请求体超过大小限制"},
                            status_code=413,
                        )
                        return await response(scope, receive, send)
                except ValueError:
                    pass

        total = 0
        response_started = False

        async def limited_receive():
            """受限接收。

            功能说明：受限接收。

            返回：
                返回处理结果。

            异常：
                _BodyTooLarge：出现该错误时抛出，具体条件见函数内 raise 语句。
            """
            nonlocal total
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > self.max_bytes:
                    raise _BodyTooLarge()
            return message

        async def tracked_send(message):
            """已跟踪发送。

            功能说明：已跟踪发送。

            参数：
                message：消息内容。

            返回：
                无返回值（None）。
            """
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            return await self.app(scope, limited_receive, tracked_send)
        except _BodyTooLarge:
            if not response_started:
                response = JSONResponse(
                    {"detail": "请求体超过大小限制"},
                    status_code=413,
                )
                await response(scope, receive, send)


def configure_middlewares(app: FastAPI, settings: Settings) -> None:
    """配置中间件。

    功能说明：配置中间件。

    参数：
        app（FastAPI）：应用。
        settings（Settings）：设置。

    返回：
        返回处理结果。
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
        """安全请求头。

        功能说明：安全请求头。

        参数：
            request：请求对象。
            call_next：调用下一个。

        返回：
            返回处理结果。
        """
        incoming_request_id = request.headers.get("x-request-id", "")
        request_id = (
            incoming_request_id
            if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", incoming_request_id)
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
