"""TangKang 会员中心：积分、钱包、优惠券、订单。

数据按用户存放在 ``data/member_store.json``（tk_app 账号无建表权限，JSON 持久化在重启后仍保留）。
"""
from __future__ import annotations

import json
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException

from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.config.config import BACKEND_DIR


router = APIRouter(tags=["TangKang 会员中心"])

_DATA_DIR = BACKEND_DIR / "data"
_MEMBER_FILE = _DATA_DIR / "member_store.json"
_lock = threading.RLock()

LEVELS = [
    {
        "level": 1,
        "name": "普通会员",
        "threshold": 0,
        "discount": 1.0,
        "benefits": ["健康数据记录与趋势分析", "每日签到领积分", "积分兑换优惠券"],
    },
    {
        "level": 2,
        "name": "银卡会员",
        "threshold": 500,
        "discount": 0.95,
        "benefits": ["普通会员全部权益", "商城下单享 95 折", "生日专属优惠券"],
    },
    {
        "level": 3,
        "name": "金卡会员",
        "threshold": 1500,
        "discount": 0.9,
        "benefits": ["银卡会员全部权益", "商城下单享 9 折", "优先专属客服通道"],
    },
]

PRODUCTS = [
    {"id": "p1", "name": "血糖试纸套装（50片）", "price": 59.0, "desc": "适配主流血糖仪，居家自测更方便", "tag": "热销"},
    {"id": "p2", "name": "糖康控糖服务包（月卡）", "price": 99.0, "desc": "28 天饮食运动计划 + 每周随访提醒", "tag": "推荐"},
    {"id": "p3", "name": "注册营养师 1 对 1 咨询", "price": 149.0, "desc": "30 分钟图文/电话咨询，定制饮食方案", "tag": "专享"},
    {"id": "p4", "name": "会员专享体检卡", "price": 299.0, "desc": "血糖、糖化血红蛋白等基础筛查项目", "tag": "超值"},
]

COUPON_TEMPLATES = [
    {"key": "c5", "title": "满50减5元券", "amount": 5.0, "min_amount": 50.0, "points": 100},
    {"key": "c15", "title": "满100减15元券", "amount": 15.0, "min_amount": 100.0, "points": 250},
    {"key": "c30", "title": "满200减30元券", "amount": 30.0, "min_amount": 200.0, "points": 450},
]

WELCOME_POINTS = 200
CHECKIN_POINTS = 10
CHECKIN_GROWTH = 5


