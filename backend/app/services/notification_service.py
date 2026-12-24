"""通知收件箱和周期提醒事件同步；不在日志中输出通知正文或健康数据。"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.db.models import (
    AsyncSessionLocal,
    CareAppointment,
    MedicinePlan,
    UserNotification,
    UserNotificationPreference,
)
from app.db.repositories.medicine_plan import due_reminders


def _preference_payload(item: UserNotificationPreference) -> dict:
    """偏好设置数据。

    功能说明：偏好设置数据。

    参数：
        item（UserNotificationPreference，用户通知Preference）：单条数据对象。

    返回：
        dict：函数处理结果。
    """
    return {
        "in_app_enabled": item.in_app_enabled,
        "wechat_enabled": item.wechat_enabled,
        "quiet_start": item.quiet_start,
        "quiet_end": item.quiet_end,
        "timezone": item.timezone,
        "updated_at": item.updated_at,
    }


async def get_preferences(username: str) -> dict:
    """获取偏好设置。

    功能说明：获取偏好设置。

    参数：
        username（str）：用户名。

    返回：
        dict：函数处理结果。
    """
    async with AsyncSessionLocal() as session:
        item = await session.scalar(
            select(UserNotificationPreference).where(
                UserNotificationPreference.username == username
            )
        )
        if item is None:
            return {
                "in_app_enabled": True,
                "wechat_enabled": True,
                "quiet_start": None,
                "quiet_end": None,
                "timezone": "Asia/Shanghai",
                "updated_at": None,
            }
        return _preference_payload(item)


async def update_preferences(username: str, values: dict) -> dict:
    """更新偏好设置。

    功能说明：更新偏好设置。

    参数：
        username（str）：用户名。
        values（dict）：数值。

    返回：
        dict：函数处理结果。
    """
    async with AsyncSessionLocal() as session:
        item = await session.scalar(
            select(UserNotificationPreference).where(
                UserNotificationPreference.username == username
            )
        )
        if item is None:
            item = UserNotificationPreference(username=username)
            session.add(item)
            await session.flush()
        for key, value in values.items():
            setattr(item, key, value)
        item.updated_at = datetime.now()
        await session.commit()
        await session.refresh(item)
        return _preference_payload(item)


def _inside_quiet_hours(now: datetime, start, end) -> bool:
    """insidequiet小时。

    功能说明：insidequiet小时。

    参数：
        now（datetime）：当前时间。
        start：开始。
        end：结束。

    返回：
        bool：函数处理结果。
    """
    current_time = now.time().replace(tzinfo=None)
    if start < end:
        return start <= current_time < end
    # 跨午夜的免打扰窗口，例如 22:00-07:00。
    return current_time >= start or current_time < end


async def can_send_wechat(username: str, now: datetime | None = None) -> bool:
    """判断能否发送微信。

    功能说明：判断能否发送微信。

    参数：
        username（str）：用户名。
        now（datetime | None，datetimeNone）：当前时间。

    返回：
        bool：函数处理结果。
    """
    preferences = await get_preferences(username)
    if not preferences["wechat_enabled"]:
        return False
    start = preferences["quiet_start"]
    end = preferences["quiet_end"]
    if start is None or end is None:
        return True
    timezone = ZoneInfo(preferences["timezone"] or "Asia/Shanghai")
    local_now = (now or datetime.now().astimezone()).astimezone(timezone)
    return not _inside_quiet_hours(local_now, start, end)


def _notification_payload(item: UserNotification) -> dict:
    """通知数据。

    功能说明：通知数据。

    参数：
        item（UserNotification，用户通知）：单条数据对象。

    返回：
        dict：函数处理结果。
    """
    return {
        "id": item.id,
        "kind": item.kind,
        "title": item.title,
        "body": item.body,
        "resource_type": item.resource_type,
        "resource_id": item.resource_id,
        "data": item.data_json or {},
        "is_read": item.is_read,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


async def list_notifications(
    username: str,
    page: int = 1,
    page_size: int = 20,
    unread_only: bool = False,
) -> dict:
    """列出通知。

    功能说明：列出通知。

    参数：
        username（str）：用户名。
        page（int）：页码。
        page_size（int）：每页数量。
        unread_only（bool）：未读仅。

    返回：
        dict：函数处理结果。
    """
    from sqlalchemy import func

    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    conditions = [
        UserNotification.username == username,
        UserNotification.is_active.is_(True),
    ]
    if unread_only:
        conditions.append(UserNotification.is_read.is_(False))
    async with AsyncSessionLocal() as session:
        total = await session.scalar(
            select(func.count()).select_from(UserNotification).where(*conditions)
        )
        result = await session.execute(
            select(UserNotification)
            .where(*conditions)
            .order_by(UserNotification.created_at.desc(), UserNotification.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [_notification_payload(item) for item in result.scalars().all()]
        unread_count = await session.scalar(
            select(func.count())
            .select_from(UserNotification)
            .where(
                UserNotification.username == username,
                UserNotification.is_active.is_(True),
                UserNotification.is_read.is_(False),
            )
        )
    return {
        "items": items,
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
        "unread_count": int(unread_count or 0),
    }


async def mark_notification_read(username: str, notification_id: int) -> bool:
    """标记通知读取。

    功能说明：标记通知读取。

    参数：
        username（str）：用户名。
        notification_id（int）：记录 ID。

    返回：
        bool：函数处理结果。
    """
    now = datetime.now()
    async with AsyncSessionLocal() as session:
        item = await session.scalar(
            select(UserNotification).where(
                UserNotification.id == notification_id,
                UserNotification.username == username,
                UserNotification.is_active.is_(True),
            )
        )
        if item is None:
            return False
        item.is_read = True
        item.read_at = item.read_at or now
        item.updated_at = now
        await session.commit()
        return True


async def mark_all_notifications_read(username: str) -> int:
    """标记全部通知读取。

    功能说明：标记全部通知读取。

    参数：
        username（str）：用户名。

    返回：
        int：函数处理结果。
    """
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            update(UserNotification)
            .where(
                UserNotification.username == username,
                UserNotification.is_active.is_(True),
                UserNotification.is_read.is_(False),
            )
            .values(is_read=True, read_at=datetime.now(), updated_at=datetime.now())
        )
        await session.commit()
        return int(result.rowcount or 0)


async def dismiss_notification(username: str, notification_id: int) -> bool:
    """忽略通知。

    功能说明：忽略通知。

    参数：
        username（str）：用户名。
        notification_id（int）：记录 ID。

    返回：
        bool：函数处理结果。
    """
    async with AsyncSessionLocal() as session:
        item = await session.scalar(
            select(UserNotification).where(
                UserNotification.id == notification_id,
                UserNotification.username == username,
                UserNotification.is_active.is_(True),
            )
        )
        if item is None:
            return False
        item.is_active = False
        item.is_read = True
        item.read_at = item.read_at or datetime.now()
        item.updated_at = datetime.now()
        await session.commit()
        return True


async def resolve_notifications(
    username: str,
    *,
    kind: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    idempotency_key: str | None = None,
) -> int:
    """解析通知。

    功能说明：解析通知。

    参数：
        username（str）：用户名。
        kind（str | None，strNone）：入参 kind。
        resource_type（str | None，strNone）：类型。
        resource_id（str | None，strNone）：记录 ID。
        idempotency_key（str | None，strNone）：idempotency键。

    返回：
        int：函数处理结果。
    """
    conditions = [UserNotification.username == username, UserNotification.is_active.is_(True)]
    if kind:
        conditions.append(UserNotification.kind == kind)
    if resource_type:
        conditions.append(UserNotification.resource_type == resource_type)
    if resource_id:
        conditions.append(UserNotification.resource_id == resource_id)
    if idempotency_key:
        conditions.append(UserNotification.idempotency_key == idempotency_key)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            update(UserNotification)
            .where(*conditions)
            .values(is_active=False, is_read=True, read_at=datetime.now(), updated_at=datetime.now())
        )
        await session.commit()
        return int(result.rowcount or 0)


async def _upsert_notification(session, event: dict) -> bool:
    """新增或更新通知。

    功能说明：新增或更新通知。

    参数：
        session：数据库会话对象。
        event（dict）：事件。

    返回：
        bool：函数处理结果。
    """
    item = await session.scalar(
        select(UserNotification).where(
            UserNotification.username == event["username"],
            UserNotification.idempotency_key == event["idempotency_key"],
        )
    )
    now = datetime.now()
    if item is None:
        session.add(
            UserNotification(
                **event,
                is_active=True,
                is_read=False,
                created_at=now,
                updated_at=now,
            )
        )
        return True
    if not item.is_active:
        item.is_active = True
        item.is_read = False
        item.read_at = None
        item.updated_at = now
        item.title = event["title"]
        item.body = event["body"]
        item.data_json = event.get("data_json") or {}
        return True
    return False


async def sync_notification_inbox(now: datetime | None = None) -> dict:
    """同步通知收件箱。

    功能说明：同步通知收件箱。

    参数：
        now（datetime | None，datetimeNone）：当前时间。

    返回：
        dict：函数处理结果。
    """
    now = now or datetime.now()
    events = []
    for reminder in await due_reminders(now):
        scheduled = reminder["scheduled_time"]
        plan_id = reminder["plan_id"]
        events.append(
            {
                "username": reminder["username"],
                "kind": "medication_due",
                "title": "用药时间提醒",
                "body": f"{reminder['medicine_name']}计划服用时间已到，请核对后记录。",
                "resource_type": "medicine_plan",
                "resource_id": str(plan_id),
                "idempotency_key": f"medication:{plan_id}:{scheduled.isoformat(timespec='minutes')}",
                "data_json": {
                    "plan_id": plan_id,
                    "scheduled_time": scheduled.isoformat(),
                    "dosage": reminder.get("dosage"),
                },
            }
        )

    async with AsyncSessionLocal() as session:
        due_appointments = (
            await session.execute(
                select(CareAppointment).where(
                    CareAppointment.status == "scheduled",
                    CareAppointment.reminder_at <= now,
                    CareAppointment.appointment_at > now,
                    CareAppointment.reminder_acknowledged_at.is_(None),
                )
            )
        ).scalars().all()
        low_stock_plans = (
            await session.execute(
                select(MedicinePlan).where(
                    MedicinePlan.is_active.is_(True),
                    MedicinePlan.stock_quantity.is_not(None),
                    MedicinePlan.low_stock_threshold.is_not(None),
                    MedicinePlan.stock_quantity <= MedicinePlan.low_stock_threshold,
                )
            )
        ).scalars().all()
        all_preferences = (
            await session.execute(select(UserNotificationPreference))
        ).scalars().all()
        preference_map = {item.username: item for item in all_preferences}
        disabled_users = [
            item.username for item in all_preferences if not item.in_app_enabled
        ]
        if disabled_users:
            await session.execute(
                update(UserNotification)
                .where(
                    UserNotification.username.in_(disabled_users),
                    UserNotification.is_active.is_(True),
                )
                .values(
                    is_active=False,
                    is_read=True,
                    read_at=now,
                    updated_at=now,
                )
            )

        for appointment in due_appointments:
            events.append(
                {
                    "username": appointment.username,
                    "kind": "appointment_due",
                    "title": "复诊提醒",
                    "body": f"{appointment.title}的预约时间为{appointment.appointment_at.strftime('%Y-%m-%d %H:%M')}。",
                    "resource_type": "appointment",
                    "resource_id": str(appointment.id),
                    "idempotency_key": f"appointment:{appointment.id}:{appointment.reminder_at.isoformat(timespec='minutes')}",
                    "data_json": {
                        "appointment_id": appointment.id,
                        "appointment_at": appointment.appointment_at.isoformat(),
                        "location": appointment.location,
                    },
                }
            )
        for plan in low_stock_plans:
            events.append(
                {
                    "username": plan.username,
                    "kind": "low_stock",
                    "title": "药品库存偏低",
                    "body": f"{plan.medicine_name}剩余约{plan.stock_quantity:g} {plan.stock_unit or '单位'}，请核对库存。",
                    "resource_type": "medicine_plan",
                    "resource_id": str(plan.id),
                    "idempotency_key": f"low_stock:{plan.id}",
                    "data_json": {
                        "plan_id": plan.id,
                        "stock_quantity": plan.stock_quantity,
                        "stock_unit": plan.stock_unit,
                        "low_stock_threshold": plan.low_stock_threshold,
                    },
                }
            )

        active_low_stock_ids = {
            (item.username, str(item.id)) for item in low_stock_plans
        }
        active_low_notifications = (
            await session.execute(
                select(UserNotification).where(
                    UserNotification.kind == "low_stock",
                    UserNotification.is_active.is_(True),
                )
            )
        ).scalars().all()
        for item in active_low_notifications:
            if (item.username, item.resource_id) not in active_low_stock_ids:
                item.is_active = False
                item.is_read = True
                item.read_at = item.read_at or now
                item.updated_at = now

        changed = 0
        for event in events:
            preference = preference_map.get(event["username"])
            if preference is not None and not preference.in_app_enabled:
                continue
            if await _upsert_notification(session, event):
                changed += 1
        try:
            await session.commit()
        except IntegrityError:
            # 多实例同时生成同一条通知时，由唯一键负责去重；下一轮会重试未写入事件。
            await session.rollback()
    return {"created_or_reactivated": changed, "due_events": len(events)}
