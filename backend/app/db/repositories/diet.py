"""饮食记录数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
import asyncio
from datetime import datetime
from typing import Optional

from sqlalchemy import select

from app.db.models import AsyncSessionLocal, DietRecord
from app.db.repositories.common import paginated_records


async def add_diet(
    username: str,
    meal_type: str,
    food_content: str,
    carbohydrate: Optional[float] = None,
    calories: Optional[float] = None,
    remark: Optional[str] = None,
    meal_time: Optional[datetime] = None,
    protein: Optional[float] = None,
    fat: Optional[float] = None,
    fiber: Optional[float] = None,
    sugar: Optional[float] = None,
) -> int:
    """新增饮食。

    参数：
        username (str)：用户名。
        meal_type (str)：类型。
        food_content (str)：内容。
        carbohydrate (Optional[float])：参数 carbohydrate。
        calories (Optional[float])：热量。
        remark (Optional[str])：备注。
        meal_time (Optional[datetime])：餐次时间。
        protein (Optional[float])：蛋白质。
        fat (Optional[float])：脂肪。
        fiber (Optional[float])：参数 fiber。
        sugar (Optional[float])：血糖。

    返回：
        int：新建或目标记录的主键 ID。
    """
    async with AsyncSessionLocal() as session:
        record = DietRecord(
            username=username,
            meal_type=meal_type,
            food_content=food_content,
            carbohydrate=carbohydrate,
            protein=protein,
            fat=fat,
            fiber=fiber,
            sugar=sugar,
            calories=calories,
            remark=remark,
            meal_time=meal_time or datetime.now(),
        )
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return record.id


async def query_diet(
    username: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    page: Optional[int] = 1,
    page_size: int = 20,
):
    """查询饮食。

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
            DietRecord,
            DietRecord.meal_time,
            username,
            start,
            end,
            page,
            page_size,
        )


async def delete_diet(username: str, record_id: int) -> bool:
    """删除饮食。

    参数：
        username (str)：用户名。
        record_id (int)：记录 ID。

    返回：
        bool：固定返回的布尔结果。
    """
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(DietRecord).where(
                DietRecord.id == record_id,
                DietRecord.username == username,
            )
        )
        if record is None:
            return False
        await session.delete(record)
        await session.commit()
        return True


async def update_diet(
    username: str,
    record_id: int,
    meal_type: Optional[str] = None,
    food_content: Optional[str] = None,
    carbohydrate: Optional[float] = None,
    calories: Optional[float] = None,
    remark: Optional[str] = None,
    meal_time: Optional[datetime] = None,
    protein: Optional[float] = None,
    fat: Optional[float] = None,
    fiber: Optional[float] = None,
    sugar: Optional[float] = None,
) -> bool:
    """更新饮食。

    参数：
        username (str)：用户名。
        record_id (int)：记录 ID。
        meal_type (Optional[str])：类型。
        food_content (Optional[str])：内容。
        carbohydrate (Optional[float])：参数 carbohydrate。
        calories (Optional[float])：热量。
        remark (Optional[str])：备注。
        meal_time (Optional[datetime])：餐次时间。
        protein (Optional[float])：蛋白质。
        fat (Optional[float])：脂肪。
        fiber (Optional[float])：参数 fiber。
        sugar (Optional[float])：血糖。

    返回：
        bool：固定返回的布尔结果。
    """
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(DietRecord).where(
                DietRecord.id == record_id,
                DietRecord.username == username,
            )
        )
        if record is None:
            return False
        if meal_type is not None:
            record.meal_type = meal_type
        if food_content is not None:
            record.food_content = food_content
        if carbohydrate is not None:
            record.carbohydrate = carbohydrate
        if protein is not None:
            record.protein = protein
        if fat is not None:
            record.fat = fat
        if fiber is not None:
            record.fiber = fiber
        if sugar is not None:
            record.sugar = sugar
        if calories is not None:
            record.calories = calories
        if remark is not None:
            record.remark = remark
        if meal_time is not None:
            record.meal_time = meal_time
        record.updated_at = datetime.now()
        await session.commit()
        return True


if __name__ == "__main__":
    asyncio.run(
        add_diet(
            "张三",
            "早餐",
            "全麦面包一片，牛奶250ml，鸡蛋一个",
            carbohydrate=25.5,
            calories=320,
            remark="清淡饮食",
        )
    )
