from datetime import datetime
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db.models import AsyncSessionLocal, DietRecord, DietTemplate
from app.db.repositories.common import PageResult, page_payload


def template_payload(item: DietTemplate) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "meal_type": item.meal_type,
        "food_content": item.food_content,
        "calories": item.calories,
        "carbohydrate": item.carbohydrate,
        "protein": item.protein,
        "fat": item.fat,
        "fiber": item.fiber,
        "sugar": item.sugar,
        "remark": item.remark,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def record_payload(item: DietRecord) -> dict:
    return {
        "id": item.id,
        "meal_type": item.meal_type,
        "food_content": item.food_content,
        "meal_time": item.meal_time,
        "calories": item.calories,
        "carbohydrate": item.carbohydrate,
        "protein": item.protein,
        "fat": item.fat,
        "fiber": item.fiber,
        "sugar": item.sugar,
        "remark": item.remark,
    }


async def create_template(username: str, values: dict) -> dict:
    async with AsyncSessionLocal() as session:
        item = DietTemplate(username=username, **values)
        session.add(item)
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise ValueError("已存在同名饮食模板") from exc
        await session.refresh(item)
        return template_payload(item)


async def create_template_from_record(
    username: str,
    record_id: int,
    name: Optional[str] = None,
) -> Optional[dict]:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(DietRecord).where(
                DietRecord.id == record_id,
                DietRecord.username == username,
            )
        )
        if record is None:
            return None
        template = DietTemplate(
            username=username,
            name=(name or record.food_content.strip()[:50] or "常吃食物"),
            meal_type=record.meal_type,
            food_content=record.food_content,
            calories=record.calories,
            carbohydrate=record.carbohydrate,
            protein=record.protein,
            fat=record.fat,
            fiber=record.fiber,
            sugar=record.sugar,
            remark=record.remark,
        )
        session.add(template)
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise ValueError("已存在同名饮食模板") from exc
        await session.refresh(template)
        return template_payload(template)


async def list_templates(
    username: str,
    page: int = 1,
    page_size: int = 20,
    search: Optional[str] = None,
) -> dict:
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    conditions = [DietTemplate.username == username]
    search = search.strip() if search else None
    if search:
        conditions.append(
            DietTemplate.name.contains(search, autoescape=True)
            | DietTemplate.food_content.contains(search, autoescape=True)
        )
    async with AsyncSessionLocal() as session:
        total = await session.scalar(
            select(func.count()).select_from(DietTemplate).where(*conditions)
        )
        result = await session.execute(
            select(DietTemplate)
            .where(*conditions)
            .order_by(DietTemplate.updated_at.desc(), DietTemplate.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [template_payload(item) for item in result.scalars().all()]
    return page_payload(PageResult(items, int(total or 0), page, page_size))


async def update_template(username: str, template_id: int, values: dict) -> Optional[dict]:
    async with AsyncSessionLocal() as session:
        item = await session.scalar(
            select(DietTemplate).where(
                DietTemplate.id == template_id,
                DietTemplate.username == username,
            )
        )
        if item is None:
            return None
        for key, value in values.items():
            setattr(item, key, value)
        item.updated_at = datetime.now()
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise ValueError("已存在同名饮食模板") from exc
        await session.refresh(item)
        return template_payload(item)


async def delete_template(username: str, template_id: int) -> bool:
    async with AsyncSessionLocal() as session:
        item = await session.scalar(
            select(DietTemplate).where(
                DietTemplate.id == template_id,
                DietTemplate.username == username,
            )
        )
        if item is None:
            return False
        await session.delete(item)
        await session.commit()
        return True


async def create_record_from_template(
    username: str,
    template_id: int,
    meal_type: Optional[str],
    meal_time: Optional[datetime],
    remark: Optional[str],
) -> Optional[dict]:
    async with AsyncSessionLocal() as session:
        template = await session.scalar(
            select(DietTemplate).where(
                DietTemplate.id == template_id,
                DietTemplate.username == username,
            )
        )
        if template is None:
            return None
        record = DietRecord(
            username=username,
            meal_type=meal_type or template.meal_type,
            food_content=template.food_content,
            meal_time=meal_time or datetime.now(),
            calories=template.calories,
            carbohydrate=template.carbohydrate,
            protein=template.protein,
            fat=template.fat,
            fiber=template.fiber,
            sugar=template.sugar,
            remark=remark if remark is not None else template.remark,
        )
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return record_payload(record)
