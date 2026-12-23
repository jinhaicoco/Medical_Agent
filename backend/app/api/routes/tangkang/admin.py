import json
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.dependencies import require_internal_token
from app.api.schemas import (
    AdminArticleCreate,
    AdminArticleUpdate,
    AdminBannerCreate,
    AdminBannerUpdate,
    AdminCouponTemplateCreate,
    AdminCouponTemplateUpdate,
    AdminDictionaryCreate,
    AdminDictionaryUpdate,
    AdminFaqCreate,
    AdminFaqUpdate,
    AdminFeedbackReply,
    AdminTipCreate,
    AdminTipUpdate,
)
from app.db import tangkang


router = APIRouter(
    prefix="/admin",
    tags=["TangKang 管理端"],
    dependencies=[Depends(require_internal_token)],
)

_ALLOWED_TABLES = {
    "tk_article",
    "tk_banner",
    "tk_health_tip",
    "tk_ai_faq",
    "tk_sys_dict",
    "tk_coupon_template",
}


async def _create(table: str, values: dict) -> int:
    if table not in _ALLOWED_TABLES:
        raise ValueError("Table is not allowed for admin writes")
    data = {key: value for key, value in values.items() if value is not None}
    if not data:
        raise HTTPException(status_code=422, detail="没有可写入的字段")
    columns = ", ".join(f"`{key}`" for key in data)
    placeholders = ", ".join(["%s"] * len(data))
    async with tangkang.connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                f"INSERT INTO `{table}` ({columns}) VALUES ({placeholders})",
                tuple(data.values()),
            )
            return int(cursor.lastrowid)


async def _update(table: str, row_id: int, values: dict) -> int:
    if table not in _ALLOWED_TABLES:
        raise ValueError("Table is not allowed for admin writes")
    data = {key: value for key, value in values.items() if value is not None}
    if not data:
        raise HTTPException(status_code=422, detail="没有需要更新的字段")
    assignments = ", ".join(f"`{key}`=%s" for key in data)
    async with tangkang.connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                f"UPDATE `{table}` SET {assignments} WHERE id=%s",
                tuple(data.values()) + (row_id,),
            )
            return int(cursor.rowcount or 0)


async def _exists(table: str, row_id: int) -> bool:
    if table not in _ALLOWED_TABLES:
        raise ValueError("Table is not allowed for admin reads")
    return await tangkang.fetch_one(f"SELECT id FROM `{table}` WHERE id=%s", (row_id,)) is not None


async def _audit(
    request: Request,
    action: str,
    resource_type: str,
    resource_id: Optional[int] = None,
    detail: Optional[dict] = None,
) -> None:
    # 管理端使用内部令牌，没有普通用户身份，因此 user_id 为 NULL。
    await tangkang.execute(
        """
        INSERT INTO tk_operation_log
            (user_id, module, action, request_uri, request_param, ip, result_code)
        VALUES (NULL, 'admin', %s, %s, %s, %s, 200)
        """,
        (
            action,
            str(request.url.path)[:255],
            json.dumps(
                {"resource_type": resource_type, "resource_id": resource_id, **(detail or {})},
                ensure_ascii=False,
            )[:2000],
            (request.client.host if request.client else None),
        ),
    )


@router.post("/articles", status_code=201)
async def admin_create_article(item: AdminArticleCreate, request: Request):
    article_id = await _create("tk_article", item.model_dump())
    await _audit(request, "create_article", "tk_article", article_id)
    return {"id": article_id}