def _now_text() -> str:
    """当前时间文本。

    返回：
        str：`strftime` 的返回结果。
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _load_store() -> dict:
    """加载存储。

    返回：
        dict：包含 users 字段的字典。
    """
    try:
        data = json.loads(_MEMBER_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"users": {}}
    except (OSError, ValueError):
        return {"users": {}}


def _save_store(store: dict) -> None:
    """保存存储。

    参数：
        store (dict)：存储。

    返回：
        无返回值。
    """
    _MEMBER_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = _MEMBER_FILE.with_name(_MEMBER_FILE.name + ".tmp")
    tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_MEMBER_FILE)


def _level_info(growth: int) -> dict:
    """级别信息。

    参数：
        growth (int)：参数 growth。

    返回：
        dict：处理后的 current（级别信息 的结果）。
    """
    current = LEVELS[0]
    for tier in LEVELS:
        if growth >= tier["threshold"]:
            current = tier
    return current


def _next_level(growth: int) -> Optional[dict]:
    """下一个级别。

    参数：
        growth (int)：参数 growth。

    返回：
        Optional[dict]：处理后的 tier（下一个级别 的结果）。
    """
    for tier in LEVELS:
        if growth < tier["threshold"]:
            return tier
    return None


def _new_coupon(account: dict, template: dict, source: str) -> dict:
    """新的优惠券。

    参数：
        account (dict)：账户。
        template (dict)：模板。
        source (str)：来源。

    返回：
        dict：处理后的 coupon（新的优惠券 的结果）。
    """
    account["coupon_seq"] = int(account.get("coupon_seq", 0)) + 1
    coupon = {
        "id": account["coupon_seq"],
        "title": template["title"],
        "amount": float(template["amount"]),
        "min_amount": float(template["min_amount"]),
        "status": "unused",
        "source": source,
        "expire_at": (date.today() + timedelta(days=30)).isoformat(),
        "created_at": _now_text(),
        "used_order_id": None,
    }
    account["coupons"].append(coupon)
    return coupon


def _new_account() -> dict:
    """新的账户。

    返回：
        dict：处理后的 account（新的账户 的结果）。
    """
    account = {
        "points": WELCOME_POINTS,
        "growth": WELCOME_POINTS,
        "balance": 0.0,
        "checkin_date": "",
        "points_log": [
            {"title": "新会员注册礼", "delta": WELCOME_POINTS, "time": _now_text()}
        ],
        "wallet_log": [],
        "coupons": [],
        "orders": [],
        "order_seq": 0,
        "coupon_seq": 0,
    }
    _new_coupon(account, COUPON_TEMPLATES[0], "新会员礼券")
    _new_coupon(account, COUPON_TEMPLATES[1], "新会员礼券")
    return account


def _account(store: dict, user_id: int) -> dict:
    """账户。

    参数：
        store (dict)：存储。
        user_id (int)：用户 ID。

    返回：
        dict：账户的结果。
    """
    users = store.setdefault("users", {})
    key = str(user_id)
    if key not in users:
        users[key] = _new_account()
    return users[key]


def _coupon_status(coupon: dict) -> str:
    """优惠券状态。

    参数：
        coupon (dict)：优惠券。

    返回：
        返回查表结果；未命中时返回默认值（可能为 None）。
    """
    if coupon.get("status") != "unused":
        return coupon.get("status", "used")
    expire = coupon.get("expire_at")
    if expire and str(expire) < date.today().isoformat():
        return "expired"
    return "unused"


def _coupon_public(coupon: dict) -> dict:
    """优惠券公开。

    参数：
        coupon (dict)：优惠券。

    返回：
        dict：包含 id、title、amount、min_amount、status、source、expire_at、created_at 字段的字典。
    """
    return {
        "id": int(coupon["id"]),
        "title": coupon["title"],
        "amount": float(coupon["amount"]),
        "min_amount": float(coupon["min_amount"]),
        "status": _coupon_status(coupon),
        "source": coupon.get("source"),
        "expire_at": coupon.get("expire_at"),
        "created_at": coupon.get("created_at"),
    }


def _overview(account: dict) -> dict:
    """概览。

    参数：
        account (dict)：账户。

    返回：
        dict：包含 level、level_name、discount、discount_text、benefits、levels、growth、progress、next_level、points 等 字段的字典。
    """
    level = _level_info(int(account.get("growth", 0)))
    next_level = _next_level(int(account.get("growth", 0)))
    if next_level:
        span = max(1, next_level["threshold"] - level["threshold"])
        progress = int(min(100, max(0, (account["growth"] - level["threshold"]) / span * 100)))
        next_info = {
            "name": next_level["name"],
            "threshold": next_level["threshold"],
            "need_growth": next_level["threshold"] - int(account["growth"]),
        }
    else:
        progress = 100
        next_info = None
    coupons = account.get("coupons", [])
    unused = [c for c in coupons if _coupon_status(c) == "unused"]
    return {
        "level": level["level"],
        "level_name": level["name"],
        "discount": level["discount"],
        "discount_text": ("原价" if level["discount"] >= 1 else f"{level['discount'] * 10:.1f}折"),
        "benefits": level["benefits"],
        "levels": [
            {"level": t["level"], "name": t["name"], "threshold": t["threshold"], "discount": t["discount"], "benefits": t["benefits"]}
            for t in LEVELS
        ],
        "growth": int(account.get("growth", 0)),
        "progress": progress,
        "next_level": next_info,
        "points": int(account.get("points", 0)),
        "balance": round(float(account.get("balance", 0.0)), 2),
        "coupon_count": len(unused),
        "coupon_total": len(coupons),
        "checked_in_today": account.get("checkin_date") == date.today().isoformat(),
    }


@router.get("/member/overview")
async def member_overview(current_user: TkUserContext = Depends(get_tangkang_current_user)):
    """成员概览（GET /member/overview）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（成员概览（GET /member/overview） 的结果）。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        result = _overview(account)
        _save_store(store)
        return result


