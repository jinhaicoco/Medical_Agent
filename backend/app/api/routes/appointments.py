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
    """新增预约（接口 POST /appointments）。

    功能说明：后端接口 POST /appointments 的处理函数，新增预约并返回结果。

    参数：
        item（AppointmentCreate，预约创建）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        返回处理结果。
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
    """获取预约（接口 GET /appointments）。

    功能说明：后端接口 GET /appointments 的处理函数，获取预约并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。
        start（Optional[date]，date）：开始。
        end（Optional[date]，date）：结束。
        status（Optional[str]，str）：状态值。
        limit（int）：数量上限。

    返回：
        dict：包含 items 字段的响应字典。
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
    """获取到期预约提醒（接口 GET /appointments/reminders/due）。

    功能说明：后端接口 GET /appointments/reminders/due 的处理函数，获取到期预约提醒并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 items、delivery、message 字段的响应字典。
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
    """确认提醒（接口 POST /appointments/{appointment_id}/reminder/ack）。

    功能说明：后端接口 POST /appointments/{appointment_id}/reminder/ack 的处理函数，确认提醒并返回结果。

    参数：
        appointment_id（int）：记录 ID。
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 msg、appointment 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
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
    """编辑预约（接口 PUT /appointments/{appointment_id}）。

    功能说明：后端接口 PUT /appointments/{appointment_id} 的处理函数，编辑预约并返回结果。

    参数：
        appointment_id（int）：记录 ID。
        item（AppointmentUpdate，预约更新）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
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
    """移除预约（接口 DELETE /appointments/{appointment_id}）。

    功能说明：后端接口 DELETE /appointments/{appointment_id} 的处理函数，移除预约并返回结果。

    参数：
        appointment_id（int）：记录 ID。
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    if not await delete_appointment(current_user.username, appointment_id):
        raise HTTPException(status_code=404, detail="复诊安排不存在或无权删除")
    return {"msg": "复诊安排已删除"}
