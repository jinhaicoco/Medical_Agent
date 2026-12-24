"""穿戴设备接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /wearables/health-connect/sync：同步安卓健康连接
- GET /wearables/health-connect/status：安卓健康连接状态
- GET /wearables/health-connect/summary：安卓健康连接摘要
- GET /wearables/health-connect/records：安卓健康连接记录
- DELETE /wearables/health-connect/data：移除安卓健康数据
"""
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
    """同步安卓健康连接（接口 POST /wearables/health-connect/sync）。

    功能说明：后端接口 POST /wearables/health-connect/sync 的处理函数，同步安卓健康连接并返回结果。

    参数：
        item（HealthConnectSyncBatch）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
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
    """安卓健康连接状态（接口 GET /wearables/health-connect/status）。

    功能说明：后端接口 GET /wearables/health-connect/status 的处理函数，安卓健康连接状态并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。

    返回：
        返回处理结果。
    """
    return await health_connect_status(current_user.username)


@router.get("/wearables/health-connect/summary")
async def android_health_connect_summary(
    current_user: User = Depends(get_current_user),
    days: int = Query(30, ge=1, le=90),
):
    """安卓健康连接摘要（接口 GET /wearables/health-connect/summary）。

    功能说明：后端接口 GET /wearables/health-connect/summary 的处理函数，安卓健康连接摘要并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。
        days（int）：天数。

    返回：
        返回处理结果。
    """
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
    """安卓健康连接记录（接口 GET /wearables/health-connect/records）。

    功能说明：后端接口 GET /wearables/health-connect/records 的处理函数，安卓健康连接记录并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。
        record_type（Optional[Literal['steps_daily', 'heart_rate', 'sleep', 'weight', 'active_calories_daily']]，Literalstepsdailyheartratesleepweightactivecaloriesdaily）：类型。
        start（Optional[date]，date）：开始。
        end（Optional[date]，date）：结束。
        page（int）：页码。
        page_size（int）：每页数量。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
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
    """移除安卓健康数据（接口 DELETE /wearables/health-connect/data）。

    功能说明：后端接口 DELETE /wearables/health-connect/data 的处理函数，移除安卓健康数据并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 deleted_records、msg 字段的响应字典。
    """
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
