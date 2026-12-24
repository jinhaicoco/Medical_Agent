"""穿戴设备数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.db.models import AsyncSessionLocal, WearableDataPoint, WearableSyncState


PROVIDER = "health_connect"


def _point_payload(item: WearableDataPoint) -> dict:
    """积分数据。

    参数：
        item (WearableDataPoint)：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 id、provider、record_type、external_id、start_time、end_time、value、unit、timezone、metadata 字段的字典。
    """
    return {
        "id": item.id,
        "provider": item.provider,
        "record_type": item.record_type,
        "external_id": item.external_id,
        "start_time": item.start_time,
        "end_time": item.end_time,
        "value": item.value,
        "unit": item.unit,
        "timezone": item.timezone,
        "metadata": item.metadata_json or {},
    }


async def sync_health_connect(
    username: str,
    records: list,
    app_version: Optional[str] = None,
) -> dict:
    """同步健康连接。

    参数：
        username (str)：用户名。
        records (list)：记录。
        app_version (Optional[str])：应用版本。

    返回：
        dict：包含 provider、received、inserted、updated、unchanged、last_record_at、last_sync_at 字段的字典。

    异常：
        ValueError：同步数据与另一请求冲突，请安全重试（记录 ID 会自动去重）。
        ValueError：参数取值不合法时抛出。
    """
    values = [record.point_values() for record in records]
    ids = [item["external_id"] for item in values]
    now = datetime.now()
    latest = max((item["end_time"] for item in values), default=None)
    latest_value = max(values, key=lambda item: item["end_time"]) if values else None
    timezone_name = latest_value["timezone"] if latest_value else "Asia/Shanghai"

    async with AsyncSessionLocal() as session:
        existing_rows = (
            await session.execute(
                select(WearableDataPoint).where(
                    WearableDataPoint.username == username,
                    WearableDataPoint.provider == PROVIDER,
                    WearableDataPoint.external_id.in_(ids),
                )
            )
        ).scalars().all() if ids else []
        existing = {
            (item.record_type, item.external_id): item
            for item in existing_rows
        }
        inserted = updated = unchanged = 0
        for value in values:
            key = (value["record_type"], value["external_id"])
            item = existing.get(key)
            if item is None:
                session.add(WearableDataPoint(username=username, **value))
                inserted += 1
                continue
            changed = False
            for field, new_value in value.items():
                if getattr(item, field) != new_value:
                    setattr(item, field, new_value)
                    changed = True
            if changed:
                item.updated_at = now
                updated += 1
            else:
                unchanged += 1

        state = await session.scalar(
            select(WearableSyncState).where(
                WearableSyncState.username == username,
                WearableSyncState.provider == PROVIDER,
            )
        )
        if state is None:
            state = WearableSyncState(
                username=username,
                provider=PROVIDER,
                timezone=timezone_name,
            )
            session.add(state)
        state.timezone = timezone_name
        state.app_version = app_version
        state.last_sync_at = now
        state.last_record_at = latest
        state.last_batch_count = len(records)
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise ValueError("同步数据与另一请求冲突，请安全重试（记录 ID 会自动去重）") from exc

    return {
        "provider": PROVIDER,
        "received": len(records),
        "inserted": inserted,
        "updated": updated,
        "unchanged": unchanged,
        "last_record_at": latest,
        "last_sync_at": now,
    }


async def health_connect_status(username: str) -> dict:
    """健康连接状态。

    参数：
        username (str)：用户名。

    返回：
        dict：包含 provider、connected、timezone、app_version、last_sync_at、last_record_at、last_batch_count、record_count、note 字段的字典。
    """
    async with AsyncSessionLocal() as session:
        state = await session.scalar(
            select(WearableSyncState).where(
                WearableSyncState.username == username,
                WearableSyncState.provider == PROVIDER,
            )
        )
        count = await session.scalar(
            select(func.count()).select_from(WearableDataPoint).where(
                WearableDataPoint.username == username,
                WearableDataPoint.provider == PROVIDER,
            )
        )
    return {
        "provider": PROVIDER,
        "connected": state is not None,
        "timezone": state.timezone if state else None,
        "app_version": state.app_version if state else None,
        "last_sync_at": state.last_sync_at if state else None,
        "last_record_at": state.last_record_at if state else None,
        "last_batch_count": state.last_batch_count if state else 0,
        "record_count": int(count or 0),
        "note": "设备授权由 Android Health Connect 客户端管理；后端不保存设备访问令牌。",
    }


async def list_wearable_records(
    username: str,
    record_type: Optional[str] = None,
    start: Optional[date] = None,
    end: Optional[date] = None,
    page: int = 1,
    page_size: int = 50,
) -> dict:
    """列出穿戴设备记录。

    参数：
        username (str)：用户名。
        record_type (Optional[str])：类型。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：包含 items、total、page、page_size 字段的字典。
    """
    async with AsyncSessionLocal() as session:
        state = await session.scalar(
            select(WearableSyncState).where(
                WearableSyncState.username == username,
                WearableSyncState.provider == PROVIDER,
            )
        )
    zone = ZoneInfo(state.timezone if state else "Asia/Shanghai")
    conditions = [
        WearableDataPoint.username == username,
        WearableDataPoint.provider == PROVIDER,
    ]
    if record_type:
        conditions.append(WearableDataPoint.record_type == record_type)
    if start:
        start_utc = datetime.combine(start, time.min, tzinfo=zone).astimezone(timezone.utc).replace(tzinfo=None)
        conditions.append(WearableDataPoint.start_time >= start_utc)
    if end:
        end_utc = datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone).astimezone(timezone.utc).replace(tzinfo=None)
        conditions.append(WearableDataPoint.start_time < end_utc)
    page = max(1, page)
    page_size = min(max(page_size, 1), 100)
    async with AsyncSessionLocal() as session:
        total = await session.scalar(
            select(func.count()).select_from(WearableDataPoint).where(*conditions)
        )
        result = await session.execute(
            select(WearableDataPoint)
            .where(*conditions)
            .order_by(WearableDataPoint.start_time.desc(), WearableDataPoint.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [_point_payload(item) for item in result.scalars().all()]
    return {
        "items": items,
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
    }


async def wearable_daily_summary(username: str, days: int = 30) -> dict:
    """穿戴设备每日摘要。

    参数：
        username (str)：用户名。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        dict：包含 provider、timezone、start、end、items、disclaimer 字段的字典。
    """
    days = min(max(days, 1), 90)
    async with AsyncSessionLocal() as session:
        state = await session.scalar(
            select(WearableSyncState).where(
                WearableSyncState.username == username,
                WearableSyncState.provider == PROVIDER,
            )
        )
        timezone_name = state.timezone if state else "Asia/Shanghai"
        zone = ZoneInfo(timezone_name)
        local_now = datetime.now(timezone.utc).astimezone(zone)
        last_day = local_now.date()
        first_day = last_day - timedelta(days=days - 1)
        utc_start = datetime.combine(first_day, time.min, tzinfo=zone).astimezone(
            timezone.utc
        ).replace(tzinfo=None)
        utc_end = datetime.combine(last_day + timedelta(days=1), time.min, tzinfo=zone).astimezone(
            timezone.utc
        ).replace(tzinfo=None)
        result = await session.execute(
            select(WearableDataPoint)
            .where(
                WearableDataPoint.username == username,
                WearableDataPoint.provider == PROVIDER,
                WearableDataPoint.start_time >= utc_start,
                WearableDataPoint.start_time < utc_end,
            )
            .order_by(WearableDataPoint.start_time.desc())
            .limit(20000)
        )
        points = list(result.scalars().all())

    daily = {}
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        daily[day.isoformat()] = {
            "date": day.isoformat(),
            "steps": None,
            "heart_rate_avg_bpm": None,
            "heart_rate_min_bpm": None,
            "heart_rate_max_bpm": None,
            "heart_rate_samples": 0,
            "sleep_hours": None,
            "weight_kg": None,
            "active_calories_kcal": None,
        }
    heart_rates: dict[str, list[float]] = {}
    sleep_totals: dict[str, float] = {}
    for item in points:
        point_zone = ZoneInfo(item.timezone or timezone_name)
        instant = item.end_time if item.record_type == "sleep" else item.start_time
        local_day = instant.replace(tzinfo=timezone.utc).astimezone(point_zone).date().isoformat()
        if local_day not in daily:
            continue
        day = daily[local_day]
        if item.record_type == "steps_daily":
            # Health Connect 的步骤数据需由客户端先按自然日聚合；多来源重叠时取最大值避免重复相加。
            day["steps"] = max(day["steps"] or 0, int(item.value))
        elif item.record_type == "active_calories_daily":
            day["active_calories_kcal"] = max(
                day["active_calories_kcal"] or 0, int(item.value)
            )
        elif item.record_type == "heart_rate":
            heart_rates.setdefault(local_day, []).append(float(item.value))
        elif item.record_type == "sleep":
            sleep_totals[local_day] = sleep_totals.get(local_day, 0) + float(item.value)
        elif item.record_type == "weight":
            # 记录已按时间倒序读取，因此仅取当天最新一次体重。
            if day["weight_kg"] is None:
                day["weight_kg"] = round(float(item.value), 2)

    for day, values in heart_rates.items():
        daily[day]["heart_rate_avg_bpm"] = round(sum(values) / len(values), 1)
        daily[day]["heart_rate_min_bpm"] = round(min(values), 1)
        daily[day]["heart_rate_max_bpm"] = round(max(values), 1)
        daily[day]["heart_rate_samples"] = len(values)
    for day, hours in sleep_totals.items():
        daily[day]["sleep_hours"] = round(min(hours, 24), 2)
    return {
        "provider": PROVIDER,
        "timezone": timezone_name,
        "start": first_day.isoformat(),
        "end": last_day.isoformat(),
        "items": list(daily.values()),
        "disclaimer": "设备数据仅作健康管理参考；缺失数据表示未同步，不代表数值为零。",
    }


async def disconnect_health_connect(username: str) -> int:
    """断开健康连接。

    参数：
        username (str)：用户名。

    返回：
        返回 int() 转换后的值。
    """
    async with AsyncSessionLocal() as session:
        count = await session.scalar(
            select(func.count()).select_from(WearableDataPoint).where(
                WearableDataPoint.username == username,
                WearableDataPoint.provider == PROVIDER,
            )
        )
        await session.execute(
            delete(WearableDataPoint).where(
                WearableDataPoint.username == username,
                WearableDataPoint.provider == PROVIDER,
            )
        )
        await session.execute(
            delete(WearableSyncState).where(
                WearableSyncState.username == username,
                WearableSyncState.provider == PROVIDER,
            )
        )
        await session.commit()
    return int(count or 0)
