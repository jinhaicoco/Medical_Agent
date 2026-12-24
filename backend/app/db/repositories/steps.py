"""步数数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import AsyncSessionLocal, DailySteps


async def upsert_daily_steps(username: str, step_date: date, steps: int, source: str = "wechat") -> None:
    """新增或更新每日步数。

    参数：
        username (str)：用户名。
        step_date (date)：日期。
        steps (int)：步数。
        source (str)：来源。

    返回：
        无返回值。
    """
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(DailySteps).where(DailySteps.username == username, DailySteps.date == step_date)
        )
        if record is None:
            session.add(DailySteps(username=username, date=step_date, steps=steps, source=source))
        else:
            record.steps = steps
            record.source = source
            record.updated_at = datetime.now()
        try:
            await session.commit()
        except IntegrityError:
            # 多请求同时首次同步同一天时，重试为更新。
            await session.rollback()
            record = await session.scalar(
                select(DailySteps).where(DailySteps.username == username, DailySteps.date == step_date)
            )
            if record is None:
                raise
            record.steps = steps
            record.source = source
            record.updated_at = datetime.now()
            await session.commit()


async def sync_wechat_steps(username: str, step_list: list[dict]) -> list[dict]:
    """同步微信步数。

    参数：
        username (str)：用户名。
        step_list (list[dict])：步数列表。

    返回：
        list[dict]：由推导式构造的列表。
    """
    synced: dict[date, int] = {}
    today = datetime.now().astimezone().date()
    for item in step_list:
        try:
            timestamp = int(item.get("timestamp", 0))
            steps = max(0, int(item.get("step", 0)))
        except (TypeError, ValueError):
            continue
        if timestamp <= 0:
            continue
        step_date = datetime.fromtimestamp(timestamp, tz=timezone.utc).astimezone().date()
        if step_date > today:
            continue
        synced[step_date] = max(synced.get(step_date, 0), steps)
    for step_date, steps in sorted(synced.items()):
        await upsert_daily_steps(username, step_date, steps)
    return [
        {"date": step_date.isoformat(), "steps": steps}
        for step_date, steps in sorted(synced.items())
    ]


async def query_daily_steps(username: str, days: int = 7) -> list[dict]:
    """查询每日步数。

    参数：
        username (str)：用户名。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        list[dict]：由推导式构造的列表。
    """
    days = min(max(days, 1), 90)
    today = datetime.now().astimezone().date()
    start = today - timedelta(days=days - 1)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(DailySteps).where(
                DailySteps.username == username,
                DailySteps.date >= start,
                DailySteps.date <= today,
            )
        )
        values = {record.date: record.steps for record in result.scalars().all()}
    return [
        {"date": (start + timedelta(days=offset)).isoformat(), "steps": int(values.get(start + timedelta(days=offset), 0))}
        for offset in range(days)
    ]
