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
    return await create_appointment(current_user.username, item.model_dump())


@router.get("/appointments")
async def get_appointments(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    status: Optional[str] = Query(None, pattern=r"^(scheduled|completed|cancelled)$"),
    limit: int = Query(100, ge=1, le=500),
):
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
    if not await delete_appointment(current_user.username, appointment_id):
        raise HTTPException(status_code=404, detail="复诊安排不存在或无权删除")
    return {"msg": "复诊安排已删除"}
