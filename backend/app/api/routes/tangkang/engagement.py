from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.db import tangkang


router = APIRouter(tags=["TangKang 积分与商城"])


def _page(total: int, items: list, page: int, page_size: int) -> dict:
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/points")
async def tangkang_points(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    user = await tangkang.fetch_one(
        "SELECT points, growth_value FROM tk_user WHERE id=%s",
        (current_user.id,),
    )
    current_rank = await tangkang.fetch_one(
        "SELECT user_id, nickname, points, rank_no, dense_rank_no "
        "FROM v_user_points_rank WHERE user_id=%s",
        (current_user.id,),
    )
    leaderboard = await tangkang.fetch_all(
        "SELECT user_id, nickname, points, rank_no FROM v_user_points_rank "
        "ORDER BY rank_no LIMIT 10"
    )
    total_row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS total FROM tk_points_log WHERE user_id=%s",
        (current_user.id,),
    )
    logs = await tangkang.fetch_all(
        """
        SELECT id, change_amount, balance, biz_type, biz_id, remark, created_at
          FROM tk_points_log WHERE user_id=%s
         ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s
        """,
        (current_user.id, page_size, (page - 1) * page_size),
    )
    return {
        "points": int(user["points"]) if user else 0,
        "growth_value": int(user["growth_value"]) if user else 0,
        "rank": current_rank,
        "leaderboard": leaderboard,
        "logs": _page(
            int(total_row["total"]) if total_row else 0,
            logs,
            page,
            page_size,
        ),
    }


@router.post("/points/checkin")
async def tangkang_daily_checkin(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    try:
        reward, days = await tangkang.call_procedure(
            "sp_daily_checkin",
            (current_user.id,),
            ("@out_reward", "@out_days"),
        )
    except tangkang.TangKangBusinessError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    user = await tangkang.fetch_one(
        "SELECT points FROM tk_user WHERE id=%s",
        (current_user.id,),
    )
    return {
        "msg": "签到成功",
        "reward_points": int(reward or 0),
        "continuous_days": int(days or 0),
        "points_balance": int(user["points"]) if user else None,
    }


@router.get("/coupons")
async def tangkang_coupons(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    available = await tangkang.fetch_all(
        "SELECT * FROM v_available_coupon WHERE user_id=%s ORDER BY expire_at",
        (current_user.id,),
    )
    total_row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS total FROM tk_user_coupon WHERE user_id=%s",
        (current_user.id,),
    )
    history = await tangkang.fetch_all(
        """
        SELECT uc.id, uc.coupon_no, uc.status, uc.received_at, uc.expire_at,
               uc.used_at, uc.order_id,
               ct.coupon_name, ct.coupon_type, ct.threshold_amount,
               ct.discount_amount, ct.discount_rate
          FROM tk_user_coupon uc
          JOIN tk_coupon_template ct ON ct.id = uc.template_id
         WHERE uc.user_id=%s
         ORDER BY uc.received_at DESC LIMIT %s OFFSET %s
        """,
        (current_user.id, page_size, (page - 1) * page_size),
    )
    return {
        "available": available,
        "history": _page(
            int(total_row["total"]) if total_row else 0,
            history,
            page,
            page_size,
        ),
    }


@router.get("/coupons/templates")
async def tangkang_coupon_templates(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    rows = await tangkang.fetch_all(
        """
        SELECT id, coupon_name, coupon_type, threshold_amount, discount_amount,
               discount_rate, valid_days, total_qty, issued_qty, per_limit, scope,
               start_at, end_at
          FROM tk_coupon_template
         WHERE status=1 AND start_at <= NOW() AND end_at >= NOW()
         ORDER BY id DESC LIMIT 100
        """
    )
    return {
        "items": [
            {**row, "remaining_qty": max(0, int(row["total_qty"]) - int(row["issued_qty"]))}
            for row in rows
        ]
    }


@router.post("/coupons/receive/{template_id}", status_code=201)
async def receive_tangkang_coupon(
    template_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    try:
        values = await tangkang.call_procedure(
            "sp_receive_coupon",
            (current_user.id, template_id),
            ("@out_coupon_id",),
        )
    except tangkang.TangKangBusinessError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    coupon_id = int(values[0]) if values and values[0] is not None else None
    return {"msg": "优惠券领取成功", "user_coupon_id": coupon_id}


@router.get("/wallet")
async def tangkang_wallet(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    wallet = await tangkang.fetch_one(
        "SELECT balance, frozen_amount, total_recharge, total_consume "
        "FROM tk_wallet WHERE user_id=%s",
        (current_user.id,),
    )
    total_row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS total FROM tk_wallet_transaction WHERE user_id=%s",
        (current_user.id,),
    )
    transactions = await tangkang.fetch_all(
        """
        SELECT id, trade_no, direction, amount, balance_after, biz_type,
               order_id, remark, created_at
          FROM tk_wallet_transaction WHERE user_id=%s
         ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s
        """,
        (current_user.id, page_size, (page - 1) * page_size),
    )
    return {
        "wallet": wallet or {
            "balance": 0,
            "frozen_amount": 0,
            "total_recharge": 0,
            "total_consume": 0,
        },
        "transactions": _page(
            int(total_row["total"]) if total_row else 0,
            transactions,
            page,
            page_size,
        ),
    }


@router.get("/orders")
async def tangkang_orders(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    status: int = Query(-1, ge=-1, le=5),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    conditions = ["user_id=%s"]
    params: list = [current_user.id]
    if status >= 0:
        conditions.append("status=%s")
        params.append(status)
    where = " AND ".join(conditions)
    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM v_order_detail WHERE {where}",
        tuple(params),
    )
    rows = await tangkang.fetch_all(
        f"""
        SELECT * FROM v_order_detail WHERE {where}
         ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s
        """,
        tuple(params) + (page_size, (page - 1) * page_size),
    )
    return {
        **_page(int(total_row["total"]) if total_row else 0, rows, page, page_size),
        "note": "订单接口只读；支付必须接入并校验真实支付渠道回调，不能仅凭请求参数扣款。",
    }


@router.get("/orders/{order_id}")
async def tangkang_order_detail(
    order_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    order = await tangkang.fetch_one(
        """
        SELECT o.*, u.username, u.nickname
          FROM tk_order o JOIN tk_user u ON u.id=o.user_id
         WHERE o.id=%s AND o.user_id=%s
        """,
        (order_id, current_user.id),
    )
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在或无权访问")
    items = await tangkang.fetch_all(
        "SELECT * FROM tk_order_item WHERE order_id=%s ORDER BY id",
        (order_id,),
    )
    order["items"] = items
    return order