@router.post("/member/checkin")
async def member_checkin(current_user: TkUserContext = Depends(get_tangkang_current_user)):
    """成员签到（POST /member/checkin）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、awarded、overview 字段的字典。

    异常：
        HTTPException(409)：今天已经签到过了，明天再来吧。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    today = date.today().isoformat()
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        if account.get("checkin_date") == today:
            raise HTTPException(status_code=409, detail="今天已经签到过了，明天再来吧")
        account["checkin_date"] = today
        account["points"] = int(account.get("points", 0)) + CHECKIN_POINTS
        account["growth"] = int(account.get("growth", 0)) + CHECKIN_GROWTH
        account["points_log"].insert(
            0,
            {"title": "每日签到", "delta": CHECKIN_POINTS, "time": _now_text()},
        )
        result = _overview(account)
        _save_store(store)
    return {"msg": f"签到成功，积分 +{CHECKIN_POINTS}", "awarded": CHECKIN_POINTS, "overview": result}


@router.get("/member/points")
async def member_points(current_user: TkUserContext = Depends(get_tangkang_current_user)):
    """成员积分（GET /member/points）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（成员积分（GET /member/points） 的结果）。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        result = {
            "points": int(account.get("points", 0)),
            "checked_in_today": account.get("checkin_date") == date.today().isoformat(),
            "records": account.get("points_log", [])[:100],
            "exchange_options": COUPON_TEMPLATES,
        }
        _save_store(store)
        return result


@router.get("/member/wallet")
async def member_wallet(current_user: TkUserContext = Depends(get_tangkang_current_user)):
    """成员钱包（GET /member/wallet）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（成员钱包（GET /member/wallet） 的结果）。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        result = {
            "balance": round(float(account.get("balance", 0.0)), 2),
            "records": account.get("wallet_log", [])[:100],
            "recharge_options": [10, 50, 100, 200],
        }
        _save_store(store)
        return result


@router.post("/member/wallet/recharge")
async def member_wallet_recharge(
    payload: dict = Body(...),
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """成员钱包充值（POST /member/wallet/recharge）。

    参数：
        payload (dict)：请求/令牌载荷字典。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（成员钱包充值（POST /member/wallet/recharge） 的结果）。

    异常：
        HTTPException(422)：充值金额无效。
        HTTPException(422)：充值金额需在 0~10000 元之间。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    try:
        amount = round(float(payload.get("amount", 0)), 2)
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="充值金额无效")
    if amount <= 0 or amount > 10000:
        raise HTTPException(status_code=422, detail="充值金额需在 0~10000 元之间")
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        account["balance"] = round(float(account.get("balance", 0.0)) + amount, 2)
        account["growth"] = int(account.get("growth", 0)) + int(amount)
        account["wallet_log"].insert(
            0,
            {"title": "账户充值", "delta": amount, "balance": account["balance"], "time": _now_text()},
        )
        result = {
            "msg": f"充值成功 ¥{amount:.2f}",
            "balance": account["balance"],
        }
        _save_store(store)
        return result


@router.get("/member/coupons")
async def member_coupons(current_user: TkUserContext = Depends(get_tangkang_current_user)):
    """成员优惠券（GET /member/coupons）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（成员优惠券（GET /member/coupons） 的结果）。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        items = [_coupon_public(c) for c in account.get("coupons", [])]
        items.sort(key=lambda c: (c["status"] != "unused", -c["id"]))
        result = {
            "items": items,
            "unused_count": sum(1 for c in items if c["status"] == "unused"),
            "templates": [
                {**t, "points": int(t["points"])} for t in COUPON_TEMPLATES
            ],
        }
        _save_store(store)
        return result


@router.post("/member/coupons/exchange")
async def member_exchange_coupon(
    payload: dict = Body(...),
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """成员兑换优惠券（POST /member/coupons/exchange）。

    参数：
        payload (dict)：请求/令牌载荷字典。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（成员兑换优惠券（POST /member/coupons/exchange） 的结果）。

    异常：
        HTTPException(422)：优惠券类型不存在。
        HTTPException(400)：积分不足，继续签到或消费攒积分吧。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    key = str(payload.get("key") or "")
    template = next((t for t in COUPON_TEMPLATES if t["key"] == key), None)
    if template is None:
        raise HTTPException(status_code=422, detail="优惠券类型不存在")
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        if int(account.get("points", 0)) < int(template["points"]):
            raise HTTPException(status_code=400, detail="积分不足，继续签到或消费攒积分吧")
        account["points"] = int(account["points"]) - int(template["points"])
        account["points_log"].insert(
            0,
            {"title": f"兑换「{template['title']}」", "delta": -int(template["points"]), "time": _now_text()},
        )
        coupon = _new_coupon(account, template, "积分兑换")
        result = {
            "msg": "兑换成功",
            "coupon": _coupon_public(coupon),
            "points": account["points"],
        }
        _save_store(store)
        return result