@router.put("/articles/{article_id}")
async def admin_update_article(article_id: int, item: AdminArticleUpdate, request: Request):
    affected = await _update("tk_article", article_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_article", article_id):
        raise HTTPException(status_code=404, detail="文章不存在")
    await _audit(request, "update_article", "tk_article", article_id)
    return {"msg": "文章已更新"}


@router.delete("/articles/{article_id}")
async def admin_unpublish_article(article_id: int, request: Request):
    affected = await _update("tk_article", article_id, {"status": 2})
    if affected == 0 and not await _exists("tk_article", article_id):
        raise HTTPException(status_code=404, detail="文章不存在")
    await _audit(request, "unpublish_article", "tk_article", article_id)
    return {"msg": "文章已下架（保留历史数据）"}


@router.post("/banners", status_code=201)
async def admin_create_banner(item: AdminBannerCreate, request: Request):
    banner_id = await _create("tk_banner", item.model_dump())
    await _audit(request, "create_banner", "tk_banner", banner_id)
    return {"id": banner_id}


@router.put("/banners/{banner_id}")
async def admin_update_banner(banner_id: int, item: AdminBannerUpdate, request: Request):
    affected = await _update("tk_banner", banner_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_banner", banner_id):
        raise HTTPException(status_code=404, detail="Banner不存在")
    await _audit(request, "update_banner", "tk_banner", banner_id)
    return {"msg": "Banner已更新"}


@router.delete("/banners/{banner_id}")
async def admin_delete_banner(banner_id: int, request: Request):
    deleted = await tangkang.execute("DELETE FROM tk_banner WHERE id=%s", (banner_id,))
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Banner不存在")
    await _audit(request, "delete_banner", "tk_banner", banner_id)
    return {"msg": "Banner已删除"}


@router.post("/tips", status_code=201)
async def admin_create_tip(item: AdminTipCreate, request: Request):
    tip_id = await _create("tk_health_tip", item.model_dump())
    await _audit(request, "create_tip", "tk_health_tip", tip_id)
    return {"id": tip_id}


@router.put("/tips/{tip_id}")
async def admin_update_tip(tip_id: int, item: AdminTipUpdate, request: Request):
    affected = await _update("tk_health_tip", tip_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_health_tip", tip_id):
        raise HTTPException(status_code=404, detail="贴士不存在")
    await _audit(request, "update_tip", "tk_health_tip", tip_id)
    return {"msg": "贴士已更新"}


@router.delete("/tips/{tip_id}")
async def admin_delete_tip(tip_id: int, request: Request):
    deleted = await tangkang.execute("DELETE FROM tk_health_tip WHERE id=%s", (tip_id,))
    if deleted == 0:
        raise HTTPException(status_code=404, detail="贴士不存在")
    await _audit(request, "delete_tip", "tk_health_tip", tip_id)
    return {"msg": "贴士已删除"}


@router.post("/faqs", status_code=201)
async def admin_create_faq(item: AdminFaqCreate, request: Request):
    faq_id = await _create("tk_ai_faq", item.model_dump())
    await _audit(request, "create_faq", "tk_ai_faq", faq_id)
    return {"id": faq_id}


@router.put("/faqs/{faq_id}")
async def admin_update_faq(faq_id: int, item: AdminFaqUpdate, request: Request):
    affected = await _update("tk_ai_faq", faq_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_ai_faq", faq_id):
        raise HTTPException(status_code=404, detail="FAQ不存在")
    await _audit(request, "update_faq", "tk_ai_faq", faq_id)
    return {"msg": "FAQ已更新"}


@router.delete("/faqs/{faq_id}")
async def admin_delete_faq(faq_id: int, request: Request):
    deleted = await tangkang.execute("DELETE FROM tk_ai_faq WHERE id=%s", (faq_id,))
    if deleted == 0:
        raise HTTPException(status_code=404, detail="FAQ不存在")
    await _audit(request, "delete_faq", "tk_ai_faq", faq_id)
    return {"msg": "FAQ已删除"}


@router.post("/dictionary", status_code=201)
async def admin_create_dictionary(item: AdminDictionaryCreate, request: Request):
    try:
        dict_id = await _create("tk_sys_dict", item.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=409, detail="字典类型和键必须唯一") from exc
    await _audit(request, "create_dictionary", "tk_sys_dict", dict_id)
    return {"id": dict_id}


@router.put("/dictionary/{dict_id}")
async def admin_update_dictionary(dict_id: int, item: AdminDictionaryUpdate, request: Request):
    affected = await _update("tk_sys_dict", dict_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_sys_dict", dict_id):
        raise HTTPException(status_code=404, detail="字典项不存在")
    await _audit(request, "update_dictionary", "tk_sys_dict", dict_id)
    return {"msg": "字典项已更新"}


@router.delete("/dictionary/{dict_id}")
async def admin_delete_dictionary(dict_id: int, request: Request):
    deleted = await tangkang.execute("DELETE FROM tk_sys_dict WHERE id=%s", (dict_id,))
    if deleted == 0:
        raise HTTPException(status_code=404, detail="字典项不存在")
    await _audit(request, "delete_dictionary", "tk_sys_dict", dict_id)
    return {"msg": "字典项已删除"}


@router.post("/coupon-templates", status_code=201)
async def admin_create_coupon_template(item: AdminCouponTemplateCreate, request: Request):
    template_id = await _create("tk_coupon_template", item.model_dump())
    await _audit(request, "create_coupon_template", "tk_coupon_template", template_id)
    return {"id": template_id}


@router.put("/coupon-templates/{template_id}")
async def admin_update_coupon_template(
    template_id: int,
    item: AdminCouponTemplateUpdate,
    request: Request,
):
    affected = await _update(
        "tk_coupon_template",
        template_id,
        item.model_dump(exclude_unset=True),
    )
    if affected == 0 and not await _exists("tk_coupon_template", template_id):
        raise HTTPException(status_code=404, detail="优惠券模板不存在")
    await _audit(request, "update_coupon_template", "tk_coupon_template", template_id)
    return {"msg": "优惠券模板已更新"}


@router.get("/feedback")
async def admin_list_feedback(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[int] = Query(None, ge=0, le=2),
):
    conditions = ["1=1"]
    params: list = []
    if status is not None:
        conditions.append("f.status=%s")
        params.append(status)
    where = " AND ".join(conditions)
    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM tk_feedback f WHERE {where}",
        tuple(params),
    )
    rows = await tangkang.fetch_all(
        f"""
        SELECT f.*, u.username, u.nickname
          FROM tk_feedback f JOIN tk_user u ON u.id=f.user_id
         WHERE {where}
         ORDER BY f.status ASC, f.created_at DESC LIMIT %s OFFSET %s
        """,
        tuple(params) + (page_size, (page - 1) * page_size),
    )
    return {
        "items": rows,
        "total": int(total_row["total"]) if total_row else 0,
        "page": page,
        "page_size": page_size,
    }


@router.post("/feedback/{feedback_id}/reply")
async def admin_reply_feedback(
    feedback_id: int,
    item: AdminFeedbackReply,
    request: Request,
):
    affected = await tangkang.execute(
        """
        UPDATE tk_feedback
           SET reply=%s, status=2, replied_at=NOW()
         WHERE id=%s
        """,
        (item.reply, feedback_id),
    )
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT id FROM tk_feedback WHERE id=%s", (feedback_id,)
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="反馈不存在")
    await _audit(request, "reply_feedback", "tk_feedback", feedback_id)
    return {"msg": "反馈已回复"}


@router.get("/operation-logs")
async def admin_operation_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    module: Optional[str] = Query(None, max_length=50),
):
    conditions = ["1=1"]
    params: list = []
    if module:
        conditions.append("l.module=%s")
        params.append(module)
    where = " AND ".join(conditions)
    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM tk_operation_log l WHERE {where}",
        tuple(params),
    )
    rows = await tangkang.fetch_all(
        f"""
        SELECT l.id, l.user_id, u.username, l.module, l.action,
               l.request_uri, l.ip, l.cost_ms, l.result_code, l.created_at
          FROM tk_operation_log l
          LEFT JOIN tk_user u ON u.id=l.user_id
         WHERE {where}
         ORDER BY l.created_at DESC, l.id DESC LIMIT %s OFFSET %s
        """,
        tuple(params) + (page_size, (page - 1) * page_size),
    )
    return {
        "items": rows,
        "total": int(total_row["total"]) if total_row else 0,
        "page": page,
        "page_size": page_size,
    }
