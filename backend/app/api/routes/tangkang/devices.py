"""糖康模式（tangkang schema）设备管理接口路由模块（FastAPI APIRouter）。

包含以下接口：
- GET /devices：列出糖康设备
- POST /devices：绑定糖康设备
- PUT /devices/{device_id}：更新糖康设备
- DELETE /devices/{device_id}：解绑糖康设备

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
import aiomysql
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.schemas import TkDeviceCreate, TkDeviceUpdate
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.db import tangkang


router = APIRouter(tags=["TangKang 设备"])

DEVICE_TYPE_NAME = {
    1: "血糖仪",
    2: "动态血糖仪",
    3: "体脂秤",
    4: "血压计",
    5: "手环",
}
DEVICE_STATUS_NAME = {1: "正常", 2: "离线", 3: "已解绑"}


def _device_payload(row: dict) -> dict:
    """设备数据。

    参数：
        row (dict)：行。

    返回：
        dict：包含 id、device_sn、device_name、device_type、device_type_name、brand、model、battery、status、status_name 等 字段的字典。
    """
    return {
        "id": int(row["id"]),
        "device_sn": row["device_sn"],
        "device_name": row["device_name"],
        "device_type": int(row["device_type"]),
        "device_type_name": DEVICE_TYPE_NAME.get(int(row["device_type"]), "未知"),
        "brand": row["brand"],
        "model": row["model"],
        "battery": row["battery"],
        "status": int(row["status"]),
        "status_name": DEVICE_STATUS_NAME.get(int(row["status"]), "未知"),
        "bind_at": row["bind_at"],
        "unbind_at": row["unbind_at"],
        "last_sync_at": row["last_sync_at"],
    }


@router.get("/devices")
async def list_tangkang_devices(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    include_unbound: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出糖康设备（GET /devices）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        include_unbound (bool)：参数 include_unbound。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：包含 items、total、page、page_size 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    conditions = ["user_id=%s"]
    params: list = [current_user.id]
    if not include_unbound:
        conditions.append("status<>3")
    where = " AND ".join(conditions)
    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM tk_user_device WHERE {where}",
        tuple(params),
    )
    rows = await tangkang.fetch_all(
        f"""
        SELECT * FROM tk_user_device WHERE {where}
         ORDER BY status, id DESC LIMIT %s OFFSET %s
        """,
        tuple(params) + (page_size, (page - 1) * page_size),
    )
    return {
        "items": [_device_payload(row) for row in rows],
        "total": int(total_row["total"]) if total_row else 0,
        "page": page,
        "page_size": page_size,
    }


@router.post("/devices", status_code=201)
async def bind_tangkang_device(
    item: TkDeviceCreate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """绑定糖康设备（POST /devices）。

    参数：
        item (TkDeviceCreate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_device_payload` 的处理结果。

    异常：
        HTTPException(409)：该设备序列号已绑定其他账号。
        HTTPException(409)：该设备已绑定。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    async with tangkang.connection() as conn:
        try:
            await conn.begin()
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(
                    "SELECT id, user_id, status FROM tk_user_device WHERE device_sn=%s FOR UPDATE",
                    (item.device_sn,),
                )
                existing = await cursor.fetchone()
                if existing is not None and int(existing["user_id"]) != current_user.id:
                    raise HTTPException(status_code=409, detail="该设备序列号已绑定其他账号")
                if existing is not None and int(existing["status"]) != 3:
                    raise HTTPException(status_code=409, detail="该设备已绑定")
                if existing is not None:
                    await cursor.execute(
                        """
                        UPDATE tk_user_device
                           SET device_name=%s, device_type=%s, brand=%s, model=%s,
                               status=1, bind_at=NOW(), unbind_at=NULL
                         WHERE id=%s AND user_id=%s
                        """,
                        (
                            item.device_name,
                            item.device_type,
                            item.brand,
                            item.model,
                            existing["id"],
                            current_user.id,
                        ),
                    )
                    device_id = int(existing["id"])
                else:
                    await cursor.execute(
                        """
                        INSERT INTO tk_user_device
                            (user_id, device_sn, device_name, device_type, brand, model, status)
                        VALUES (%s, %s, %s, %s, %s, %s, 1)
                        """,
                        (
                            current_user.id,
                            item.device_sn,
                            item.device_name,
                            item.device_type,
                            item.brand,
                            item.model,
                        ),
                    )
                    device_id = int(cursor.lastrowid)
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise
    row = await tangkang.fetch_one(
        "SELECT * FROM tk_user_device WHERE id=%s AND user_id=%s",
        (device_id, current_user.id),
    )
    return _device_payload(row)


@router.put("/devices/{device_id}")
async def update_tangkang_device(
    device_id: int,
    item: TkDeviceUpdate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康设备（PUT /devices/{device_id}）。

    参数：
        device_id (int)：记录 ID。
        item (TkDeviceUpdate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_device_payload` 的处理结果。

    异常：
        HTTPException(422)：没有需要更新的字段。
        HTTPException(404)：设备不存在或无权修改。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    values = item.model_dump(exclude_unset=True)
    assignments = []
    params = []
    for key, value in values.items():
        if key in {"device_name", "brand", "model"}:
            assignments.append(f"`{key}`=%s")
            params.append(value)
    if not assignments:
        raise HTTPException(status_code=422, detail="没有需要更新的字段")
    params.extend([device_id, current_user.id])
    affected = await tangkang.execute(
        "UPDATE tk_user_device SET "
        + ", ".join(assignments)
        + " WHERE id=%s AND user_id=%s AND status<>3",
        tuple(params),
    )
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT id FROM tk_user_device WHERE id=%s AND user_id=%s AND status<>3",
            (device_id, current_user.id),
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="设备不存在或无权修改")
    row = await tangkang.fetch_one(
        "SELECT * FROM tk_user_device WHERE id=%s AND user_id=%s",
        (device_id, current_user.id),
    )
    return _device_payload(row)


@router.delete("/devices/{device_id}")
async def unbind_tangkang_device(
    device_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """解绑糖康设备（DELETE /devices/{device_id}）。

    参数：
        device_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：设备不存在、已解绑或无权操作。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        """
        UPDATE tk_user_device SET status=3, unbind_at=NOW()
         WHERE id=%s AND user_id=%s AND status<>3
        """,
        (device_id, current_user.id),
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="设备不存在、已解绑或无权操作")
    return {"msg": "设备已解绑，历史设备数据保留"}
