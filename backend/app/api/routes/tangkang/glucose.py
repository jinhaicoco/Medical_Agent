"""糖康模式（tangkang schema）血糖管理接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /glucose/add：新增糖康血糖
- GET /glucose/list：列出糖康血糖
- GET /glucose/trend：糖康血糖趋势
- GET /glucose/stats：糖康血糖统计
- PUT /glucose/update/{record_id}：更新糖康血糖
- DELETE /glucose/delete/{record_id}：删除糖康血糖

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.schemas import TkGlucoseAdd, TkGlucoseUpdate
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.db import tangkang


router = APIRouter(tags=["TangKang 血糖"])

MEASURE_TYPE_NAME = {
    1: "空腹",
    2: "餐前",
    3: "餐后2小时",
    4: "睡前",
    5: "凌晨",
    6: "随机",
}
STATUS_NAME = {
    0: "未判定",
    1: "偏低",
    2: "正常",
    3: "偏高",
    4: "严重偏高",
}
SOURCE_NAME = {1: "手动", 2: "设备", 3: "医院导入"}


@router.post("/glucose/add")
async def add_tangkang_glucose(
    item: TkGlucoseAdd,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """新增糖康血糖（POST /glucose/add）。

    参数：
        item (TkGlucoseAdd)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、id、status、status_name 字段的字典。

    异常：
        HTTPException(400)：透传底层异常信息（exc）。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    try:
        record_id, status_value = await tangkang.call_procedure(
            "sp_record_glucose",
            (
                current_user.id,
                item.glucose_value,
                item.tk_measure_type(),
                item.meal_type,
                item.record_time,
                item.source,
                item.remark,
            ),
            ("@out_record_id", "@out_status"),
        )
    except tangkang.TangKangBusinessError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "msg": "血糖记录新增成功",
        "id": int(record_id) if record_id is not None else None,
        "status": int(status_value) if status_value is not None else 0,
        "status_name": STATUS_NAME.get(int(status_value or 0), "未判定"),
    }


