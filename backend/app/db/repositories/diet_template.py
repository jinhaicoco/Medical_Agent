"""饮食模板数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db.models import AsyncSessionLocal, DietRecord, DietTemplate
from app.db.repositories.common import PageResult, page_payload


def template_payload(item: DietTemplate) -> dict:
    """模板数据。

    参数：
        item (DietTemplate)：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 id、name、meal_type、food_content、calories、carbohydrate、protein、fat、fiber、sugar 等 字段的字典。
    """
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
    """记录数据。

    参数：
        item (DietRecord)：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 id、meal_type、food_content、meal_time、calories、carbohydrate、protein、fat、fiber、sugar 等 字段的字典。
    """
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
    """创建模板。

    参数：
        username (str)：用户名。
        values (dict)：待写入字段字典。

    返回：
        dict：`template_payload` 的返回结果。

    异常：
        ValueError：已存在同名饮食模板。
    """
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
    """创建模板从记录。

    参数：
        username (str)：用户名。
        record_id (int)：记录 ID。
        name (Optional[str])：名称。

    返回：
        Optional[dict]：`template_payload` 的返回结果。

    异常：
        ValueError：已存在同名饮食模板。
    """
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
    """列出模板。

    参数：
        username (str)：用户名。
        page (int)：页码。
        page_size (int)：每页数量。
        search (Optional[str])：搜索。

    返回：
        dict：分页信息，包含 items、total、page、page_size。
    """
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
    """更新模板。

    参数：
        username (str)：用户名。
        template_id (int)：记录 ID。
        values (dict)：待写入字段字典。

    返回：
        Optional[dict]：`template_payload` 的返回结果。

    异常：
        ValueError：已存在同名饮食模板。
    """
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
    """删除模板。

    参数：
        username (str)：用户名。
        template_id (int)：记录 ID。

    返回：
        bool：固定返回的布尔结果。
    """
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
    """创建记录从模板。

    参数：
        username (str)：用户名。
        template_id (int)：记录 ID。
        meal_type (Optional[str])：类型。
        meal_time (Optional[datetime])：餐次时间。
        remark (Optional[str])：备注。

    返回：
        Optional[dict]：`record_payload` 的返回结果。
    """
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
