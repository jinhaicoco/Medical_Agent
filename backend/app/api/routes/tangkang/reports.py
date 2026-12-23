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
    row = await tangkang.fetch_one(
        "SELECT * FROM tk_health_report WHERE id=%s AND user_id=%s",
        (report_id, current_user.id),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="报告不存在或无权访问")
    return _report_payload(row)