@router.get("/glucose/list")
async def list_tangkang_glucose(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    page: int = Query(1, ge=1, le=10000),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出糖康血糖（GET /glucose/list）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：包含 items、data、total、page、page_size 字段的字典。

    异常：
        HTTPException(422)：start 不能晚于 end。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="start 不能晚于 end")
    conditions = ["user_id=%s", "is_deleted=0"]
    params: list = [current_user.id]
    if start:
        conditions.append("measure_at >= %s")
        params.append(datetime.combine(start, datetime.min.time()))
    if end:
        conditions.append("measure_at < %s")
        params.append(datetime.combine(end + timedelta(days=1), datetime.min.time()))
    where = " AND ".join(conditions)
    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM tk_glucose_record WHERE {where}",
        tuple(params),
    )
    offset = (page - 1) * page_size
    rows = await tangkang.fetch_all(
        f"""
        SELECT id, measure_value, measure_type, meal_type, measure_at,
               status, source, remark
          FROM tk_glucose_record
         WHERE {where}
         ORDER BY measure_at DESC, id DESC
         LIMIT %s OFFSET %s
        """,
        tuple(params) + (page_size, offset),
    )
    items = [
        {
            "id": int(row["id"]),
            "glucose_value": float(row["measure_value"]),
            "measure_type": int(row["measure_type"]),
            "measure_period": MEASURE_TYPE_NAME.get(int(row["measure_type"]), "未知"),
            "meal_type": int(row["meal_type"]),
            "record_time": row["measure_at"],
            "status": int(row["status"]),
            "status_name": STATUS_NAME.get(int(row["status"]), "未知"),
            "source": int(row["source"]),
            "source_name": SOURCE_NAME.get(int(row["source"]), "未知"),
            "remark": row["remark"],
        }
        for row in rows
    ]
    total = int(total_row["total"]) if total_row else 0
    return {
        "items": items,
        "data": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/glucose/trend")
async def tangkang_glucose_trend(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康血糖趋势（GET /glucose/trend）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    rows = await tangkang.fetch_all(
        """
        SELECT user_id, stat_date, measure_time_label, measure_value,
               measure_type, measure_type_name, meal_type_name,
               status, status_name, source
          FROM v_glucose_trend_7d
         WHERE user_id=%s
         ORDER BY stat_date, measure_time_label
        """,
        (current_user.id,),
    )
    return {"items": rows}


@router.get("/glucose/stats")
async def tangkang_glucose_stats(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    days: int = Query(7, ge=1, le=90),
):
    """糖康血糖统计（GET /glucose/stats）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        dict：包含 source、items 字段的字典。

    异常：
        HTTPException(422)：start 不能晚于 end。
        HTTPException(422)：血糖统计范围最多90天。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="start 不能晚于 end")
    if start is None and end is None and days <= 7:
        rows = await tangkang.fetch_all(
            """
            SELECT stat_date, record_count, avg_value, max_value, min_value,
                   fasting_avg, postprandial_avg, normal_rate,
                   high_count, low_count
              FROM v_glucose_week_summary
             WHERE user_id=%s
             ORDER BY stat_date
            """,
            (current_user.id,),
        )
        return {"source": "view", "items": rows}

    end_date = end or date.today()
    start_date = start or (end_date - timedelta(days=days - 1))
    if start_date > end_date or (end_date - start_date).days >= 90:
        raise HTTPException(status_code=422, detail="血糖统计范围最多90天")
    rows = await tangkang.fetch_all(
        """
        SELECT stat_date, record_count, avg_value, max_value, min_value,
               fasting_avg, postprandial_avg, normal_rate,
               high_count, low_count
          FROM tk_glucose_daily_stat
         WHERE user_id=%s AND stat_date >= %s AND stat_date <= %s
         ORDER BY stat_date
        """,
        (current_user.id, start_date, end_date),
    )
    return {"source": "tk_glucose_daily_stat", "items": rows}


@router.put("/glucose/update/{record_id}")
async def update_tangkang_glucose(
    record_id: int,
    item: TkGlucoseUpdate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康血糖（PUT /glucose/update/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        item (TkGlucoseUpdate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(422)：没有需要更新的字段。
        HTTPException(404)：记录不存在或无权更新。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    values = item.model_dump(exclude_unset=True)
    assignments = []
    params = []
    if values.get("glucose_value") is not None:
        assignments.append("measure_value=%s")
        params.append(values["glucose_value"])
    measure_type = item.tk_measure_type()
    if measure_type is not None:
        assignments.append("measure_type=%s")
        params.append(measure_type)
    if values.get("meal_type") is not None:
        assignments.append("meal_type=%s")
        params.append(values["meal_type"])
    if "remark" in values:
        assignments.append("remark=%s")
        params.append(values["remark"])
    if values.get("record_time") is not None:
        assignments.append("measure_at=%s")
        params.append(values["record_time"])
    if not assignments:
        raise HTTPException(status_code=422, detail="没有需要更新的字段")
    params.extend([record_id, current_user.id])
    affected = await tangkang.execute(
        "UPDATE tk_glucose_record SET "
        + ", ".join(assignments)
        + " WHERE id=%s AND user_id=%s AND is_deleted=0",
        tuple(params),
    )
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT id FROM tk_glucose_record WHERE id=%s AND user_id=%s AND is_deleted=0",
            (record_id, current_user.id),
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="记录不存在或无权更新")
    # status 与日统计由触发器维护，后端绝不写这两个字段。
    return {"msg": "血糖记录更新成功"}


@router.delete("/glucose/delete/{record_id}")
async def delete_tangkang_glucose(
    record_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """删除糖康血糖（DELETE /glucose/delete/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        "UPDATE tk_glucose_record SET is_deleted=1 WHERE id=%s AND user_id=%s AND is_deleted=0",
        (record_id, current_user.id),
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="记录不存在或无权删除")
    # 软删除触发器负责刷新 tk_glucose_daily_stat。
    return {"msg": "血糖记录已软删除"}
