"""糖康模式（tangkang schema）用药管理接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /medicine/plan：创建糖康用药
- GET /medicine/plan：列出糖康用药
- PUT /medicine/plan/{medication_id}：更新糖康用药
- DELETE /medicine/plan/{medication_id}：停止糖康用药
- POST /medicine/generate-logs：生成今日用药日志
- GET /medicine/today：糖康今日用药
- POST /medicine/intake/{log_id}：记录糖康摄入
- GET /medicine/list：列出糖康用药记录
- GET /medicine/adherence：糖康依从性
- GET /medicine/plan/{medication_id}/logs：糖康用药历史

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.schemas import TkMedicationCreate, TkMedicationIntake, TkMedicationUpdate
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.db import tangkang


router = APIRouter(tags=["TangKang 用药"])

STATUS_NAME = {0: "待服", 1: "已服", 2: "漏服", 3: "跳过"}


def _plan_payload(medication: dict, plans: list[dict]) -> dict:
    """计划数据。

    参数：
        medication (dict)：用药。
        plans (list[dict])：计划。

    返回：
        dict：包含 id、drug_name、specification、dosage、dosage_unit、frequency、take_route、before_meal、start_date、end_date 等 字段的字典。
    """
    return {
        "id": int(medication["id"]),
        "drug_name": medication["drug_name"],
        "specification": medication["specification"],
        "dosage": float(medication["dosage"]),
        "dosage_unit": medication["dosage_unit"],
        "frequency": int(medication["frequency"]),
        "take_route": int(medication["take_route"]),
        "before_meal": int(medication["before_meal"]),
        "start_date": medication["start_date"],
        "end_date": medication["end_date"],
        "stock_qty": medication["stock_qty"],
        "remark": medication["remark"],
        "status": int(medication["status"]),
        "status_name": "进行中" if int(medication["status"]) == 1 else "已停药",
        "plans": [
            {
                "id": int(plan["id"]),
                "remind_time": tangkang.time_text(plan["remind_time"]),
                "repeat_days": plan["repeat_days"],
                "status": int(plan["status"]),
            }
            for plan in plans
        ],
    }

@router.post("/medicine/plan", status_code=201)
async def create_tangkang_medication(
    item: TkMedicationCreate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """创建糖康用药（POST /medicine/plan）。

    参数：
        item (TkMedicationCreate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_plan_payload` 的处理结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    repeat_days = ",".join(str(day) for day in item.repeat_days)
    async with tangkang.connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO tk_medication
                    (user_id, drug_name, specification, dosage, dosage_unit, frequency,
                     take_route, before_meal, start_date, end_date, stock_qty, remark, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1)
                """,
                (
                    current_user.id,
                    item.drug_name,
                    item.specification,
                    item.dosage,
                    item.dosage_unit,
                    len(item.times),
                    item.take_route,
                    item.before_meal,
                    item.start_date,
                    item.end_date,
                    item.stock_qty,
                    item.remark,
                ),
            )
            medication_id = int(cursor.lastrowid)
            try:
                for remind_time in item.times:
                    await cursor.execute(
                        """
                        INSERT INTO tk_medication_plan
                            (medication_id, user_id, remind_time, repeat_days, status)
                        VALUES (%s, %s, %s, %s, 1)
                        """,
                        (medication_id, current_user.id, remind_time, repeat_days),
                    )
            except Exception:
                # 无外层事务：失败时补偿删除刚创建的计划，避免半成品数据。
                await cursor.execute(
                    "DELETE FROM tk_medication WHERE id=%s AND user_id=%s",
                    (medication_id, current_user.id),
                )
                raise
    medication = await tangkang.fetch_one(
        "SELECT * FROM tk_medication WHERE id=%s AND user_id=%s",
        (medication_id, current_user.id),
    )
    plans = await tangkang.fetch_all(
        "SELECT * FROM tk_medication_plan WHERE medication_id=%s ORDER BY remind_time",
        (medication_id,),
    )
    return _plan_payload(medication, plans)


@router.get("/medicine/plan")
async def list_tangkang_medications(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    include_stopped: bool = Query(True),
):
    """列出糖康用药（GET /medicine/plan）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        include_stopped (bool)：参数 include_stopped。

    返回：
        dict：包含 data 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    medication_condition = "" if include_stopped else " AND m.status=1"
    rows = await tangkang.fetch_all(
        f"""
        SELECT m.*, p.id AS plan_id, p.remind_time, p.repeat_days, p.status AS plan_status
          FROM tk_medication m
          LEFT JOIN tk_medication_plan p ON p.medication_id = m.id
         WHERE m.user_id=%s{medication_condition}
         ORDER BY m.status ASC, m.id DESC, p.remind_time
        """,
        (current_user.id,),
    )
    grouped: dict[int, tuple[dict, list[dict]]] = {}
    for row in rows:
        medication_id = int(row["id"])
        if medication_id not in grouped:
            grouped[medication_id] = (row, [])
        if row["plan_id"] is not None:
            grouped[medication_id][1].append(
                {
                    "id": row["plan_id"],
                    "remind_time": row["remind_time"],
                    "repeat_days": row["repeat_days"],
                    "status": row["plan_status"],
                }
            )
    return {"data": [_plan_payload(med, plans) for med, plans in grouped.values()]}


@router.put("/medicine/plan/{medication_id}")
async def update_tangkang_medication(
    medication_id: int,
    item: TkMedicationUpdate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康用药（PUT /medicine/plan/{medication_id}）。

    参数：
        medication_id (int)：记录 ID。
        item (TkMedicationUpdate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_plan_payload` 的处理结果。

    异常：
        HTTPException(422)：没有需要更新的字段。
        HTTPException(404)：用药方案不存在或无权修改。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    allowed = {
        "drug_name",
        "specification",
        "dosage",
        "dosage_unit",
        "take_route",
        "before_meal",
        "end_date",
        "stock_qty",
        "remark",
        "status",
    }
    values = item.model_dump(exclude_unset=True)
    times = values.pop("times", None)
    repeat_days = values.pop("repeat_days", None)
    assignments = []
    params = []
    for key, value in values.items():
        if key not in allowed:
            continue
        if value is None and key not in {"specification", "end_date", "stock_qty", "remark"}:
            continue
        assignments.append(f"`{key}`=%s")
        params.append(value)
    if not assignments and times is None and repeat_days is None:
        raise HTTPException(status_code=422, detail="没有需要更新的字段")
    if assignments:
        params.extend([medication_id, current_user.id])
        affected = await tangkang.execute(
            "UPDATE tk_medication SET "
            + ", ".join(assignments)
            + " WHERE id=%s AND user_id=%s",
            tuple(params),
        )
    else:
        affected = 0
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT id FROM tk_medication WHERE id=%s AND user_id=%s",
            (medication_id, current_user.id),
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="用药方案不存在或无权修改")
    if times is not None:
        await tangkang.sync_medication_plan_times(
            current_user.id,
            medication_id,
            times,
            repeat_days,
        )
    elif repeat_days is not None:
        await tangkang.execute(
            "UPDATE tk_medication_plan SET repeat_days=%s "
            "WHERE medication_id=%s AND user_id=%s",
            (",".join(str(day) for day in repeat_days), medication_id, current_user.id),
        )
    if values.get("status") == 2:
        await tangkang.execute(
            "UPDATE tk_medication_plan SET status=0 WHERE medication_id=%s AND user_id=%s",
            (medication_id, current_user.id),
        )
    medication = await tangkang.fetch_one(
        "SELECT * FROM tk_medication WHERE id=%s AND user_id=%s",
        (medication_id, current_user.id),
    )
    plans = await tangkang.fetch_all(
        "SELECT * FROM tk_medication_plan WHERE medication_id=%s ORDER BY remind_time",
        (medication_id,),
    )
    return _plan_payload(medication, plans)


