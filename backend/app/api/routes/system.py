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
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ok", "version": "2.0.0", "database": "connected"}
    except Exception:
        raise HTTPException(status_code=503, detail="数据库连接异常")


@router.get("/ready")
async def readiness():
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
    return await list_audit_logs(current_user.username, page, page_size)


@router.post("/internal/reminders/dispatch", dependencies=[Depends(require_internal_token)])
async def run_reminders():
    try:
        return await dispatch_due_reminders()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
