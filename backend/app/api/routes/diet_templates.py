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
    """新增饮食模板（POST /diet/templates）。

    参数：
        item (DietTemplateCreate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(409)：透传底层异常信息（exc）。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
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
    """保存饮食模板从记录（POST /diet/templates/from-record/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        item (DietTemplateFromRecord)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 template（保存饮食模板从记录（POST /diet/templates/from-record/{record_id}） 的结果）。

    异常：
        HTTPException(409)：透传底层异常信息（exc）。
        HTTPException(404)：饮食记录不存在或无权访问。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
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
    """获取饮食模板（GET /diet/templates）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        page (int)：页码。
        page_size (int)：每页数量。
        search (Optional[str])：搜索。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return await list_templates(current_user.username, page, page_size, search)


@router.put("/diet/templates/{template_id}")
async def edit_diet_template(
    template_id: int,
    item: DietTemplateUpdate,
    current_user: User = Depends(get_current_user),
):
    """编辑饮食模板（PUT /diet/templates/{template_id}）。

    参数：
        template_id (int)：记录 ID。
        item (DietTemplateUpdate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 template（编辑饮食模板（PUT /diet/templates/{template_id}） 的结果）。

    异常：
        HTTPException(409)：透传底层异常信息（exc）。
        HTTPException(404)：饮食模板不存在或无权操作。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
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
    """移除饮食模板（DELETE /diet/templates/{template_id}）。

    参数：
        template_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：饮食模板不存在或无权操作。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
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
    """使用饮食模板（POST /diet/templates/{template_id}/use）。

    参数：
        template_id (int)：记录 ID。
        item (DietTemplateUse)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 record（使用饮食模板（POST /diet/templates/{template_id}/use） 的结果）。

    异常：
        HTTPException(404)：饮食模板不存在或无权使用。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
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