@router.delete("/medicine/plan/{medication_id}")
async def stop_tangkang_medication(
    medication_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """停止糖康用药（DELETE /medicine/plan/{medication_id}）。

    参数：
        medication_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：用药方案不存在或无权操作。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        "UPDATE tk_medication SET status=2 WHERE id=%s AND user_id=%s AND status=1",
        (medication_id, current_user.id),
    )
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT id FROM tk_medication WHERE id=%s AND user_id=%s",
            (medication_id, current_user.id),
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="用药方案不存在或无权操作")
    await tangkang.execute(
        "UPDATE tk_medication_plan SET status=0 WHERE medication_id=%s AND user_id=%s",
        (medication_id, current_user.id),
    )
    return {"msg": "用药方案已停药，历史服药记录保留"}


@router.post("/medicine/generate-logs")
async def generate_today_medication_logs(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """生成今日用药日志（POST /medicine/generate-logs）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、total 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    await tangkang.call_procedure(
        "sp_generate_medication_logs",
        (current_user.id, date.today()),
    )
    count = await tangkang.fetch_one(
        "SELECT COUNT(*) AS total FROM tk_medication_log WHERE user_id=%s AND plan_date=%s",
        (current_user.id, date.today()),
    )
    return {"msg": "今日服药任务已生成", "total": int(count["total"]) if count else 0}


@router.get("/medicine/today")
async def tangkang_today_medication(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康今日用药（GET /medicine/today）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 date、items、pending、taken、missed、skipped 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    rows = await tangkang.fetch_all(
        """
        SELECT log_id, plan_id, drug_name, specification, dosage_unit, dosage,
               remind_time, status, status_name, taken_at, delay_minutes
          FROM v_today_medication
         WHERE user_id=%s
         ORDER BY remind_time
        """,
        (current_user.id,),
    )
    for row in rows:
        row["remind_time"] = tangkang.time_text(row["remind_time"])
    if rows:
        placeholders = ", ".join(["%s"] * len(rows))
        mapping_rows = await tangkang.fetch_all(
            f"SELECT id, medication_id FROM tk_medication_log "
            f"WHERE user_id=%s AND id IN ({placeholders})",
            (current_user.id, *[row["log_id"] for row in rows]),
        )
        medication_by_log = {int(item["id"]): int(item["medication_id"]) for item in mapping_rows}
        for row in rows:
            row["medication_id"] = medication_by_log.get(int(row["log_id"]))
    return {
        "date": date.today(),
        "items": rows,
        "pending": [row for row in rows if int(row["status"]) == 0],
        "taken": [row for row in rows if int(row["status"]) == 1],
        "missed": [row for row in rows if int(row["status"]) == 2],
        "skipped": [row for row in rows if int(row["status"]) == 3],
    }


@router.post("/medicine/intake/{log_id}")
async def record_tangkang_intake(
    log_id: int,
    item: TkMedicationIntake,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """记录糖康摄入（POST /medicine/intake/{log_id}）。

    参数：
        log_id (int)：记录 ID。
        item (TkMedicationIntake)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、id、status、status_name、taken_at、delay_minutes 字段的字典。

    异常：
        HTTPException(404)：服药任务不存在或无权操作。
        HTTPException(409)：该服药任务已处理，不能重复打卡。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    target_status = 1 if item.status == "taken" else 3
    taken_at = item.taken_at if item.status == "taken" else None
    affected = await tangkang.execute(
        """
        UPDATE tk_medication_log
           SET status=%s,
               taken_at=COALESCE(%s, CASE WHEN %s=1 THEN NOW() ELSE NULL END),
               remark=COALESCE(%s, remark)
         WHERE id=%s AND user_id=%s AND status=0
        """,
        (target_status, taken_at, target_status, item.remark, log_id, current_user.id),
    )
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT id, status FROM tk_medication_log WHERE id=%s AND user_id=%s",
            (log_id, current_user.id),
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="服药任务不存在或无权操作")
        raise HTTPException(status_code=409, detail="该服药任务已处理，不能重复打卡")
    row = await tangkang.fetch_one(
        "SELECT id, status, taken_at, delay_minutes FROM tk_medication_log WHERE id=%s",
        (log_id,),
    )
    return {
        "msg": "服药记录已更新",
        "id": row["id"],
        "status": int(row["status"]),
        "status_name": STATUS_NAME.get(int(row["status"]), "未知"),
        "taken_at": row["taken_at"],
        "delay_minutes": row["delay_minutes"],
    }


def _legacy_time_text(value) -> Optional[str]:
    """旧版时间文本。

    参数：
        value：字段值。

    返回：
        Optional[str]：`strftime` 的返回结果。
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)


@router.get("/medicine/list")
async def list_tangkang_medication_records(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """兼容旧版小程序的用药记录列表（字段与 records.py 中的 medicine_payload 对齐）。"""
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=422, detail="start 不能晚于 end")
    conditions = ["l.user_id=%s"]
    params: list = [current_user.id]
    if start is not None:
        conditions.append("l.plan_date >= %s")
        params.append(start)
    if end is not None:
        conditions.append("l.plan_date <= %s")
        params.append(end)
    where = " AND ".join(conditions)

    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM tk_medication_log l WHERE {where}",
        tuple(params),
    )
    total = int(total_row["total"]) if total_row else 0

    offset = (page - 1) * page_size
    rows = await tangkang.fetch_all(
        f"""
        SELECT l.id, l.status, l.plan_date, l.plan_time, l.taken_at, l.remark,
               m.drug_name, m.dosage, m.dosage_unit
          FROM tk_medication_log l
          JOIN tk_medication m ON m.id = l.medication_id AND m.user_id = l.user_id
         WHERE {where}
         ORDER BY l.plan_date DESC, l.plan_time DESC, l.id DESC
         LIMIT %s OFFSET %s
        """,
        tuple(params) + (page_size, offset),
    )

    items = []
    for row in rows:
        status = int(row["status"])
        plan_time = tangkang.time_text(row["plan_time"])
        take_time = _legacy_time_text(row["taken_at"])
        if take_time is None and row["plan_date"] is not None:
            take_time = f"{row['plan_date']} {plan_time or '00:00'}:00"
        dosage_value = row["dosage"]
        dosage_text = f"{float(dosage_value):g}" if dosage_value is not None else ""
        items.append(
            {
                "id": int(row["id"]),
                "medicine_name": row["drug_name"],
                "dosage": f"{dosage_text}{row['dosage_unit'] or ''}",
                "is_taken": status == 1,
                "status": status,
                "status_name": STATUS_NAME.get(status, "未知"),
                "take_time": take_time,
                "remark": row["remark"],
            }
        )
    return {
        "items": items,
        "data": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/medicine/adherence")
async def tangkang_adherence(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康依从性（GET /medicine/adherence）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 days、items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    row = await tangkang.fetch_one(
        "SELECT * FROM v_medication_adherence_30d WHERE user_id=%s",
        (current_user.id,),
    )
    return {
        "days": 30,
        "items": row or {
            "total_count": 0,
            "taken_count": 0,
            "missed_count": 0,
            "skipped_count": 0,
            "adherence_rate": None,
        },
    }


@router.get("/medicine/plan/{medication_id}/logs")
async def tangkang_medication_history(
    medication_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    days: int = Query(30, ge=1, le=366),
):
    """糖康用药历史（GET /medicine/plan/{medication_id}/logs）。

    参数：
        medication_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        dict：包含 items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start = date.today() - timedelta(days=days - 1)
    rows = await tangkang.fetch_all(
        """
        SELECT id, plan_date, plan_time, status, taken_at, delay_minutes, remark
          FROM tk_medication_log
         WHERE user_id=%s AND medication_id=%s AND plan_date >= %s
         ORDER BY plan_date DESC, plan_time DESC
         LIMIT 2000
        """,
        (current_user.id, medication_id, start),
    )
    return {
        "items": [
            {**row, "status_name": STATUS_NAME.get(int(row["status"]), "未知")}
            for row in rows
        ]
    }
