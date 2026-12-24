"""糖康模式（tangkang schema）用户设置接口路由模块（FastAPI APIRouter）。

包含以下接口：
- GET /user/settings：获取糖康设置
- PUT /user/settings：更新糖康设置
- POST /health/goals：创建糖康健康目标
- GET /health/goals：列出糖康健康目标
- PUT /health/goals/{goal_id}：更新糖康健康目标
- DELETE /health/goals/{goal_id}：删除糖康健康目标

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.schemas import TkHealthGoalCreate, TkHealthGoalUpdate, TkUserSettingUpdate
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.db import tangkang


router = APIRouter(tags=["TangKang 设置与健康目标"])

GOAL_TYPE_NAME = {
    1: "血糖",
    2: "体重",
    3: "步数",
    4: "饮食热量",
    5: "用药依从",
}
GOAL_STATUS_NAME = {0: "已停用", 1: "进行中", 2: "已完成"}


def _setting_payload(row: dict) -> dict:
    """设置数据。

    参数：
        row (dict)：行。

    返回：
        dict：包含 big_font_mode、simple_mode、voice_broadcast、glucose_unit、glucose_unit_name、notify_glucose、notify_medication、notify_report、privacy_share、theme_color 等 字段的字典。
    """
    return {
        "big_font_mode": bool(int(row["big_font_mode"])),
        "simple_mode": bool(int(row["simple_mode"])),
        "voice_broadcast": bool(int(row["voice_broadcast"])),
        "glucose_unit": int(row["glucose_unit"]),
        "glucose_unit_name": "mmol/L" if int(row["glucose_unit"]) == 1 else "mg/dL",
        "notify_glucose": bool(int(row["notify_glucose"])),
        "notify_medication": bool(int(row["notify_medication"])),
        "notify_report": bool(int(row["notify_report"])),
        "privacy_share": bool(int(row["privacy_share"])),
        "theme_color": row["theme_color"],
        "updated_at": row["updated_at"],
    }


def _goal_payload(row: dict) -> dict:
    """目标数据。

    参数：
        row (dict)：行。

    返回：
        dict：包含 id、goal_type、goal_type_name、target_value、unit、start_date、end_date、status、status_name、remark 等 字段的字典。
    """
    return {
        "id": int(row["id"]),
        "goal_type": int(row["goal_type"]),
        "goal_type_name": GOAL_TYPE_NAME.get(int(row["goal_type"]), "未知"),
        "target_value": float(row["target_value"]),
        "unit": row["unit"],
        "start_date": row["start_date"],
        "end_date": row["end_date"],
        "status": int(row["status"]),
        "status_name": GOAL_STATUS_NAME.get(int(row["status"]), "未知"),
        "remark": row["remark"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


async def _owned_goal(goal_id: int, user_id: int) -> Optional[dict]:
    """已拥有目标。

    参数：
        goal_id (int)：记录 ID。
        user_id (int)：用户 ID。

    返回：
        Optional[dict]：已拥有目标的结果。
    """
    return await tangkang.fetch_one(
        "SELECT * FROM tk_health_goal WHERE id=%s AND user_id=%s",
        (goal_id, user_id),
    )


@router.get("/user/settings")
async def get_tangkang_settings(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """获取糖康设置（GET /user/settings）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_setting_payload` 的处理结果。

    异常：
        HTTPException(404)：用户偏好设置不存在。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    row = await tangkang.fetch_one(
        "SELECT * FROM tk_user_setting WHERE user_id=%s",
        (current_user.id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="用户偏好设置不存在")
    return _setting_payload(row)


@router.put("/user/settings")
async def update_tangkang_settings(
    item: TkUserSettingUpdate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康设置（PUT /user/settings）。

    参数：
        item (TkUserSettingUpdate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_setting_payload` 的处理结果。

    异常：
        HTTPException(422)：没有需要更新的字段。
        HTTPException(404)：用户偏好设置不存在。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    values = item.model_dump(exclude_unset=True)
    assignments = []
    params = []
    for key, value in values.items():
        if value is None and key != "theme_color":
            continue
        assignments.append(f"`{key}`=%s")
        params.append(value)
    if not assignments:
        raise HTTPException(status_code=422, detail="没有需要更新的字段")
    params.append(current_user.id)
    affected = await tangkang.execute(
        "UPDATE tk_user_setting SET "
        + ", ".join(assignments)
        + " WHERE user_id=%s",
        tuple(params),
    )
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT user_id FROM tk_user_setting WHERE user_id=%s",
            (current_user.id,),
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="用户偏好设置不存在")
    row = await tangkang.fetch_one(
        "SELECT * FROM tk_user_setting WHERE user_id=%s",
        (current_user.id,),
    )
    return _setting_payload(row)


