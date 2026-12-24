"""糖康模式（tangkang schema）管理后台接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /articles：管理员创建文章
- PUT /articles/{article_id}：管理员更新文章
- DELETE /articles/{article_id}：管理员取消发布文章
- POST /banners：管理员创建横幅
- PUT /banners/{banner_id}：管理员更新横幅
- DELETE /banners/{banner_id}：管理员删除横幅
- POST /tips：管理员创建小贴士
- PUT /tips/{tip_id}：管理员更新小贴士
- DELETE /tips/{tip_id}：管理员删除小贴士
- POST /faqs：管理员创建常见问题
- PUT /faqs/{faq_id}：管理员更新常见问题
- DELETE /faqs/{faq_id}：管理员删除常见问题
- POST /dictionary：管理员创建字典
- PUT /dictionary/{dict_id}：管理员更新字典
- DELETE /dictionary/{dict_id}：管理员删除字典
- POST /coupon-templates：管理员创建优惠券模板
- PUT /coupon-templates/{template_id}：管理员更新优惠券模板
- GET /feedback：管理员列表反馈
- POST /feedback/{feedback_id}/reply：管理员回复反馈
- GET /operation-logs：管理员操作日志

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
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
    """创建。

    功能说明：创建。

    参数：
        table（str）：数据表。
        values（dict）：数值。

    返回：
        int：函数处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
        ValueError：参数取值不合法时抛出。
    """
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
    """更新。

    功能说明：更新。

    参数：
        table（str）：数据表。
        row_id（int）：记录 ID。
        values（dict）：数值。

    返回：
        int：函数处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
        ValueError：参数取值不合法时抛出。
    """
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
    """存在。

    功能说明：存在。

    参数：
        table（str）：数据表。
        row_id（int）：记录 ID。

    返回：
        bool：函数处理结果。

    异常：
        ValueError：参数取值不合法时抛出。
    """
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
    """审计。

    功能说明：审计。

    参数：
        request（Request，请求）：请求对象。
        action（str）：入参 action。
        resource_type（str）：类型。
        resource_id（Optional[int]，int）：记录 ID。
        detail（Optional[dict]，dict）：详情。

    返回：
        无返回值（None）。
    """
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
    """管理员创建文章（接口 POST /articles）。

    功能说明：后端接口 POST /articles 的处理函数，管理员创建文章并返回结果。

    参数：
        item（AdminArticleCreate，管理员Article创建）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 id 字段的响应字典。
    """
    article_id = await _create("tk_article", item.model_dump())
    await _audit(request, "create_article", "tk_article", article_id)
    return {"id": article_id}


@router.put("/articles/{article_id}")
async def admin_update_article(article_id: int, item: AdminArticleUpdate, request: Request):
    """管理员更新文章（接口 PUT /articles/{article_id}）。

    功能说明：后端接口 PUT /articles/{article_id} 的处理函数，管理员更新文章并返回结果。

    参数：
        article_id（int）：记录 ID。
        item（AdminArticleUpdate，管理员Article更新）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    affected = await _update("tk_article", article_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_article", article_id):
        raise HTTPException(status_code=404, detail="文章不存在")
    await _audit(request, "update_article", "tk_article", article_id)
    return {"msg": "文章已更新"}


@router.delete("/articles/{article_id}")
async def admin_unpublish_article(article_id: int, request: Request):
    """管理员取消发布文章（接口 DELETE /articles/{article_id}）。

    功能说明：后端接口 DELETE /articles/{article_id} 的处理函数，管理员取消发布文章并返回结果。

    参数：
        article_id（int）：记录 ID。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    affected = await _update("tk_article", article_id, {"status": 2})
    if affected == 0 and not await _exists("tk_article", article_id):
        raise HTTPException(status_code=404, detail="文章不存在")
    await _audit(request, "unpublish_article", "tk_article", article_id)
    return {"msg": "文章已下架（保留历史数据）"}


@router.post("/banners", status_code=201)
async def admin_create_banner(item: AdminBannerCreate, request: Request):
    """管理员创建横幅（接口 POST /banners）。

    功能说明：后端接口 POST /banners 的处理函数，管理员创建横幅并返回结果。

    参数：
        item（AdminBannerCreate，管理员Banner创建）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 id 字段的响应字典。
    """
    banner_id = await _create("tk_banner", item.model_dump())
    await _audit(request, "create_banner", "tk_banner", banner_id)
    return {"id": banner_id}


@router.put("/banners/{banner_id}")
async def admin_update_banner(banner_id: int, item: AdminBannerUpdate, request: Request):
    """管理员更新横幅（接口 PUT /banners/{banner_id}）。

    功能说明：后端接口 PUT /banners/{banner_id} 的处理函数，管理员更新横幅并返回结果。

    参数：
        banner_id（int）：记录 ID。
        item（AdminBannerUpdate，管理员Banner更新）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    affected = await _update("tk_banner", banner_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_banner", banner_id):
        raise HTTPException(status_code=404, detail="Banner不存在")
    await _audit(request, "update_banner", "tk_banner", banner_id)
    return {"msg": "Banner已更新"}


@router.delete("/banners/{banner_id}")
async def admin_delete_banner(banner_id: int, request: Request):
    """管理员删除横幅（接口 DELETE /banners/{banner_id}）。

    功能说明：后端接口 DELETE /banners/{banner_id} 的处理函数，管理员删除横幅并返回结果。

    参数：
        banner_id（int）：记录 ID。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    deleted = await tangkang.execute("DELETE FROM tk_banner WHERE id=%s", (banner_id,))
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Banner不存在")
    await _audit(request, "delete_banner", "tk_banner", banner_id)
    return {"msg": "Banner已删除"}


@router.post("/tips", status_code=201)
async def admin_create_tip(item: AdminTipCreate, request: Request):
    """管理员创建小贴士（接口 POST /tips）。

    功能说明：后端接口 POST /tips 的处理函数，管理员创建小贴士并返回结果。

    参数：
        item（AdminTipCreate，管理员Tip创建）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 id 字段的响应字典。
    """
    tip_id = await _create("tk_health_tip", item.model_dump())
    await _audit(request, "create_tip", "tk_health_tip", tip_id)
    return {"id": tip_id}


@router.put("/tips/{tip_id}")
async def admin_update_tip(tip_id: int, item: AdminTipUpdate, request: Request):
    """管理员更新小贴士（接口 PUT /tips/{tip_id}）。

    功能说明：后端接口 PUT /tips/{tip_id} 的处理函数，管理员更新小贴士并返回结果。

    参数：
        tip_id（int）：记录 ID。
        item（AdminTipUpdate，管理员Tip更新）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    affected = await _update("tk_health_tip", tip_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_health_tip", tip_id):
        raise HTTPException(status_code=404, detail="贴士不存在")
    await _audit(request, "update_tip", "tk_health_tip", tip_id)
    return {"msg": "贴士已更新"}


@router.delete("/tips/{tip_id}")
async def admin_delete_tip(tip_id: int, request: Request):
    """管理员删除小贴士（接口 DELETE /tips/{tip_id}）。

    功能说明：后端接口 DELETE /tips/{tip_id} 的处理函数，管理员删除小贴士并返回结果。

    参数：
        tip_id（int）：记录 ID。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    deleted = await tangkang.execute("DELETE FROM tk_health_tip WHERE id=%s", (tip_id,))
    if deleted == 0:
        raise HTTPException(status_code=404, detail="贴士不存在")
    await _audit(request, "delete_tip", "tk_health_tip", tip_id)
    return {"msg": "贴士已删除"}


@router.post("/faqs", status_code=201)
async def admin_create_faq(item: AdminFaqCreate, request: Request):
    """管理员创建常见问题（接口 POST /faqs）。

    功能说明：后端接口 POST /faqs 的处理函数，管理员创建常见问题并返回结果。

    参数：
        item（AdminFaqCreate，管理员Faq创建）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 id 字段的响应字典。
    """
    faq_id = await _create("tk_ai_faq", item.model_dump())
    await _audit(request, "create_faq", "tk_ai_faq", faq_id)
    return {"id": faq_id}


@router.put("/faqs/{faq_id}")
async def admin_update_faq(faq_id: int, item: AdminFaqUpdate, request: Request):
    """管理员更新常见问题（接口 PUT /faqs/{faq_id}）。

    功能说明：后端接口 PUT /faqs/{faq_id} 的处理函数，管理员更新常见问题并返回结果。

    参数：
        faq_id（int）：记录 ID。
        item（AdminFaqUpdate，管理员Faq更新）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    affected = await _update("tk_ai_faq", faq_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_ai_faq", faq_id):
        raise HTTPException(status_code=404, detail="FAQ不存在")
    await _audit(request, "update_faq", "tk_ai_faq", faq_id)
    return {"msg": "FAQ已更新"}


@router.delete("/faqs/{faq_id}")
async def admin_delete_faq(faq_id: int, request: Request):
    """管理员删除常见问题（接口 DELETE /faqs/{faq_id}）。

    功能说明：后端接口 DELETE /faqs/{faq_id} 的处理函数，管理员删除常见问题并返回结果。

    参数：
        faq_id（int）：记录 ID。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    deleted = await tangkang.execute("DELETE FROM tk_ai_faq WHERE id=%s", (faq_id,))
    if deleted == 0:
        raise HTTPException(status_code=404, detail="FAQ不存在")
    await _audit(request, "delete_faq", "tk_ai_faq", faq_id)
    return {"msg": "FAQ已删除"}


@router.post("/dictionary", status_code=201)
async def admin_create_dictionary(item: AdminDictionaryCreate, request: Request):
    """管理员创建字典（接口 POST /dictionary）。

    功能说明：后端接口 POST /dictionary 的处理函数，管理员创建字典并返回结果。

    参数：
        item（AdminDictionaryCreate，管理员Dictionary创建）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 id 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    try:
        dict_id = await _create("tk_sys_dict", item.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=409, detail="字典类型和键必须唯一") from exc
    await _audit(request, "create_dictionary", "tk_sys_dict", dict_id)
    return {"id": dict_id}


@router.put("/dictionary/{dict_id}")
async def admin_update_dictionary(dict_id: int, item: AdminDictionaryUpdate, request: Request):
    """管理员更新字典（接口 PUT /dictionary/{dict_id}）。

    功能说明：后端接口 PUT /dictionary/{dict_id} 的处理函数，管理员更新字典并返回结果。

    参数：
        dict_id（int）：记录 ID。
        item（AdminDictionaryUpdate，管理员Dictionary更新）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    affected = await _update("tk_sys_dict", dict_id, item.model_dump(exclude_unset=True))
    if affected == 0 and not await _exists("tk_sys_dict", dict_id):
        raise HTTPException(status_code=404, detail="字典项不存在")
    await _audit(request, "update_dictionary", "tk_sys_dict", dict_id)
    return {"msg": "字典项已更新"}


@router.delete("/dictionary/{dict_id}")
async def admin_delete_dictionary(dict_id: int, request: Request):
    """管理员删除字典（接口 DELETE /dictionary/{dict_id}）。

    功能说明：后端接口 DELETE /dictionary/{dict_id} 的处理函数，管理员删除字典并返回结果。

    参数：
        dict_id（int）：记录 ID。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    deleted = await tangkang.execute("DELETE FROM tk_sys_dict WHERE id=%s", (dict_id,))
    if deleted == 0:
        raise HTTPException(status_code=404, detail="字典项不存在")
    await _audit(request, "delete_dictionary", "tk_sys_dict", dict_id)
    return {"msg": "字典项已删除"}


@router.post("/coupon-templates", status_code=201)
async def admin_create_coupon_template(item: AdminCouponTemplateCreate, request: Request):
    """管理员创建优惠券模板（接口 POST /coupon-templates）。

    功能说明：后端接口 POST /coupon-templates 的处理函数，管理员创建优惠券模板并返回结果。

    参数：
        item（AdminCouponTemplateCreate，管理员优惠券模板创建）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 id 字段的响应字典。
    """
    template_id = await _create("tk_coupon_template", item.model_dump())
    await _audit(request, "create_coupon_template", "tk_coupon_template", template_id)
    return {"id": template_id}


@router.put("/coupon-templates/{template_id}")
async def admin_update_coupon_template(
    template_id: int,
    item: AdminCouponTemplateUpdate,
    request: Request,
):
    """管理员更新优惠券模板（接口 PUT /coupon-templates/{template_id}）。

    功能说明：后端接口 PUT /coupon-templates/{template_id} 的处理函数，管理员更新优惠券模板并返回结果。

    参数：
        template_id（int）：记录 ID。
        item（AdminCouponTemplateUpdate，管理员优惠券模板更新）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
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
    """管理员列表反馈（接口 GET /feedback）。

    功能说明：后端接口 GET /feedback 的处理函数，管理员列表反馈并返回结果。

    参数：
        page（int）：页码。
        page_size（int）：每页数量。
        status（Optional[int]，int）：状态值。

    返回：
        dict：包含 items、total、page、page_size 字段的响应字典。
    """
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
    """管理员回复反馈（接口 POST /feedback/{feedback_id}/reply）。

    功能说明：后端接口 POST /feedback/{feedback_id}/reply 的处理函数，管理员回复反馈并返回结果。

    参数：
        feedback_id（int）：记录 ID。
        item（AdminFeedbackReply，管理员FeedbackReply）：单条数据对象。
        request（Request，请求）：请求对象。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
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
    """管理员操作日志（接口 GET /operation-logs）。

    功能说明：后端接口 GET /operation-logs 的处理函数，管理员操作日志并返回结果。

    参数：
        page（int）：页码。
        page_size（int）：每页数量。
        module（Optional[str]，str）：入参 module。

    返回：
        dict：包含 items、total、page、page_size 字段的响应字典。
    """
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
