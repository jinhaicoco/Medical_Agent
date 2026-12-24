"""糖康模式（tangkang schema）报告接口路由模块（FastAPI APIRouter）。

包含以下接口：
- GET /home/overview：糖康首页概览
- GET /notifications：列出糖康通知
- GET /notifications/unread-count：糖康未读通知
- POST /notifications/{notification_id}/read：读取糖康通知
- POST /notifications/read-all：读取全部糖康通知
- POST /report/generate：生成糖康健康报告
- GET /report/latest：latest糖康健康报告
- GET /report/{report_id}：获取糖康健康报告

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.schemas import TkReportGenerate
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.db import tangkang


router = APIRouter(tags=["TangKang 报告与通知"])

NOTIFY_TYPE_NAME = {
    1: "血糖预警",
    2: "用药提醒",
    3: "报告",
    4: "系统",
    5: "亲友",
    6: "订单",
    7: "积分",
}
LEVEL_NAME = {1: "普通", 2: "重要", 3: "紧急"}


def _notification_payload(row: dict) -> dict:
    """通知数据。

    参数：
        row (dict)：行。

    返回：
        dict：包含 id、notify_type、notify_type_name、title、content、level、level_name、biz_type、biz_id、is_read 等 字段的字典。
    """
    return {
        "id": int(row["id"]),
        "notify_type": int(row["notify_type"]),
        "notify_type_name": NOTIFY_TYPE_NAME.get(int(row["notify_type"]), "未知"),
        "title": row["title"],
        "content": row["content"],
        "level": int(row["level"]),
        "level_name": LEVEL_NAME.get(int(row["level"]), "未知"),
        "biz_type": row["biz_type"],
        "biz_id": row["biz_id"],
        "is_read": bool(int(row["is_read"])),
        "read_at": row["read_at"],
        "created_at": row["created_at"],
    }


def _report_payload(row: dict) -> dict:
    """报告数据。

    参数：
        row (dict)：行。

    返回：
        dict：处理后的 payload（报告数据 的结果）。
    """
    payload = dict(row)
    detail = payload.get("detail")
    if isinstance(detail, str):
        try:
            payload["detail"] = json.loads(detail)
        except json.JSONDecodeError:
            pass
    payload.pop("rn", None)
    return payload


@router.get("/home/overview")
async def tangkang_home_overview(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康首页概览（GET /home/overview）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 row（糖康首页概览（GET /home/overview） 的结果）。

    异常：
        HTTPException(404)：用户不存在或已停用。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    row = await tangkang.fetch_one(
        "SELECT * FROM v_user_overview WHERE user_id=%s",
        (current_user.id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="用户不存在或已停用")
    return row


@router.get("/notifications")
async def list_tangkang_notifications(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    unread_only: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出糖康通知（GET /notifications）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        unread_only (bool)：未读仅。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：包含 items、total、unread_count、page、page_size 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    conditions = ["user_id=%s"]
    params: list = [current_user.id]
    if unread_only:
        conditions.append("is_read=0")
    where = " AND ".join(conditions)
    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM tk_notification WHERE {where}",
        tuple(params),
    )
    unread_row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS unread FROM tk_notification WHERE user_id=%s AND is_read=0",
        (current_user.id,),
    )
    rows = await tangkang.fetch_all(
        f"""
        SELECT * FROM tk_notification WHERE {where}
         ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s
        """,
        tuple(params) + (page_size, (page - 1) * page_size),
    )
    return {
        "items": [_notification_payload(row) for row in rows],
        "total": int(total_row["total"]) if total_row else 0,
        "unread_count": int(unread_row["unread"]) if unread_row else 0,
        "page": page,
        "page_size": page_size,
    }


@router.get("/notifications/unread-count")
async def tangkang_unread_notifications(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康未读通知（GET /notifications/unread-count）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 unread_count 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS unread FROM tk_notification WHERE user_id=%s AND is_read=0",
        (current_user.id,),
    )
    return {"unread_count": int(row["unread"]) if row else 0}


@router.post("/notifications/{notification_id}/read")
async def read_tangkang_notification(
    notification_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """读取糖康通知（POST /notifications/{notification_id}/read）。

    参数：
        notification_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：通知不存在或无权访问。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        """
        UPDATE tk_notification SET is_read=1, read_at=NOW()
         WHERE id=%s AND user_id=%s AND is_read=0
        """,
        (notification_id, current_user.id),
    )
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT id FROM tk_notification WHERE id=%s AND user_id=%s",
            (notification_id, current_user.id),
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="通知不存在或无权访问")
    return {"msg": "通知已标记为已读"}


@router.post("/notifications/read-all")
async def read_all_tangkang_notifications(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """读取全部糖康通知（POST /notifications/read-all）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 marked_read 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        "UPDATE tk_notification SET is_read=1, read_at=NOW() WHERE user_id=%s AND is_read=0",
        (current_user.id,),
    )
    return {"marked_read": affected}


@router.post("/report/generate", status_code=201)
async def generate_tangkang_health_report(
    item: TkReportGenerate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """生成糖康健康报告（POST /report/generate）。

    参数：
        item (TkReportGenerate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_report_payload` 的处理结果。

    异常：
        HTTPException(400)：透传底层异常信息（exc）。
        HTTPException(500)：报告生成未返回ID。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    try:
        values = await tangkang.call_procedure(
            "sp_generate_health_report",
            (current_user.id, item.report_type, item.start_date, item.end_date),
            ("@out_report_id",),
        )
    except tangkang.TangKangBusinessError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    report_id = int(values[0]) if values and values[0] is not None else None
    if report_id is None:
        raise HTTPException(status_code=500, detail="报告生成未返回ID")
    row = await tangkang.fetch_one(
        "SELECT * FROM tk_health_report WHERE id=%s AND user_id=%s",
        (report_id, current_user.id),
    )
    return _report_payload(row)


@router.get("/report/latest")
async def latest_tangkang_health_report(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """latest糖康健康报告（GET /report/latest）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    rows = await tangkang.fetch_all(
        "SELECT * FROM v_latest_health_report WHERE user_id=%s ORDER BY report_type",
        (current_user.id,),
    )
    return {"items": [_report_payload(row) for row in rows]}


@router.get("/report/{report_id}")
async def get_tangkang_health_report(
    report_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """获取糖康健康报告（GET /report/{report_id}）。

    参数：
        report_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_report_payload` 的处理结果。

    异常：
        HTTPException(404)：报告不存在或无权访问。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    row = await tangkang.fetch_one(
        "SELECT * FROM tk_health_report WHERE id=%s AND user_id=%s",
        (report_id, current_user.id),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="报告不存在或无权访问")
    return _report_payload(row)
