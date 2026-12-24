"""血糖记录数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
import asyncio
from datetime import datetime
from typing import Optional

from sqlalchemy import select

from app.db.models import AsyncSessionLocal, BloodGlucoseRecord
from app.db.repositories.common import normalize_measure_period, paginated_records


async def add_glucose(
    username: str,
    glucose_value: float,
    measure_period: str,
    remark: Optional[str] = None,
    record_time: Optional[datetime] = None,
    source: str = "manual",
    source_record_id: Optional[str] = None,
) -> int:
    """新增血糖。

    参数：
        username (str)：用户名。
        glucose_value (float)：数值。
        measure_period (str)：测量时段。
        remark (Optional[str])：备注。
        record_time (Optional[datetime])：记录时间。
        source (str)：来源。
        source_record_id (Optional[str])：记录 ID。

    返回：
        int：新建或目标记录的主键 ID。
    """
    async with AsyncSessionLocal() as session:
        record = BloodGlucoseRecord(
            username=username,
            glucose_value=glucose_value,
            measure_period=normalize_measure_period(measure_period),
            remark=remark,
            record_time=record_time or datetime.now(),
            source=source,
            source_record_id=source_record_id,
        )
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return record.id


async def query_glucose(
    username: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    page: Optional[int] = 1,
    page_size: int = 20,
):
    """查询血糖。

    参数：
        username (str)：用户名。
        start (Optional[datetime])：开始日期（含）。
        end (Optional[datetime])：结束日期（含）。
        page (Optional[int])：页码。
        page_size (int)：每页数量。

    返回：
        返回函数处理后的结果。
    """
    async with AsyncSessionLocal() as session:
        return await paginated_records(
            session,
            BloodGlucoseRecord,
            BloodGlucoseRecord.record_time,
            username,
            start,
            end,
            page,
            page_size,
        )


async def delete_glucose(username: str, record_id: int) -> bool:
    """删除血糖。

    参数：
        username (str)：用户名。
        record_id (int)：记录 ID。

    返回：
        bool：固定返回的布尔结果。
    """
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(BloodGlucoseRecord).where(
                BloodGlucoseRecord.id == record_id,
                BloodGlucoseRecord.username == username,
            )
        )
        if record is None:
            return False
        await session.delete(record)
        await session.commit()
        return True


async def update_glucose(
    username: str,
    record_id: int,
    glucose_value: Optional[float] = None,
    measure_period: Optional[str] = None,
    remark: Optional[str] = None,
    record_time: Optional[datetime] = None,
) -> bool:
    """更新血糖。

    参数：
        username (str)：用户名。
        record_id (int)：记录 ID。
        glucose_value (Optional[float])：数值。
        measure_period (Optional[str])：测量时段。
        remark (Optional[str])：备注。
        record_time (Optional[datetime])：记录时间。

    返回：
        bool：固定返回的布尔结果。
    """
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(BloodGlucoseRecord).where(
                BloodGlucoseRecord.id == record_id,
                BloodGlucoseRecord.username == username,
            )
        )
        if record is None:
            return False
        if glucose_value is not None:
            record.glucose_value = glucose_value
        if measure_period is not None:
            record.measure_period = normalize_measure_period(measure_period)
        if remark is not None:
            record.remark = remark
        if record_time is not None:
            record.record_time = record_time
        record.updated_at = datetime.now()
        await session.commit()
        return True


if __name__ == "__main__":
    asyncio.run(add_glucose("张三", 6.7, "空腹", "晨起测量"))
