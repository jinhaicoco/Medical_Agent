"""用药接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /medicine/plan：新增药品计划
- GET /medicine/plan：获取药品计划
- PUT /medicine/plan/{plan_id}：编辑药品计划
- DELETE /medicine/plan/{plan_id}：停止药品计划
- GET /medicine/today：药品今日
- POST /medicine/intake：新增摄入
- GET /medicine/adherence：药品依从性
- GET /medicine/stock：用药库存
- POST /medicine/plan/{plan_id}/stock：新增药品库存
- GET /medicine/plan/{plan_id}/stock/history：药品库存历史
- POST /medicine/subscribe：订阅提醒
- GET /medicine/reminders：提醒状态
"""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.common import parse_date_range
from app.api.dependencies import get_current_user
from app.config.config import settings
from app.api.schemas import (
    MedicineIntakeAdd,
    MedicinePlanAdd,
    MedicinePlanUpdate,
    MedicineStockRestock,
    ReminderSubscribe,
)
from app.db.models import User
from app.db.repositories.medicine_plan import (
    adherence_stats,
    create_plan,
    disable_plan,
    get_reminder_state,
    list_stock,
    list_plans,
    restock_plan,
    record_intake,
    save_subscription,
    today_schedule,
    stock_history,
    update_plan,
)


router = APIRouter(tags=["用药计划与提醒"])


@router.post("/medicine/plan", status_code=201)
async def add_medicine_plan(item: MedicinePlanAdd, current_user: User = Depends(get_current_user)):
    """新增药品计划（POST /medicine/plan）。

    参数：
        item (MedicinePlanAdd)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return await create_plan(current_user.username, item.plan_values())


@router.get("/medicine/plan")
async def get_medicine_plans(
    current_user: User = Depends(get_current_user),
    include_inactive: bool = Query(True),
):
    """获取药品计划（GET /medicine/plan）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        include_inactive (bool)：include未激活。

    返回：
        dict：包含 data 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return {"data": await list_plans(current_user.username, include_inactive)}


@router.put("/medicine/plan/{plan_id}")
async def edit_medicine_plan(plan_id: int, item: MedicinePlanUpdate, current_user: User = Depends(get_current_user)):
    """编辑药品计划（PUT /medicine/plan/{plan_id}）。

    参数：
        plan_id (int)：记录 ID。
        item (MedicinePlanUpdate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（编辑药品计划（PUT /medicine/plan/{plan_id}） 的结果）。

    异常：
        HTTPException(404)：用药计划不存在或无权操作。
        HTTPException(422)：透传底层异常信息（exc）。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    plans = await list_plans(current_user.username)
    existing = next((plan for plan in plans if plan["id"] == plan_id), None)
    if existing is None:
        raise HTTPException(status_code=404, detail="用药计划不存在或无权操作")
    changes = item.plan_values()
    merged = {
        "medicine_name": existing["medicine_name"],
        "dosage": existing["dosage"],
        "frequency": existing["frequency"],
        "times": existing["times"],
        "weekdays": existing["weekdays"],
        "start_date": existing["start_date"],
        "end_date": existing["end_date"],
        "is_active": existing["is_active"],
        "stock_quantity": existing["stock_quantity"],
        "stock_unit": existing["stock_unit"],
        "low_stock_threshold": existing["low_stock_threshold"],
        **changes,
    }
    try:
        validated = MedicinePlanAdd(**merged)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        result = await update_plan(current_user.username, plan_id, validated.plan_values())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="用药计划不存在或无权操作")
    return result


@router.delete("/medicine/plan/{plan_id}")
async def stop_medicine_plan(plan_id: int, current_user: User = Depends(get_current_user)):
    """停止药品计划（DELETE /medicine/plan/{plan_id}）。

    参数：
        plan_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：用药计划不存在或无权操作。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await disable_plan(current_user.username, plan_id):
        raise HTTPException(status_code=404, detail="用药计划不存在或无权操作")
    return {"msg": "用药计划已停用，历史服药记录保留"}


