"""预约接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /appointments：新增预约
- GET /appointments：获取预约
- GET /appointments/reminders/due：获取到期预约提醒
- POST /appointments/{appointment_id}/reminder/ack：确认提醒
- PUT /appointments/{appointment_id}：编辑预约
- DELETE /appointments/{appointment_id}：移除预约
"""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.common import optional_date_range
from app.api.dependencies import get_current_user
from app.api.schemas import AppointmentCreate, AppointmentUpdate
from app.db.models import User
from app.db.repositories.appointment import (
    acknowledge_appointment_reminder,
    create_appointment,
    delete_appointment,
    due_appointment_reminders,
    list_appointments,
    update_appointment,
)


router = APIRouter(tags=["复诊安排"])


@router.post("/appointments", status_code=201)
async def add_appointment(
    item: AppointmentCreate,
    current_user: User = Depends(get_current_user),
):
    """新增预约（POST /appointments）。

    参数：
        item (AppointmentCreate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return await create_appointment(current_user.username, item.model_dump())


@router.get("/appointments")
async def get_appointments(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    status: Optional[str] = Query(None, pattern=r"^(scheduled|completed|cancelled)$"),
    limit: int = Query(100, ge=1, le=500),
):
    """获取预约（GET /appointments）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        status (Optional[str])：状态值。
        limit (int)：数量上限。

    返回：
        dict：包含 items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = optional_date_range(start, end, max_days=366 * 5)
    return {
        "items": await list_appointments(
            current_user.username,
            start_dt,
            end_dt,
            status,
            limit,
        )
    }


@router.get("/appointments/reminders/due")
async def get_due_appointment_reminders(current_user: User = Depends(get_current_user)):
    """获取到期预约提醒（GET /appointments/reminders/due）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 items、delivery、message 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    items = await due_appointment_reminders(current_user.username)
    return {
        "items": items,
        "delivery": "pull",
        "message": "客户端可在应用打开时查询并展示提醒；该接口不主动推送通知。",
    }


@router.post("/appointments/{appointment_id}/reminder/ack")
async def acknowledge_reminder(
    appointment_id: int,
    current_user: User = Depends(get_current_user),
):
    """确认提醒（POST /appointments/{appointment_id}/reminder/ack）。

    参数：
        appointment_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、appointment 字段的字典。

    异常：
        HTTPException(409)：透传底层异常信息（exc）。
        HTTPException(404)：复诊安排不存在或已取消。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    try:
        item = await acknowledge_appointment_reminder(
            current_user.username,
            appointment_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if item is None:
        raise HTTPException(status_code=404, detail="复诊安排不存在或已取消")
    return {"msg": "提醒已确认", "appointment": item}


@router.put("/appointments/{appointment_id}")
async def edit_appointment(
    appointment_id: int,
    item: AppointmentUpdate,
    current_user: User = Depends(get_current_user),
):
    """编辑预约（PUT /appointments/{appointment_id}）。

    参数：
        appointment_id (int)：记录 ID。
        item (AppointmentUpdate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（编辑预约（PUT /appointments/{appointment_id}） 的结果）。

    异常：
        HTTPException(404)：复诊安排不存在或无权操作。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    result = await update_appointment(
        current_user.username,
        appointment_id,
        item.model_dump(exclude_unset=True),
    )
    if result is None:
        raise HTTPException(status_code=404, detail="复诊安排不存在或无权操作")
    return result


@router.delete("/appointments/{appointment_id}")
async def remove_appointment(
    appointment_id: int,
    current_user: User = Depends(get_current_user),
):
    """移除预约（DELETE /appointments/{appointment_id}）。

    参数：
        appointment_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：复诊安排不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await delete_appointment(current_user.username, appointment_id):
        raise HTTPException(status_code=404, detail="复诊安排不存在或无权删除")
    return {"msg": "复诊安排已删除"}