@router.get("/member/products")
async def member_products(current_user: TkUserContext = Depends(get_tangkang_current_user)):
    """成员商品（GET /member/products）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 items、level_name、discount_text 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        overview = _overview(account)
        products = []
        for product in PRODUCTS:
            member_price = round(product["price"] * overview["discount"], 2)
            products.append({**product, "member_price": member_price})
        _save_store(store)
        return {"items": products, "level_name": overview["level_name"], "discount_text": overview["discount_text"]}


@router.get("/member/orders")
async def member_orders(current_user: TkUserContext = Depends(get_tangkang_current_user)):
    """成员订单（GET /member/orders）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        orders = sorted(account.get("orders", []), key=lambda o: -int(o["id"]))
        _save_store(store)
        return {"items": orders}


def _resolve_order_product(payload: dict) -> tuple[dict, int]:
    """校验下单参数：商品必须存在，数量为 1~20 的整数。

    异常：
        HTTPException(422)：商品不存在、数量无法解析或超出允许范围。
    """
    product_id = str(payload.get("product_id") or "")
    product = next((p for p in PRODUCTS if p["id"] == product_id), None)
    if product is None:
        raise HTTPException(status_code=422, detail="商品不存在")
    try:
        quantity = int(payload.get("quantity", 1))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="购买数量无效")
    if quantity < 1 or quantity > 20:
        raise HTTPException(status_code=422, detail="购买数量需在 1~20 之间")
    return product, quantity


def _apply_order_coupon(account: dict, coupon_id, member_price: float) -> tuple[Optional[dict], float]:
    """校验并试算优惠券，返回（优惠券对象, 抵扣金额）；未传券时返回 (None, 0)。

    规则：优惠券必须属于当前账户、状态为未使用，且会员价达到使用门槛
    （``min_amount``）；抵扣金额不超过会员价。
    """
    if coupon_id in (None, "", 0, "0"):
        return None, 0.0
    try:
        coupon = next((c for c in account["coupons"] if int(c["id"]) == int(coupon_id)), None)
    except (TypeError, ValueError):
        coupon = None
    if coupon is None:
        raise HTTPException(status_code=404, detail="优惠券不存在")
    if _coupon_status(coupon) != "unused":
        raise HTTPException(status_code=400, detail="优惠券已使用或已过期")
    if member_price < float(coupon["min_amount"]):
        raise HTTPException(
            status_code=400,
            detail=f"未达到该券使用门槛（满{float(coupon['min_amount']):g}元可用）",
        )
    return coupon, min(member_price, float(coupon["amount"]))


def _record_paid_order(
    account: dict,
    product: dict,
    quantity: int,
    subtotal: float,
    member_price: float,
    coupon: Optional[dict],
    coupon_discount: float,
    total: float,
) -> dict:
    """扣减余额、核销优惠券、累计积分/成长值并写入订单与钱包流水。

    调用方需已持有 ``_lock`` 且确认余额充足；所有金额按 2 位小数取整。
    """
    account["order_seq"] = int(account.get("order_seq", 0)) + 1
    order_id = account["order_seq"]
    balance = round(float(account.get("balance", 0.0)), 2)
    account["balance"] = round(balance - total, 2)
    earned_points = int(total)
    account["points"] = int(account.get("points", 0)) + earned_points
    account["growth"] = int(account.get("growth", 0)) + int(total)

    if coupon is not None:
        coupon["status"] = "used"
        coupon["used_order_id"] = order_id
        account["points_log"].insert(
            0,
            {"title": f"订单 #{order_id} 使用优惠券", "delta": 0, "time": _now_text()},
        )

    now = _now_text()
    order = {
        "id": order_id,
        "order_no": f"TK{datetime.now().strftime('%Y%m%d')}{order_id:04d}",
        "product_id": product["id"],
        "product_name": product["name"],
        "quantity": quantity,
        "unit_price": float(product["price"]),
        "subtotal": subtotal,
        "member_discount": round(subtotal - member_price, 2),
        "coupon_id": int(coupon["id"]) if coupon else None,
        "coupon_title": coupon["title"] if coupon else None,
        "coupon_discount": round(coupon_discount, 2),
        "total": total,
        "status": "paid",
        "status_text": "已支付",
        "created_at": now,
        "paid_at": now,
        "points_earned": earned_points,
    }
    account["orders"].insert(0, order)
    account["wallet_log"].insert(
        0,
        {"title": f"购买「{product['name']}」", "delta": -total, "balance": account["balance"], "time": now},
    )
    if earned_points > 0:
        account["points_log"].insert(
            0,
            {"title": f"订单 #{order_id} 消费返积分", "delta": earned_points, "time": now},
        )
    return order


