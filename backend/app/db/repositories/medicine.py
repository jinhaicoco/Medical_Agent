import asyncio
from datetime import datetime
from typing import Optional

from sqlalchemy import select

from app.db.models import AsyncSessionLocal, MedicineRecord
from app.db.repositories.common import paginated_records


async def add_medicine(
    username: str,
    medicine_name: str,
    dosage: Optional[str] = None,
    is_taken: bool = True,
    remark: Optional[str] = None,
    take_time: Optional[datetime] = None,
) -> int:
    async with AsyncSessionLocal() as session:
        record = MedicineRecord(
            username=username,
            medicine_name=medicine_name,
            dosage=dosage,
            is_taken=is_taken,
            remark=remark,
            take_time=take_time or datetime.now(),
        )
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return record.id


async def query_medicine(
    username: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    page: Optional[int] = 1,
    page_size: int = 20,
):
    async with AsyncSessionLocal() as session:
        return await paginated_records(
            session,
            MedicineRecord,
            MedicineRecord.take_time,
            username,
            start,
            end,
            page,
            page_size,
        )


async def delete_medicine(username: str, record_id: int) -> bool:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(MedicineRecord).where(
                MedicineRecord.id == record_id,
                MedicineRecord.username == username,
            )
        )
        if record is None:
            return False
        await session.delete(record)
        await session.commit()
        return True


async def update_medicine_taken(username: str, record_id: int, is_taken: bool) -> bool:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(MedicineRecord).where(
                MedicineRecord.id == record_id,
                MedicineRecord.username == username,
            )
        )
        if record is None:
            return False
        record.is_taken = is_taken
        record.updated_at = datetime.now()
        await session.commit()
        return True


async def update_medicine(
    username: str,
    record_id: int,
    medicine_name: Optional[str] = None,
    dosage: Optional[str] = None,
    is_taken: Optional[bool] = None,
    remark: Optional[str] = None,
    take_time: Optional[datetime] = None,
) -> bool:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(MedicineRecord).where(
                MedicineRecord.id == record_id,
                MedicineRecord.username == username,
            )
        )
        if record is None:
            return False
        if medicine_name is not None:
            record.medicine_name = medicine_name
        if dosage is not None:
            record.dosage = dosage
        if is_taken is not None:
            record.is_taken = is_taken
        if remark is not None:
            record.remark = remark
        if take_time is not None:
            record.take_time = take_time
        record.updated_at = datetime.now()
        await session.commit()
        return True


if __name__ == "__main__":
    asyncio.run(add_medicine("张三", "二甲双胍", "0.5g", True, "餐后服用"))
