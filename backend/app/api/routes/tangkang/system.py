"""糖康模式（tangkang schema）系统接口路由模块（FastAPI APIRouter）。

包含以下接口：
- GET /health：健康检查
- GET /ready：就绪状态

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
from fastapi import APIRouter, HTTPException

from app.config.config import settings
from app.config.jwt_auth import get_secret_key
from app.db import tangkang


router = APIRouter(tags=["TangKang 系统"])


@router.get("/health")
async def health():
    """健康检查（接口 GET /health）。

    功能说明：后端接口 GET /health 的处理函数，健康检查并返回结果。

    返回：
        dict：包含 status、version、database、schema_mode 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    try:
        await tangkang.fetch_one("SELECT 1 AS ok")
        return {
            "status": "ok",
            "version": "2.0.0",
            "database": "connected",
            "schema_mode": "tangkang",
        }
    except Exception:
        raise HTTPException(status_code=503, detail="数据库连接异常")


@router.get("/ready")
async def readiness():
    """就绪状态（接口 GET /ready）。

    功能说明：后端接口 GET /ready 的处理函数，就绪状态并返回结果。

    返回：
        dict：包含 status、version、database、schema_mode、objects 等 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    try:
        get_secret_key()
        counts = await tangkang.verify_schema()
        return {
            "status": "ready",
            "version": "2.0.0",
            "database": "ok",
            "schema_mode": "tangkang",
            "objects": counts,
            "auth": "ok",
            "environment": settings.ENVIRONMENT,
        }
    except Exception:
        raise HTTPException(status_code=503, detail="服务尚未就绪")
