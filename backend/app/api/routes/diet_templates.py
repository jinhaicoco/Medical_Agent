from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_current_user
from app.api.schemas import (
    DietTemplateCreate,
    DietTemplateFromRecord,
    DietTemplateUpdate,
    DietTemplateUse,
)
from app.db.models import User
from app.db.repositories.diet_template import (
    create_record_from_template,
    create_template,
    create_template_from_record,
    delete_template,
    list_templates,
    update_template,
)


router = APIRouter(tags=["饮食模板"])


@router.post("/diet/templates", status_code=201)
async def add_diet_template(
    item: DietTemplateCreate,
    current_user: User = Depends(get_current_user),
):
    try:
        return await create_template(
            current_user.username,
            item.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/diet/templates/from-record/{record_id}", status_code=201)
async def save_diet_template_from_record(
    record_id: int,
    item: DietTemplateFromRecord = DietTemplateFromRecord(),
    current_user: User = Depends(get_current_user),
):
    try:
        template = await create_template_from_record(
            current_user.username,
            record_id,
            item.name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if template is None:
        raise HTTPException(status_code=404, detail="饮食记录不存在或无权访问")
    return template


@router.get("/diet/templates")
async def get_diet_templates(
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None, min_length=1, max_length=50),
):
    return await list_templates(current_user.username, page, page_size, search)


@router.put("/diet/templates/{template_id}")
async def edit_diet_template(
    template_id: int,
    item: DietTemplateUpdate,
    current_user: User = Depends(get_current_user),
):
    try:
        template = await update_template(
            current_user.username,
            template_id,
            item.model_dump(exclude_unset=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if template is None:
        raise HTTPException(status_code=404, detail="饮食模板不存在或无权操作")
    return template


@router.delete("/diet/templates/{template_id}")
async def remove_diet_template(
    template_id: int,
    current_user: User = Depends(get_current_user),
):
    if not await delete_template(current_user.username, template_id):
        raise HTTPException(status_code=404, detail="饮食模板不存在或无权操作")
    return {"msg": "饮食模板已删除，历史饮食记录不受影响"}


@router.post("/diet/templates/{template_id}/use", status_code=201)
async def use_diet_template(
    template_id: int,
    item: DietTemplateUse,
    current_user: User = Depends(get_current_user),
):
    record = await create_record_from_template(
        current_user.username,
        template_id,
        item.meal_type,
        item.meal_time,
        item.remark,
    )
    if record is None:
        raise HTTPException(status_code=404, detail="饮食模板不存在或无权使用")
    return record
