import asyncio
from datetime import datetime
from typing import Optional

from sqlalchemy import select

from app.db.models import AsyncSessionLocal, SportRecord, User
from app.db.repositories.common import normalize_intensity, paginated_records


_MET = {"低": 3, "中": 5, "高": 8}
_DEFAULT_WEIGHT = 65


def _calc_calories(duration: int, intensity: Optional[str], weight: float = _DEFAULT_WEIGHT) -> float:
    met = _MET.get(normalize_intensity(intensity) or "中", 5)
    safe_weight = weight if weight and 20 <= weight <= 300 else _DEFAULT_WEIGHT
    return round((met * safe_weight * duration) / 60, 1)


async def add_sport(
    username: str,
    sport_type: str,
    duration: int,
    intensity: Optional[str] = None,
    remark: Optional[str] = None,
    sport_time: Optional[datetime] = None,
    weight: Optional[float] = None,
) -> int:
    async with AsyncSessionLocal() as session:
        user_weight = weight
        if user_weight is None:
            user_weight = await session.scalar(select(User.weight).where(User.username == username))
        record = SportRecord(
            username=username,
            sport_type=sport_type,
            duration=duration,
            intensity=normalize_intensity(intensity),
            calories=_calc_calories(duration, intensity, user_weight),
            remark=remark,
            sport_time=sport_time or datetime.now(),
        )
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return record.id


async def query_sport(
    username: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    page: Optional[int] = 1,
    page_size: int = 20,
):
    async with AsyncSessionLocal() as session:
        return await paginated_records(
            session,
            SportRecord,
            SportRecord.sport_time,
            username,
            start,
            end,
            page,
            page_size,
        )


async def delete_sport(username: str, record_id: int) -> bool:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(SportRecord).where(
                SportRecord.id == record_id,
                SportRecord.username == username,
            )
        )
        if record is None:
            return False
        await session.delete(record)
        await session.commit()
        return True


async def update_sport(
    username: str,
    record_id: int,
    sport_type: Optional[str] = None,
    duration: Optional[int] = None,
    intensity: Optional[str] = None,
    remark: Optional[str] = None,
    sport_time: Optional[datetime] = None,
) -> bool:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(SportRecord).where(
                SportRecord.id == record_id,
                SportRecord.username == username,
            )
        )
        if record is None:
            return False
        if sport_type is not None:
            record.sport_type = sport_type
        if duration is not None:
            record.duration = duration
        if intensity is not None:
            record.intensity = normalize_intensity(intensity)
        if remark is not None:
            record.remark = remark
        if sport_time is not None:
            record.sport_time = sport_time
        weight = await session.scalar(select(User.weight).where(User.username == username))
        record.calories = _calc_calories(record.duration, record.intensity, weight)
        record.updated_at = datetime.now()
        await session.commit()
        return True


if __name__ == "__main__":
    asyncio.run(add_sport("张三", "快走", 40, "中", "晚饭后户外快走"))