@router.post("/health/goals", status_code=201)
async def create_tangkang_health_goal(
    item: TkHealthGoalCreate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """创建糖康健康目标（POST /health/goals）。

    参数：
        item (TkHealthGoalCreate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_goal_payload` 的处理结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    async with tangkang.connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO tk_health_goal
                    (user_id, goal_type, target_value, unit, start_date, end_date, status, remark)
                VALUES (%s, %s, %s, %s, %s, %s, 1, %s)
                """,
                (
                    current_user.id,
                    item.goal_type,
                    item.target_value,
                    item.unit,
                    item.start_date,
                    item.end_date,
                    item.remark,
                ),
            )
            goal_id = int(cursor.lastrowid)
    return _goal_payload(await _owned_goal(goal_id, current_user.id))


@router.get("/health/goals")
async def list_tangkang_health_goals(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    status: Optional[int] = Query(None, ge=0, le=2),
):
    """列出糖康健康目标（GET /health/goals）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        status (Optional[int])：状态值。

    返回：
        dict：包含 items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    conditions = ["user_id=%s"]
    params: list = [current_user.id]
    if status is not None:
        conditions.append("status=%s")
        params.append(status)
    rows = await tangkang.fetch_all(
        "SELECT * FROM tk_health_goal WHERE "
        + " AND ".join(conditions)
        + " ORDER BY status ASC, start_date DESC, id DESC LIMIT 500",
        tuple(params),
    )
    return {"items": [_goal_payload(row) for row in rows]}


@router.put("/health/goals/{goal_id}")
async def update_tangkang_health_goal(
    goal_id: int,
    item: TkHealthGoalUpdate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康健康目标（PUT /health/goals/{goal_id}）。

    参数：
        goal_id (int)：记录 ID。
        item (TkHealthGoalUpdate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_goal_payload` 的处理结果。

    异常：
        HTTPException(404)：健康目标不存在或无权修改。
        HTTPException(422)：结束日期不能早于开始日期。
        HTTPException(422)：没有需要更新的字段。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    existing = await _owned_goal(goal_id, current_user.id)
    if existing is None:
        raise HTTPException(status_code=404, detail="健康目标不存在或无权修改")
    values = item.model_dump(exclude_unset=True)
    start_date = values.get("start_date", existing["start_date"])
    end_date = values.get("end_date", existing["end_date"])
    if end_date and start_date and end_date < start_date:
        raise HTTPException(status_code=422, detail="结束日期不能早于开始日期")
    assignments = []
    params = []
    for key, value in values.items():
        if key in {"target_value", "unit", "start_date", "end_date", "status", "remark"}:
            assignments.append(f"`{key}`=%s")
            params.append(value)
    if not assignments:
        raise HTTPException(status_code=422, detail="没有需要更新的字段")
    params.extend([goal_id, current_user.id])
    await tangkang.execute(
        "UPDATE tk_health_goal SET "
        + ", ".join(assignments)
        + " WHERE id=%s AND user_id=%s",
        tuple(params),
    )
    return _goal_payload(await _owned_goal(goal_id, current_user.id))


@router.delete("/health/goals/{goal_id}")
async def delete_tangkang_health_goal(
    goal_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """删除糖康健康目标（DELETE /health/goals/{goal_id}）。

    参数：
        goal_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：健康目标不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        "DELETE FROM tk_health_goal WHERE id=%s AND user_id=%s",
        (goal_id, current_user.id),
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="健康目标不存在或无权删除")
    return {"msg": "健康目标已删除"}
