"""用药计划数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
from datetime import date, datetime, time, timedelta
from typing import Optional

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app.db.models import (
    AsyncSessionLocal,
    MedicineIntakeLog,
    MedicinePlan,
    MedicineStockLog,
    ReminderSubscription,
    UserNotification,
)


REMINDER_GRACE = timedelta(minutes=30)


def plan_payload(plan: MedicinePlan) -> dict:
    """计划数据。

    参数：
        plan (MedicinePlan)：计划。

    返回：
        dict：包含 id、medicine_name、dosage、frequency、times、weekdays、start_date、end_date、is_active、stock_quantity 等 字段的字典。
    """
    return {
        "id": plan.id,
        "medicine_name": plan.medicine_name,
        "dosage": plan.dosage,
        "frequency": plan.frequency,
        "times": list(plan.times_json or []),
        "weekdays": list(plan.weekdays_json or []),
        "start_date": plan.start_date,
        "end_date": plan.end_date,
        "is_active": plan.is_active,
        "stock_quantity": plan.stock_quantity,
        "stock_unit": plan.stock_unit,
        "low_stock_threshold": plan.low_stock_threshold,
        "created_at": plan.created_at,
        "updated_at": plan.updated_at,
    }


def _plan_applies(plan: MedicinePlan, day: date) -> bool:
    """计划应用。

    参数：
        plan (MedicinePlan)：计划。
        day (date)：天数。

    返回：
        bool：固定返回的布尔结果。
    """
    if not plan.is_active or day < plan.start_date:
        return False
    if plan.end_date and day > plan.end_date:
        return False
    if plan.frequency == "daily":
        return True
    if plan.frequency == "every_other_day":
        return (day - plan.start_date).days % 2 == 0
    return day.isoweekday() in set(plan.weekdays_json or [])


def _plan_schedules(plan: MedicinePlan, day: date) -> list[datetime]:
    """计划。

    参数：
        plan (MedicinePlan)：计划。
        day (date)：天数。

    返回：
        list[datetime]：变量 schedules 的值。
    """
    if not _plan_applies(plan, day):
        return []
    schedules = []
    for value in sorted(set(plan.times_json or [])):
        try:
            parsed = time.fromisoformat(value)
        except (TypeError, ValueError):
            continue
        schedules.append(datetime.combine(day, parsed))
    return schedules


def _iter_schedules(plan: MedicinePlan, start: datetime, end: datetime):
    """遍历 ``[start, end)`` 内计划应服药的全部时间点（按日期递增）。

    结束时间按左闭右开处理：``last_day`` 取 ``end - 1 微秒`` 的日期，
    确保 ``end`` 恰好是次日 00:00 时不会多算一天。
    """
    day = start.date()
    last_day = (end - timedelta(microseconds=1)).date()
    while day <= last_day:
        for scheduled in _plan_schedules(plan, day):
            if start <= scheduled < end:
                yield scheduled
        day += timedelta(days=1)


async def _ensure_schedule_logs(session, plan: MedicinePlan, start: datetime, end: datetime) -> None:
    """为计划生效后的历史/近期时段建立流水，之后的修改不追溯改写这些流水。"""
    existing = set(
        (
            await session.execute(
                select(MedicineIntakeLog.scheduled_time).where(
                    MedicineIntakeLog.plan_id == plan.id,
                    MedicineIntakeLog.scheduled_time >= start,
                    MedicineIntakeLog.scheduled_time < end,
                )
            )
        ).scalars().all()
    )
    now = datetime.now()
    for scheduled in _iter_schedules(plan, start, end):
        if scheduled in existing:
            continue
        session.add(
            MedicineIntakeLog(
                plan_id=plan.id,
                username=plan.username,
                scheduled_time=scheduled,
                status="missed" if scheduled + REMINDER_GRACE < now else "pending",
            )
        )


async def create_plan(username: str, values: dict) -> dict:
    """创建计划。

    参数：
        username (str)：用户名。
        values (dict)：待写入字段字典。

    返回：
        dict：`plan_payload` 的返回结果。
    """
    async with AsyncSessionLocal() as session:
        plan = MedicinePlan(username=username, **values)
        session.add(plan)
        await session.flush()
        if plan.stock_quantity is not None and plan.stock_unit:
            session.add(
                MedicineStockLog(
                    plan_id=plan.id,
                    username=username,
                    change_quantity=plan.stock_quantity,
                    balance_after=plan.stock_quantity,
                    unit=plan.stock_unit,
                    reason="initial",
                    note="创建计划时设置初始库存",
                )
            )
        start = datetime.combine(plan.start_date, time.min)
        end = datetime.combine(date.today() + timedelta(days=1), time.min)
        if start < end:
            await _ensure_schedule_logs(session, plan, start, end)
        await session.commit()
        await session.refresh(plan)
        return plan_payload(plan)


async def list_plans(username: str, include_inactive: bool = True) -> list[dict]:
    """列出计划。

    参数：
        username (str)：用户名。
        include_inactive (bool)：include未激活。

    返回：
        list[dict]：由推导式构造的列表。
    """
    async with AsyncSessionLocal() as session:
        stmt = select(MedicinePlan).where(MedicinePlan.username == username)
        if not include_inactive:
            stmt = stmt.where(MedicinePlan.is_active.is_(True))
        result = await session.execute(stmt.order_by(MedicinePlan.id.desc()))
        return [plan_payload(plan) for plan in result.scalars().all()]


async def get_owned_plan(session, username: str, plan_id: int) -> Optional[MedicinePlan]:
    """获取已拥有计划。

    参数：
        session：数据库会话对象。
        username (str)：用户名。
        plan_id (int)：记录 ID。

    返回：
        Optional[MedicinePlan]：获取已拥有计划的结果。
    """
    return await session.scalar(
        select(MedicinePlan).where(MedicinePlan.id == plan_id, MedicinePlan.username == username)
    )


async def update_plan(username: str, plan_id: int, values: dict) -> Optional[dict]:
    """更新计划。

    参数：
        username (str)：用户名。
        plan_id (int)：记录 ID。
        values (dict)：待写入字段字典。

    返回：
        Optional[dict]：`plan_payload` 的返回结果。

    异常：
        ValueError：库存单位变更前请先将库存清零。
    """
    async with AsyncSessionLocal() as session:
        plan = await get_owned_plan(session, username, plan_id)
        if plan is None:
            return None
        old_stock = plan.stock_quantity
        old_unit = plan.stock_unit
        for key, value in values.items():
            setattr(plan, key, value)
        now = datetime.now()
        if old_stock is not None and plan.stock_unit != old_unit and plan.stock_quantity is not None:
            raise ValueError("库存单位变更前请先将库存清零")
        if old_stock != plan.stock_quantity or old_unit != plan.stock_unit:
            if old_stock is None and plan.stock_quantity is not None:
                delta = float(plan.stock_quantity)
                stock_unit = plan.stock_unit
                reason = "initial"
                note = "启用库存跟踪"
            elif plan.stock_quantity is None:
                delta = -float(old_stock or 0)
                stock_unit = old_unit or "单位"
                reason = "adjustment"
                note = "关闭库存跟踪"
            else:
                delta = float(plan.stock_quantity) - float(old_stock or 0)
                stock_unit = plan.stock_unit or old_unit or "单位"
                reason = "adjustment"
                note = "手动调整库存"
            if delta:
                session.add(
                    MedicineStockLog(
                        plan_id=plan.id,
                        username=username,
                        change_quantity=delta,
                        balance_after=float(plan.stock_quantity or 0),
                        unit=stock_unit,
                        reason=reason,
                        note=note,
                    )
                )
        # 已发生的流水保持不变；仅重算未来30天尚未确认的 pending 流水。
        await session.execute(
            delete(MedicineIntakeLog).where(
                MedicineIntakeLog.plan_id == plan.id,
                MedicineIntakeLog.scheduled_time >= now,
                MedicineIntakeLog.status == "pending",
            )
        )
        if plan.is_active:
            future_end = datetime.combine(now.date() + timedelta(days=30), time.min)
            if plan.end_date:
                future_end = min(future_end, datetime.combine(plan.end_date + timedelta(days=1), time.min))
            await _ensure_schedule_logs(session, plan, now, future_end)
        if (
            plan.stock_quantity is None
            or plan.low_stock_threshold is None
            or plan.stock_quantity > plan.low_stock_threshold
            or not plan.is_active
        ):
            await session.execute(
                update(UserNotification)
                .where(
                    UserNotification.username == username,
                    UserNotification.kind == "low_stock",
                    UserNotification.resource_type == "medicine_plan",
                    UserNotification.resource_id == str(plan.id),
                    UserNotification.is_active.is_(True),
                )
                .values(is_active=False, is_read=True, read_at=now, updated_at=now)
            )
        plan.updated_at = now
        await session.commit()
        await session.refresh(plan)
        return plan_payload(plan)


async def disable_plan(username: str, plan_id: int) -> bool:
    """禁用计划。

    参数：
        username (str)：用户名。
        plan_id (int)：记录 ID。

    返回：
        bool：固定返回的布尔结果。
    """
    async with AsyncSessionLocal() as session:
        plan = await get_owned_plan(session, username, plan_id)
        if plan is None:
            return False
        now = datetime.now()
        plan.is_active = False
        plan.updated_at = now
        await session.execute(
            delete(MedicineIntakeLog).where(
                MedicineIntakeLog.plan_id == plan.id,
                MedicineIntakeLog.scheduled_time >= now,
                MedicineIntakeLog.status == "pending",
            )
        )
        await session.execute(
            update(UserNotification)
            .where(
                UserNotification.username == username,
                UserNotification.kind == "low_stock",
                UserNotification.resource_type == "medicine_plan",
                UserNotification.resource_id == str(plan.id),
                UserNotification.is_active.is_(True),
            )
            .values(is_active=False, is_read=True, read_at=now, updated_at=now)
        )
        await session.commit()
        return True


async def _intake_rows(
    session,
    username: str,
    start: datetime,
    end: datetime,
    include_pending: bool = True,
) -> list[dict]:
    """摄入行。

    参数：
        session：数据库会话对象。
        username (str)：用户名。
        start (datetime)：开始日期（含）。
        end (datetime)：结束日期（含）。
        include_pending (bool)：参数 include_pending。

    返回：
        list[dict]：处理后的 rows（摄入行 的结果）。
    """
    log_rows = (
        await session.execute(
            select(MedicineIntakeLog, MedicinePlan)
            .join(MedicinePlan, MedicinePlan.id == MedicineIntakeLog.plan_id)
            .where(
                MedicineIntakeLog.username == username,
                MedicineIntakeLog.scheduled_time >= start,
                MedicineIntakeLog.scheduled_time < end,
            )
        )
    ).all()
    rows_by_key = {}
    for log, plan in log_rows:
        rows_by_key[(log.plan_id, log.scheduled_time)] = {
            "id": log.id,
            "plan_id": log.plan_id,
            "medicine_name": plan.medicine_name,
            "dosage": plan.dosage,
            "scheduled_time": log.scheduled_time,
            "taken_time": log.taken_time,
            "status": log.status,
            "quantity_used": log.quantity_used,
        }

    plans = (
        await session.execute(
            select(MedicinePlan).where(
                MedicinePlan.username == username,
                MedicinePlan.is_active.is_(True),
                MedicinePlan.start_date <= end.date(),
            )
        )
    ).scalars().all()
    now = datetime.now()
    for plan in plans:
        if plan.end_date and plan.end_date < start.date():
            continue
        for scheduled in _iter_schedules(plan, start, end):
            key = (plan.id, scheduled)
            if key in rows_by_key:
                continue
            rows_by_key[key] = {
                "id": None,
                "plan_id": plan.id,
                "medicine_name": plan.medicine_name,
                "dosage": plan.dosage,
                "scheduled_time": scheduled,
                "taken_time": None,
                "status": "missed" if scheduled + REMINDER_GRACE < now else "pending",
                "quantity_used": None,
            }

    rows = []
    for row in sorted(rows_by_key.values(), key=lambda item: (item["scheduled_time"], item["plan_id"])):
        if row["status"] == "pending" and row["scheduled_time"] + REMINDER_GRACE < now:
            row["status"] = "missed"
        if include_pending or row["status"] != "pending":
            rows.append(row)
    return rows


async def today_schedule(username: str) -> dict:
    """今日计划。

    参数：
        username (str)：用户名。

    返回：
        dict：包含 date、pending、taken、missed、skipped 字段的字典。
    """
    now = datetime.now()
    start = datetime.combine(now.date(), time.min)
    end = start + timedelta(days=1)
    async with AsyncSessionLocal() as session:
        rows = await _intake_rows(session, username, start, end)
    return {
        "date": now.date(),
        "pending": [row for row in rows if row["status"] == "pending"],
        "taken": [row for row in rows if row["status"] == "taken"],
        "missed": [row for row in rows if row["status"] == "missed"],
        "skipped": [row for row in rows if row["status"] == "skipped"],
    }


def _apply_intake_stock_change(
    session, plan: MedicinePlan, username: str, previous_quantity: float, current_quantity: float
) -> tuple[float, bool]:
    """按本次服药量增减库存并写库存流水，返回（库存变动量, 是否库存不足告警）。

    仅对启用库存跟踪（``stock_quantity is not None``）的计划生效：
    - 本次量 - 已记录量 = 库存增量，正数扣减库存、负数回补；
    - 扣减超过现有库存时库存归零并标记 ``stock_warning``，不拒绝本次服药记录。
    """
    if plan.stock_quantity is None:
        return 0.0, False
    old_balance = float(plan.stock_quantity)
    delta = current_quantity - previous_quantity
    stock_warning = False
    if delta > old_balance:
        # 不丢弃用户实际服药记录；库存归零，并提醒用户核对库存。
        plan.stock_quantity = 0.0
        stock_warning = True
    else:
        plan.stock_quantity = round(old_balance - delta, 2)
    stock_change = round(float(plan.stock_quantity) - old_balance, 2)
    if stock_change:
        session.add(
            MedicineStockLog(
                plan_id=plan.id,
                username=username,
                change_quantity=stock_change,
                balance_after=plan.stock_quantity,
                unit=plan.stock_unit or "单位",
                reason="intake",
                note="服药记录库存扣减/回补" + ("；库存不足，请核对" if stock_warning else ""),
            )
        )
    return stock_change, stock_warning


async def _dismiss_intake_notifications(
    session, username: str, plan: MedicinePlan, scheduled_time: datetime
) -> None:
    """服药记录落库后关闭相关站内通知，避免继续提醒。

    - 关闭该时段「待服药」通知（按幂等键定位）；
    - 若库存已不再低于阈值，同时关闭该计划的「库存不足」通知。
    """
    now = datetime.now()
    await session.execute(
        update(UserNotification)
        .where(
            UserNotification.username == username,
            UserNotification.kind == "medication_due",
            UserNotification.idempotency_key
            == f"medication:{plan.id}:{scheduled_time.isoformat(timespec='minutes')}",
            UserNotification.is_active.is_(True),
        )
        .values(is_active=False, is_read=True, read_at=now, updated_at=now)
    )
    if (
        plan.stock_quantity is None
        or plan.low_stock_threshold is None
        or plan.stock_quantity > plan.low_stock_threshold
    ):
        await session.execute(
            update(UserNotification)
            .where(
                UserNotification.username == username,
                UserNotification.kind == "low_stock",
                UserNotification.resource_type == "medicine_plan",
                UserNotification.resource_id == str(plan.id),
                UserNotification.is_active.is_(True),
            )
            .values(is_active=False, is_read=True, read_at=now, updated_at=now)
        )


async def record_intake(
    username: str,
    plan_id: int,
    scheduled_time: datetime,
    taken_time: Optional[datetime],
    status: str,
    quantity_used: Optional[float] = None,
) -> Optional[dict]:
    """记录（或修改）某个计划在指定时段的服药结果，并联动库存与通知。

    规则：
    - 计划必须属于当前用户，且时段必须是计划的有效服药时间（历史补记也允许）；
    - 状态为 ``taken`` 时按「本次 quantity_used - 之前已扣 quantity_used」调整库存，
      启用库存跟踪却未提供数量时抛 ValueError；重复标记已服用则沿用原数量；
    - 成功后关闭对应待服药通知，并在库存回升时关闭低库存通知。

    返回：
        记录字典（id、plan_id、scheduled_time、taken_time、status、quantity_used、
        stock_quantity、stock_warning、is_low_stock）；计划不存在/时段无效/并发冲突返回 None。

    异常：
        ValueError：已启用库存跟踪且首次标记为已服用，但未提供本次消耗数量。
    """
    async with AsyncSessionLocal() as session:
        plan = await session.scalar(
            select(MedicinePlan)
            .where(MedicinePlan.id == plan_id, MedicinePlan.username == username)
            .with_for_update()
        )
        if plan is None:
            return None
        record = await session.scalar(
            select(MedicineIntakeLog)
            .where(
                MedicineIntakeLog.plan_id == plan_id,
                MedicineIntakeLog.scheduled_time == scheduled_time,
            )
            .with_for_update()
        )
        # 已停用计划的历史流水仍允许补记；新流水必须属于当前启用计划。
        if record is None and scheduled_time not in _plan_schedules(plan, scheduled_time.date()):
            return None

        already_taken = record is not None and record.status == "taken"
        if plan.stock_quantity is not None and status == "taken" and quantity_used is None:
            if already_taken:
                quantity_used = record.quantity_used
            else:
                raise ValueError("该计划已启用库存跟踪，请提供本次消耗数量 quantity_used")

        # 之前已扣减的量（回补/重复点击时作为抵扣基准）
        previous_quantity = float(record.quantity_used or 0) if already_taken else 0.0
        current_quantity = float(quantity_used or 0) if status == "taken" else 0.0
        _, stock_warning = _apply_intake_stock_change(
            session, plan, username, previous_quantity, current_quantity
        )

        if record is None:
            record = MedicineIntakeLog(
                plan_id=plan_id,
                username=username,
                scheduled_time=scheduled_time,
            )
            session.add(record)
        record.username = username
        record.status = status
        record.taken_time = (taken_time or datetime.now()) if status == "taken" else None
        record.quantity_used = current_quantity if status == "taken" and quantity_used is not None else None
        record.updated_at = datetime.now()
        await _dismiss_intake_notifications(session, username, plan, scheduled_time)

        try:
            await session.commit()
        except IntegrityError:
            # 并发请求同时插入同一时段流水时由唯一约束兜底，失败方视为无记录。
            await session.rollback()
            return None
        await session.refresh(record)
        return {
            "id": record.id,
            "plan_id": record.plan_id,
            "scheduled_time": record.scheduled_time,
            "taken_time": record.taken_time,
            "status": record.status,
            "quantity_used": record.quantity_used,
            "stock_quantity": plan.stock_quantity,
            "stock_warning": stock_warning,
            "is_low_stock": (
                plan.stock_quantity is not None
                and plan.low_stock_threshold is not None
                and plan.stock_quantity <= plan.low_stock_threshold
            ),
        }


async def restock_plan(
    username: str,
    plan_id: int,
    quantity: float,
    unit: Optional[str],
    note: Optional[str],
) -> Optional[dict]:
    """补货计划。

    参数：
        username (str)：用户名。
        plan_id (int)：记录 ID。
        quantity (float)：参数 quantity。
        unit (Optional[str])：单元。
        note (Optional[str])：备注。

    返回：
        dict：包含 plan_id、medicine_name、stock_quantity、stock_unit、low_stock_threshold、is_low_stock 字段的字典。

    异常：
        ValueError：首次设置库存时必须指定 unit。
        ValueError：补货单位必须与当前库存单位一致。
        ValueError：参数取值不合法时抛出。
    """
    async with AsyncSessionLocal() as session:
        plan = await session.scalar(
            select(MedicinePlan)
            .where(MedicinePlan.id == plan_id, MedicinePlan.username == username)
            .with_for_update()
        )
        if plan is None:
            return None
        if plan.stock_quantity is None:
            if unit is None:
                raise ValueError("首次设置库存时必须指定 unit")
            plan.stock_unit = unit
            plan.stock_quantity = 0.0
        elif unit is not None and unit != plan.stock_unit:
            raise ValueError("补货单位必须与当前库存单位一致")
        old_balance = float(plan.stock_quantity or 0)
        plan.stock_quantity = round(old_balance + quantity, 2)
        plan.updated_at = datetime.now()
        session.add(
            MedicineStockLog(
                plan_id=plan.id,
                username=username,
                change_quantity=quantity,
                balance_after=plan.stock_quantity,
                unit=plan.stock_unit or unit or "单位",
                reason="restock",
                note=note,
            )
        )
        if (
            plan.low_stock_threshold is None
            or plan.stock_quantity > plan.low_stock_threshold
        ):
            await session.execute(
                update(UserNotification)
                .where(
                    UserNotification.username == username,
                    UserNotification.kind == "low_stock",
                    UserNotification.resource_type == "medicine_plan",
                    UserNotification.resource_id == str(plan.id),
                    UserNotification.is_active.is_(True),
                )
                .values(is_active=False, is_read=True, read_at=datetime.now(), updated_at=datetime.now())
            )
        await session.commit()
        await session.refresh(plan)
        return {
            "plan_id": plan.id,
            "medicine_name": plan.medicine_name,
            "stock_quantity": plan.stock_quantity,
            "stock_unit": plan.stock_unit,
            "low_stock_threshold": plan.low_stock_threshold,
            "is_low_stock": (
                plan.low_stock_threshold is not None
                and plan.stock_quantity <= plan.low_stock_threshold
            ),
        }


async def list_stock(username: str) -> list[dict]:
    """列出库存。

    参数：
        username (str)：用户名。

    返回：
        list[dict]：由推导式构造的列表。
    """
    async with AsyncSessionLocal() as session:
        plans = (
            await session.execute(
                select(MedicinePlan)
                .where(
                    MedicinePlan.username == username,
                    MedicinePlan.stock_quantity.is_not(None),
                )
                .order_by(MedicinePlan.is_active.desc(), MedicinePlan.stock_quantity.asc())
            )
        ).scalars().all()
    return [
        {
            "plan_id": plan.id,
            "medicine_name": plan.medicine_name,
            "dosage": plan.dosage,
            "is_active": plan.is_active,
            "stock_quantity": plan.stock_quantity,
            "stock_unit": plan.stock_unit,
            "low_stock_threshold": plan.low_stock_threshold,
            "is_low_stock": (
                plan.low_stock_threshold is not None
                and plan.stock_quantity <= plan.low_stock_threshold
            ),
        }
        for plan in plans
    ]


async def stock_history(username: str, plan_id: int, limit: int = 50) -> Optional[list[dict]]:
    """库存历史。

    参数：
        username (str)：用户名。
        plan_id (int)：记录 ID。
        limit (int)：数量上限。

    返回：
        Optional[list[dict]]：由推导式构造的列表。
    """
    async with AsyncSessionLocal() as session:
        plan = await get_owned_plan(session, username, plan_id)
        if plan is None:
            return None
        logs = (
            await session.execute(
                select(MedicineStockLog)
                .where(
                    MedicineStockLog.username == username,
                    MedicineStockLog.plan_id == plan_id,
                )
                .order_by(MedicineStockLog.created_at.desc(), MedicineStockLog.id.desc())
                .limit(min(max(limit, 1), 100))
            )
        ).scalars().all()
        return [
            {
                "id": item.id,
                "change_quantity": item.change_quantity,
                "balance_after": item.balance_after,
                "unit": item.unit,
                "reason": item.reason,
                "note": item.note,
                "created_at": item.created_at,
            }
            for item in logs
        ]


async def adherence_stats(username: str, start: datetime, end: datetime) -> dict:
    """依从性统计。

    参数：
        username (str)：用户名。
        start (datetime)：开始日期（含）。
        end (datetime)：结束日期（含）。

    返回：
        dict：包含 scheduled_count、taken_count、missed_count、skipped_count、pending_count、adherence_rate、source 字段的字典。
    """
    async with AsyncSessionLocal() as session:
        rows = await _intake_rows(session, username, start, end)
    counts = {
        status: sum(1 for row in rows if row["status"] == status)
        for status in ("taken", "missed", "skipped", "pending")
    }
    total = len(rows)
    return {
        "scheduled_count": total,
        "taken_count": counts["taken"],
        "missed_count": counts["missed"],
        "skipped_count": counts["skipped"],
        "pending_count": counts["pending"],
        "adherence_rate": round(100 * counts["taken"] / total, 1) if total else None,
        "source": "medicine_plan",
    }


async def save_subscription(username: str, template_id: str, status: str, remaining_count: int) -> dict:
    """保存订阅。

    参数：
        username (str)：用户名。
        template_id (str)：记录 ID。
        status (str)：状态值。
        remaining_count (int)：remaining统计。

    返回：
        dict：包含 template_id、status、remaining_count、updated_at 字段的字典。
    """
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(ReminderSubscription).where(
                ReminderSubscription.username == username,
                ReminderSubscription.template_id == template_id,
            )
        )
        if record is None:
            record = ReminderSubscription(username=username, template_id=template_id)
            session.add(record)
        record.status = status
        record.remaining_count = remaining_count if status == "active" else 0
        record.updated_at = datetime.now()
        await session.commit()
        await session.refresh(record)
        return {
            "template_id": record.template_id,
            "status": record.status,
            "remaining_count": record.remaining_count,
            "updated_at": record.updated_at,
        }


async def get_reminder_state(username: str, limit: int = 50) -> dict:
    """获取提醒状态。

    参数：
        username (str)：用户名。
        limit (int)：数量上限。

    返回：
        dict：包含 subscriptions、logs 字段的字典。
    """
    from app.db.models import ReminderLog

    async with AsyncSessionLocal() as session:
        subscription_result = await session.execute(
            select(ReminderSubscription)
            .where(ReminderSubscription.username == username)
            .order_by(ReminderSubscription.updated_at.desc())
        )
        subscriptions = [
            {
                "template_id": item.template_id,
                "status": item.status,
                "remaining_count": item.remaining_count,
                "updated_at": item.updated_at,
            }
            for item in subscription_result.scalars().all()
        ]
        log_result = await session.execute(
            select(ReminderLog)
            .where(ReminderLog.username == username)
            .order_by(ReminderLog.send_time.desc(), ReminderLog.id.desc())
            .limit(min(max(limit, 1), 100))
        )
        logs = [
            {
                "id": item.id,
                "plan_id": item.plan_id,
                "template_id": item.template_id,
                "scheduled_time": item.scheduled_time,
                "send_time": item.send_time,
                "status": item.status,
                "error": item.error,
                "attempts": item.attempts,
            }
            for item in log_result.scalars().all()
        ]
    return {"subscriptions": subscriptions, "logs": logs}


async def due_reminders(now: Optional[datetime] = None) -> list[dict]:
    """返回最近两小时内到期待提醒的计划，供定时任务调用。"""
    now = now or datetime.now()
    start = now - timedelta(hours=2)
    end = now + timedelta(minutes=1)
    due = []
    async with AsyncSessionLocal() as session:
        plans = (
            await session.execute(
                select(MedicinePlan).where(
                    MedicinePlan.is_active.is_(True),
                    MedicinePlan.start_date <= now.date(),
                )
            )
        ).scalars().all()
        for plan in plans:
            if plan.end_date and plan.end_date < now.date():
                continue
            for scheduled in _plan_schedules(plan, now.date()):
                if not start <= scheduled <= end or scheduled + REMINDER_GRACE < now:
                    continue
                intake = await session.scalar(
                    select(MedicineIntakeLog).where(
                        MedicineIntakeLog.plan_id == plan.id,
                        MedicineIntakeLog.scheduled_time == scheduled,
                        MedicineIntakeLog.status.in_(["taken", "missed", "skipped"]),
                    )
                )
                if intake is not None:
                    continue
                due.append(
                    {
                        "username": plan.username,
                        "plan_id": plan.id,
                        "medicine_name": plan.medicine_name,
                        "dosage": plan.dosage,
                        "scheduled_time": scheduled,
                    }
                )
    return due
