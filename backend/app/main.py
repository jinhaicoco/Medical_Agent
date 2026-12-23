"""ASGI 入口：正式应用工厂位于 ``app.api.app``。

启动请优先使用 ``backend/run.py``（会先校验配置并初始化数据库）。
"""

from app.api.app import app

__all__ = ["app"]
