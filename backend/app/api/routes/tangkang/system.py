from fastapi import APIRouter, HTTPException

from app.config.config import settings
from app.config.jwt_auth import get_secret_key
from app.db import tangkang


router = APIRouter(tags=["TangKang 系统"])


@router.get("/health")
async def health():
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
