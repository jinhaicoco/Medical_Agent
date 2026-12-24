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

    参数：
        item (UserNotificationPreference)：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 in_app_enabled、wechat_enabled、quiet_start、quiet_end、timezone、updated_at 字段的字典。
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

    参数：
        username (str)：用户名。

    返回：
        dict：包含 in_app_enabled、wechat_enabled、quiet_start、quiet_end、timezone、updated_at 字段的字典。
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

    参数：
        username (str)：用户名。
        values (dict)：待写入字段字典。

    返回：
        dict：`_preference_payload` 的处理结果。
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

    参数：
        now (datetime)：当前时间。
        start：开始日期（含）。
        end：结束日期（含）。

    返回：
        bool：条件成立返回 True，否则返回 False。
    """
    current_time = now.time().replace(tzinfo=None)
    if start < end:
        return start <= current_time < end
    # 跨午夜的免打扰窗口，例如 22:00-07:00。
    return current_time >= start or current_time < end


async def can_send_wechat(username: str, now: datetime | None = None) -> bool:
    """判断能否发送微信。

    参数：
        username (str)：用户名。
        now (datetime | None)：当前时间。

    返回：
        bool：固定返回的布尔结果。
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

    参数：
        item (UserNotification)：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 id、kind、title、body、resource_type、resource_id、data、is_read、created_at、updated_at 字段的字典。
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

    参数：
        username (str)：用户名。
        page (int)：页码。
        page_size (int)：每页数量。
        unread_only (bool)：未读仅。

    返回：
        dict：包含 items、total、page、page_size、unread_count 字段的字典。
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

    参数：
        username (str)：用户名。
        notification_id (int)：记录 ID。

    返回：
        bool：固定返回的布尔结果。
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

    参数：
        username (str)：用户名。

    返回：
        返回 int() 转换后的值。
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

    参数：
        username (str)：用户名。
        notification_id (int)：记录 ID。

    返回：
        bool：固定返回的布尔结果。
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

    参数：
        username (str)：用户名。
        kind (str | None)：参数 kind。
        resource_type (str | None)：类型。
        resource_id (str | None)：记录 ID。
        idempotency_key (str | None)：idempotency键。

    返回：
        返回 int() 转换后的值。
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

    参数：
        session：数据库会话对象。
        event (dict)：事件。

    返回：
        bool：固定返回的布尔结果。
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


def _medication_event(reminder: dict) -> dict:
    """把到期用药提醒转换为通知事件（幂等键精确到分钟，避免同轮重复插入）。"""
    scheduled = reminder["scheduled_time"]
    plan_id = reminder["plan_id"]
    return {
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


def _appointment_event(appointment: CareAppointment) -> dict:
    """把到达提醒时间的复诊预约转换为通知事件。"""
    return {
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


def _low_stock_event(plan: MedicinePlan) -> dict:
    """把库存低于阈值的启用计划转换为通知事件（每个计划只保留一条）。"""
    return {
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


async def _disable_in_app_notifications(session, disabled_users: list[str], now: datetime) -> None:
    """关闭已禁用站内通知的用户的所有活跃通知。"""
    if not disabled_users:
        return
    await session.execute(
        update(UserNotification)
        .where(
            UserNotification.username.in_(disabled_users),
            UserNotification.is_active.is_(True),
        )
        .values(is_active=False, is_read=True, read_at=now, updated_at=now)
    )


async def _deactivate_stale_low_stock(session, low_stock_plans: list[MedicinePlan], now: datetime) -> None:
    """补货后库存已恢复正常的计划，关闭其仍活跃的低库存通知。"""
    active_low_stock_ids = {(item.username, str(item.id)) for item in low_stock_plans}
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


async def _upsert_events(session, events: list[dict], preference_map: dict) -> int:
    """按用户偏好过滤后写入通知事件，返回新增或重新激活的条数。"""
    changed = 0
    for event in events:
        preference = preference_map.get(event["username"])
        if preference is not None and not preference.in_app_enabled:
            continue
        if await _upsert_notification(session, event):
            changed += 1
    return changed


async def sync_notification_inbox(now: datetime | None = None) -> dict:
    """同步站内通知收件箱：把到期用药、复诊与低库存事件写入通知表。

    处理步骤：
    1. 收集三类事件（到期用药提醒、到达提醒时间的预约、低库存计划）；
    2. 对关闭站内通知的用户，停用其既有活跃通知；
    3. 库存恢复正常的计划，关闭对应低库存通知；
    4. 按偏好过滤后幂等 upsert 事件；并发唯一键冲突时回滚，下一轮重试。

    返回：
        dict：``created_or_reactivated`` 为本次新增/激活条数，
        ``due_events`` 为收集到的事件总数。
    """
    now = now or datetime.now()
    events = [_medication_event(reminder) for reminder in await due_reminders(now)]

    async with AsyncSessionLocal() as session:
        # 仅提醒尚未确认且预约时间未到的记录，避免提醒已结束的预约。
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
        await _disable_in_app_notifications(session, disabled_users, now)

        events.extend(_appointment_event(item) for item in due_appointments)
        events.extend(_low_stock_event(plan) for plan in low_stock_plans)
        await _deactivate_stale_low_stock(session, low_stock_plans, now)

        changed = await _upsert_events(session, events, preference_map)
        try:
            await session.commit()
        except IntegrityError:
            # 多实例同时生成同一条通知时，由唯一键负责去重；下一轮会重试未写入事件。
            await session.rollback()
    return {"created_or_reactivated": changed, "due_events": len(events)}
