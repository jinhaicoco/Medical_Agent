"""系统接口路由模块（FastAPI APIRouter）。

包含以下接口：
- GET /health：健康检查
- GET /ready：就绪状态
- GET /audit/logs：审计日志
- POST /internal/reminders/dispatch：执行提醒
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from app.agent.checkpoint import persistent_agent
from app.api.dependencies import get_current_user, require_internal_token
from app.config.config import settings
from app.config.jwt_auth import get_secret_key
from app.db.models import AsyncSessionLocal, User
from app.db.migrations import SCHEMA_VERSION
from app.db.repositories.audit import list_audit_logs
from app.services.reminder_service import dispatch_due_reminders


router = APIRouter(tags=["系统"])


@router.get("/health")
async def health():
    """健康检查（接口 GET /health）。

    功能说明：后端接口 GET /health 的处理函数，健康检查并返回结果。

    返回：
        dict：包含 status、version、database 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ok", "version": "2.0.0", "database": "connected"}
    except Exception:
        raise HTTPException(status_code=503, detail="数据库连接异常")


@router.get("/ready")
async def readiness():
    """就绪状态（接口 GET /ready）。

    功能说明：后端接口 GET /ready 的处理函数，就绪状态并返回结果。

    返回：
        dict：包含 status、version、database、schema_version、auth 等 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
        RuntimeError：运行环境或状态异常时抛出。
    """
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
            version = await session.scalar(text("SELECT version FROM schema_migration WHERE id=1"))
        if version != SCHEMA_VERSION:
            raise RuntimeError("schema version mismatch")
        get_secret_key()
        await persistent_agent.check_ready()
        return {
            "status": "ready",
            "version": "2.0.0",
            "database": "ok",
            "schema_version": version,
            "auth": "ok",
            "checkpoint": "ok",
            "environment": settings.ENVIRONMENT,
        }
    except Exception:
        raise HTTPException(status_code=503, detail="服务尚未就绪")


@router.get("/audit/logs")
async def audit_logs(
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """审计日志（接口 GET /audit/logs）。

    功能说明：后端接口 GET /audit/logs 的处理函数，审计日志并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。
        page（int）：页码。
        page_size（int）：每页数量。

    返回：
        返回处理结果。
    """
    return await list_audit_logs(current_user.username, page, page_size)


@router.post("/internal/reminders/dispatch", dependencies=[Depends(require_internal_token)])
async def run_reminders():
    """执行提醒（接口 POST /internal/reminders/dispatch）。

    功能说明：后端接口 POST /internal/reminders/dispatch 的处理函数，执行提醒并返回结果。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    try:
        return await dispatch_due_reminders()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