@router.post("/member/orders")
async def member_create_order(
    payload: dict = Body(...),
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """会员商城下单（POST /member/orders）：余额支付并立即完成订单。

    流程：校验商品与数量 → 计算会员价 → 校验/试算优惠券 → 校验余额 →
    记录订单、扣款、核销券并累计积分与成长值。整个流程在文件锁内完成。

    异常：
        HTTPException(422)：商品不存在或购买数量无效/越界。
        HTTPException(404)：优惠券不存在。
        HTTPException(400)：优惠券已使用/已过期、未达门槛或钱包余额不足。
        HTTPException(401)：未登录、令牌无效或账号失效。
    """
    product, quantity = _resolve_order_product(payload)
    coupon_id = payload.get("coupon_id")
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        overview = _overview(account)
        subtotal = round(float(product["price"]) * quantity, 2)
        member_price = round(subtotal * overview["discount"], 2)

        coupon, coupon_discount = _apply_order_coupon(account, coupon_id, member_price)
        total = round(max(0.0, member_price - coupon_discount), 2)
        balance = round(float(account.get("balance", 0.0)), 2)
        if balance < total:
            raise HTTPException(
                status_code=400,
                detail=f"钱包余额不足（需 ¥{total:.2f}，当前 ¥{balance:.2f}），请先充值",
            )

        order = _record_paid_order(
            account, product, quantity, subtotal, member_price, coupon, coupon_discount, total
        )
        _save_store(store)
        return {"msg": "下单成功", "order": order, "balance": account["balance"], "points": account["points"]}


@router.post("/member/orders/{order_id}/cancel")
async def member_cancel_order(
    order_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """成员取消订单（POST /member/orders/{order_id}/cancel）。

    参数：
        order_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、order、balance 字段的字典。

    异常：
        HTTPException(404)：订单不存在。
        HTTPException(400)：该订单当前状态不可取消。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _lock:
        store = _load_store()
        account = _account(store, current_user.id)
        order = next((o for o in account.get("orders", []) if int(o["id"]) == order_id), None)
        if order is None:
            raise HTTPException(status_code=404, detail="订单不存在")
        if order.get("status") != "paid":
            raise HTTPException(status_code=400, detail="该订单当前状态不可取消")
        refund = float(order["total"])
        account["balance"] = round(float(account.get("balance", 0.0)) + refund, 2)
        earned = int(order.get("points_earned", 0))
        account["points"] = max(0, int(account.get("points", 0)) - earned)
        account["growth"] = max(0, int(account.get("growth", 0)) - int(refund))
        if order.get("coupon_id"):
            coupon = next((c for c in account["coupons"] if int(c["id"]) == int(order["coupon_id"])), None)
            if coupon is not None and coupon.get("status") == "used":
                coupon["status"] = "unused"
                coupon["used_order_id"] = None
        now = _now_text()
        order["status"] = "cancelled"
        order["status_text"] = "已取消"
        order["cancelled_at"] = now
        account["wallet_log"].insert(
            0,
            {"title": f"取消订单 #{order_id} 退款", "delta": refund, "balance": account["balance"], "time": now},
        )
        if earned > 0:
            account["points_log"].insert(
                0,
                {"title": f"取消订单 #{order_id} 扣回积分", "delta": -earned, "time": now},
            )
        _save_store(store)
        return {"msg": "订单已取消，款项已退回钱包", "order": order, "balance": account["balance"]}