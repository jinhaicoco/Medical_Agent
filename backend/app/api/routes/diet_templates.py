"""饮食模板接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /diet/templates：新增饮食模板
- POST /diet/templates/from-record/{record_id}：保存饮食模板从记录
- GET /diet/templates：获取饮食模板
- PUT /diet/templates/{template_id}：编辑饮食模板
- DELETE /diet/templates/{template_id}：移除饮食模板
- POST /diet/templates/{template_id}/use：使用饮食模板
"""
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
    """新增饮食模板（接口 POST /diet/templates）。

    功能说明：后端接口 POST /diet/templates 的处理函数，新增饮食模板并返回结果。

    参数：
        item（DietTemplateCreate，饮食模板创建）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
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
    """保存饮食模板从记录（接口 POST /diet/templates/from-record/{record_id}）。

    功能说明：后端接口 POST /diet/templates/from-record/{record_id} 的处理函数，保存饮食模板从记录并返回结果。

    参数：
        record_id（int）：记录 ID。
        item（DietTemplateFromRecord，饮食模板From记录）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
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
    """获取饮食模板（接口 GET /diet/templates）。

    功能说明：后端接口 GET /diet/templates 的处理函数，获取饮食模板并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。
        page（int）：页码。
        page_size（int）：每页数量。
        search（Optional[str]，str）：搜索。

    返回：
        返回处理结果。
    """
    return await list_templates(current_user.username, page, page_size, search)


@router.put("/diet/templates/{template_id}")
async def edit_diet_template(
    template_id: int,
    item: DietTemplateUpdate,
    current_user: User = Depends(get_current_user),
):
    """编辑饮食模板（接口 PUT /diet/templates/{template_id}）。

    功能说明：后端接口 PUT /diet/templates/{template_id} 的处理函数，编辑饮食模板并返回结果。

    参数：
        template_id（int）：记录 ID。
        item（DietTemplateUpdate，饮食模板更新）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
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
    """移除饮食模板（接口 DELETE /diet/templates/{template_id}）。

    功能说明：后端接口 DELETE /diet/templates/{template_id} 的处理函数，移除饮食模板并返回结果。

    参数：
        template_id（int）：记录 ID。
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    if not await delete_template(current_user.username, template_id):
        raise HTTPException(status_code=404, detail="饮食模板不存在或无权操作")
    return {"msg": "饮食模板已删除，历史饮食记录不受影响"}


@router.post("/diet/templates/{template_id}/use", status_code=201)
async def use_diet_template(
    template_id: int,
    item: DietTemplateUse,
    current_user: User = Depends(get_current_user),
):
    """使用饮食模板（接口 POST /diet/templates/{template_id}/use）。

    功能说明：后端接口 POST /diet/templates/{template_id}/use 的处理函数，使用饮食模板并返回结果。

    参数：
        template_id（int）：记录 ID。
        item（DietTemplateUse，饮食模板Use）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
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