@router.get("/medicine/today")
async def medicine_today(current_user: User = Depends(get_current_user)):
    """药品今日（GET /medicine/today）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return await today_schedule(current_user.username)


@router.post("/medicine/intake")
async def add_intake(item: MedicineIntakeAdd, current_user: User = Depends(get_current_user)):
    """新增摄入（POST /medicine/intake）。

    参数：
        item (MedicineIntakeAdd)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（新增摄入（POST /medicine/intake） 的结果）。

    异常：
        HTTPException(422)：透传底层异常信息（exc）。
        HTTPException(404)：用药计划不存在或服药时间不属于该计划。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    try:
        result = await record_intake(
            current_user.username,
            item.plan_id,
            item.scheduled_time,
            item.taken_time,
            item.status,
            item.quantity_used,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="用药计划不存在或服药时间不属于该计划")
    return result


@router.get("/medicine/adherence")
async def medicine_adherence(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    days: int = Query(7, ge=1, le=90),
):
    """药品依从性（GET /medicine/adherence）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = parse_date_range(start, end, default_days=days, max_days=366)
    return await adherence_stats(current_user.username, start_dt, end_dt)


@router.get("/medicine/stock")
async def medication_stock(current_user: User = Depends(get_current_user)):
    """用药库存（GET /medicine/stock）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 items、low_stock_count、disclaimer 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    items = await list_stock(current_user.username)
    return {
        "items": items,
        "low_stock_count": sum(1 for item in items if item["is_low_stock"]),
        "disclaimer": "库存由用户记录，仅供提醒；请以实际药品数量和医生/药师指导为准。",
    }


@router.post("/medicine/plan/{plan_id}/stock")
async def add_medicine_stock(
    plan_id: int,
    item: MedicineStockRestock,
    current_user: User = Depends(get_current_user),
):
    """新增药品库存（POST /medicine/plan/{plan_id}/stock）。

    参数：
        plan_id (int)：记录 ID。
        item (MedicineStockRestock)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（新增药品库存（POST /medicine/plan/{plan_id}/stock） 的结果）。

    异常：
        HTTPException(422)：透传底层异常信息（exc）。
        HTTPException(404)：用药计划不存在或无权操作。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    try:
        result = await restock_plan(
            current_user.username,
            plan_id,
            item.quantity,
            item.unit,
            item.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="用药计划不存在或无权操作")
    return result


@router.get("/medicine/plan/{plan_id}/stock/history")
async def medicine_stock_history(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100),
):
    """药品库存历史（GET /medicine/plan/{plan_id}/stock/history）。

    参数：
        plan_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        limit (int)：数量上限。

    返回：
        dict：包含 items 字段的字典。

    异常：
        HTTPException(404)：用药计划不存在或无权访问。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    result = await stock_history(current_user.username, plan_id, limit)
    if result is None:
        raise HTTPException(status_code=404, detail="用药计划不存在或无权访问")
    return {"items": result}


@router.post("/medicine/subscribe")
async def subscribe_reminder(item: ReminderSubscribe, current_user: User = Depends(get_current_user)):
    """订阅提醒（POST /medicine/subscribe）。

    参数：
        item (ReminderSubscribe)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(503)：微信提醒模板未配置。
        HTTPException(422)：模板 ID 与服务端配置不一致。
        HTTPException(409)：请先绑定微信账号。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not settings.WECHAT_REMINDER_TEMPLATE_ID:
        raise HTTPException(status_code=503, detail="微信提醒模板未配置")
    if item.template_id != settings.WECHAT_REMINDER_TEMPLATE_ID:
        raise HTTPException(status_code=422, detail="模板 ID 与服务端配置不一致")
    if item.status == "active" and not current_user.wx_openid:
        raise HTTPException(status_code=409, detail="请先绑定微信账号")
    # 客户端只上报一次订阅授权结果，不允许自行申请多条发送额度。
    remaining_count = 1 if item.status == "active" else 0
    return await save_subscription(
        current_user.username,
        item.template_id,
        item.status,
        remaining_count,
    )


@router.get("/medicine/reminders")
async def reminder_state(
    current_user: User = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100),
):
    """提醒状态（GET /medicine/reminders）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        limit (int)：数量上限。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return await get_reminder_state(current_user.username, limit)
