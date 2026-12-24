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
    """同步安卓健康连接（POST /wearables/health-connect/sync）。

    参数：
        item (HealthConnectSyncBatch)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（同步安卓健康连接（POST /wearables/health-connect/sync） 的结果）。

    异常：
        HTTPException(409)：透传底层异常信息（exc）。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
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
    """安卓健康连接状态（GET /wearables/health-connect/status）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return await health_connect_status(current_user.username)


@router.get("/wearables/health-connect/summary")
async def android_health_connect_summary(
    current_user: User = Depends(get_current_user),
    days: int = Query(30, ge=1, le=90),
):
    """安卓健康连接摘要（GET /wearables/health-connect/summary）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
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
    """安卓健康连接记录（GET /wearables/health-connect/records）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        record_type (Optional[Literal['steps_daily', 'heart_rate', 'sleep', 'weight', 'active_calories_daily']])：类型。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(422)：start 不能晚于 end。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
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
    """移除安卓健康数据（DELETE /wearables/health-connect/data）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 deleted_records、msg 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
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
