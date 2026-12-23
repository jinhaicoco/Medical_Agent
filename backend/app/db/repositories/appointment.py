from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, update

from app.db.models import AsyncSessionLocal, CareAppointment, UserNotification


def appointment_payload(item: CareAppointment) -> dict:
    return {
        "id": item.id,
        "title": item.title,
        "provider": item.provider,
        "location": item.location,
        "appointment_at": item.appointment_at,
        "reminder_at": item.reminder_at,
        "reminder_minutes_before": max(
            0, int((item.appointment_at - item.reminder_at).total_seconds() // 60)
        ),
        "reminder_acknowledged_at": item.reminder_acknowledged_at,
        "status": item.status,
        "notes": item.notes,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


async def create_appointment(username: str, values: dict) -> dict:
    appointment_at = values.pop("appointment_at")
    reminder_minutes = values.pop("reminder_minutes_before", 1440)
    item = CareAppointment(
        username=username,
        appointment_at=appointment_at,
        reminder_at=appointment_at - timedelta(minutes=reminder_minutes),
        **values,
    )
    async with AsyncSessionLocal() as session:
        session.add(item)
        await session.commit()
        await session.refresh(item)
        return appointment_payload(item)


async def list_appointments(
    username: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    status: Optional[str] = None,
    limit: int = 100,
) -> list[dict]:
    conditions = [CareAppointment.username == username]
    if start is not None:
        conditions.append(CareAppointment.appointment_at >= start)
    if end is not None:
        conditions.append(CareAppointment.appointment_at < end)
    if status is not None:
        conditions.append(CareAppointment.status == status)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(CareAppointment)
            .where(*conditions)
            .order_by(CareAppointment.appointment_at.asc(), CareAppointment.id.asc())
            .limit(min(max(limit, 1), 500))
        )
        return [appointment_payload(item) for item in result.scalars().all()]


async def update_appointment(
    username: str,
    appointment_id: int,
    values: dict,
) -> Optional[dict]:
    async with AsyncSessionLocal() as session:
        item = await session.scalar(
            select(CareAppointment).where(
                CareAppointment.id == appointment_id,
                CareAppointment.username == username,
            )
        )
        if item is None:
            return None

        old_appointment_at = item.appointment_at
        old_reminder_at = item.reminder_at
        old_minutes = max(
            0, int((old_appointment_at - old_reminder_at).total_seconds() // 60)
        )
        appointment_at = values.pop("appointment_at", None) or old_appointment_at
        reminder_minutes = values.pop("reminder_minutes_before", None)
        if reminder_minutes is None:
            reminder_minutes = old_minutes

        for key, value in values.items():
            setattr(item, key, value)
        item.appointment_at = appointment_at
        item.reminder_at = appointment_at - timedelta(minutes=reminder_minutes)
        if appointment_at != old_appointment_at or reminder_minutes != old_minutes:
            item.reminder_acknowledged_at = None
            await session.execute(
                update(UserNotification)
                .where(
                    UserNotification.username == username,
                    UserNotification.kind == "appointment_due",
                    UserNotification.resource_type == "appointment",
                    UserNotification.resource_id == str(item.id),
                    UserNotification.is_active.is_(True),
                )
                .values(is_active=False, is_read=True, read_at=datetime.now(), updated_at=datetime.now())
            )
        if item.status != "scheduled":
            await session.execute(
                update(UserNotification)
                .where(
                    UserNotification.username == username,
                    UserNotification.kind == "appointment_due",
                    UserNotification.resource_type == "appointment",
                    UserNotification.resource_id == str(item.id),
                    UserNotification.is_active.is_(True),
                )
                .values(is_active=False, is_read=True, read_at=datetime.now(), updated_at=datetime.now())
            )
        item.updated_at = datetime.now()
        await session.commit()
        await session.refresh(item)
        return appointment_payload(item)


async def delete_appointment(username: str, appointment_id: int) -> bool:
    async with AsyncSessionLocal() as session:
        item = await session.scalar(
            select(CareAppointment).where(
                CareAppointment.id == appointment_id,
                CareAppointment.username == username,
            )
        )
        if item is None:
            return False
        await session.execute(
            update(UserNotification)
            .where(
                UserNotification.username == username,
                UserNotification.kind == "appointment_due",
                UserNotification.resource_type == "appointment",
                UserNotification.resource_id == str(item.id),
                UserNotification.is_active.is_(True),
            )
            .values(is_active=False, is_read=True, read_at=datetime.now(), updated_at=datetime.now())
        )
        await session.delete(item)
        await session.commit()
        return True


async def due_appointment_reminders(username: str, now: Optional[datetime] = None) -> list[dict]:
    now = now or datetime.now()
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(CareAppointment)
            .where(
                CareAppointment.username == username,
                CareAppointment.status == "scheduled",
                CareAppointment.reminder_at <= now,
                CareAppointment.appointment_at > now,
                CareAppointment.reminder_acknowledged_at.is_(None),
            )
            .order_by(CareAppointment.reminder_at.asc())
            .limit(100)
        )
        return [appointment_payload(item) for item in result.scalars().all()]


async def acknowledge_appointment_reminder(
    username: str,
    appointment_id: int,
    now: Optional[datetime] = None,
) -> Optional[dict]:
    now = now or datetime.now()
    async with AsyncSessionLocal() as session:
        item = await session.scalar(
            select(CareAppointment).where(
                CareAppointment.id == appointment_id,
                CareAppointment.username == username,
                CareAppointment.status == "scheduled",
            )
        )
        if item is None:
            return None
        if item.reminder_at > now or item.appointment_at <= now:
            raise ValueError("该复诊提醒当前不在可确认时间范围")
        if item.reminder_acknowledged_at is None:
            item.reminder_acknowledged_at = now
            item.updated_at = now
            await session.execute(
                update(UserNotification)
                .where(
                    UserNotification.username == username,
                    UserNotification.kind == "appointment_due",
                    UserNotification.resource_type == "appointment",
                    UserNotification.resource_id == str(item.id),
                    UserNotification.is_active.is_(True),
                )
                .values(is_active=False, is_read=True, read_at=now, updated_at=now)
            )
            await session.commit()
            await session.refresh(item)
        return appointment_payload(item)
