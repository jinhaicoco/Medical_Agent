from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_current_user
from app.api.schemas import HealthConnectSyncBatch
from app.db.models import User
from app.db.repositories.audit import write_audit
from app.db.repositories.wearable import (
    disconnect_health_connect,
    health_connect_status,
    list_wearable_records,
    sync_health_connect,
    wearable_daily_summary,
)


router = APIRouter(tags=["Android 健康数据同步"])


@router.post("/wearables/health-connect/sync")
async def sync_android_health_connect(
    item: HealthConnectSyncBatch,
    current_user: User = Depends(get_current_user),
):
    try:
        result = await sync_health_connect(
            current_user.username,
            item.records,
            item.app_version,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await write_audit(
        actor_username=current_user.username,
        action="sync_wearable_data",
        resource_type="wearable_data",
        owner_username=current_user.username,
        detail={
            "provider": result["provider"],
            "received": result["received"],
            "inserted": result["inserted"],
            "updated": result["updated"],
            "unchanged": result["unchanged"],
        },
    )
    return result


@router.get("/wearables/health-connect/status")
async def android_health_connect_status(current_user: User = Depends(get_current_user)):
    return await health_connect_status(current_user.username)


@router.get("/wearables/health-connect/summary")
async def android_health_connect_summary(
    current_user: User = Depends(get_current_user),
    days: int = Query(30, ge=1, le=90),
):
    return await wearable_daily_summary(current_user.username, days)


@router.get("/wearables/health-connect/records")
async def android_health_connect_records(
    current_user: User = Depends(get_current_user),
    record_type: Optional[
        Literal["steps_daily", "heart_rate", "sleep", "weight", "active_calories_daily"]
    ] = Query(None),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="start 不能晚于 end")
    return await list_wearable_records(
        current_user.username,
        record_type,
        start,
        end,
        page,
        page_size,
    )


@router.delete("/wearables/health-connect/data")
async def remove_android_health_data(current_user: User = Depends(get_current_user)):
    deleted = await disconnect_health_connect(current_user.username)
    await write_audit(
        actor_username=current_user.username,
        action="delete_wearable_data",
        resource_type="wearable_data",
        owner_username=current_user.username,
        detail={"provider": "health_connect", "deleted": deleted},
    )
    return {
        "deleted_records": deleted,
        "msg": "后端 Health Connect 同步数据已删除；如需撤销设备读取授权，请同时在 Android Health Connect 设置中撤销。",
    }
