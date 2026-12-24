"""糖康模式（tangkang schema）家庭与成员接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /family/bind：绑定糖康家庭
- GET /family/contact/list：列出糖康联系人
- POST /family/contact/add：新增糖康联系人
- PUT /family/contact/update/{contact_id}：更新糖康联系人
- DELETE /family/contact/delete/{contact_id}：删除糖康联系人
- POST /family/bind/create：创建邀请编码
- POST /family/bind/accept：接受邀请编码
- GET /family/bind/list：列出邀请绑定
- DELETE /family/bind/delete/{relation_id}：删除邀请绑定
- GET /family/bindings：列出糖康家庭绑定
- PUT /family/bind/{relation_id}/accept：接受糖康家庭绑定
- PUT /family/bind/{relation_id}/permission：更新糖康家庭权限
- DELETE /family/bind/{relation_id}：删除糖康家庭绑定
- GET /family/shared/{owner_id}/summary：共享家庭摘要

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
import json
import secrets
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request

from app.api.schemas.tangkang import TkFamilyBindCreate, TkFamilyPermissionUpdate
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.config.config import BACKEND_DIR
from app.db import tangkang


router = APIRouter(tags=["TangKang 亲友"])

PERMISSION_NAMES = {1: "血糖", 2: "用药", 4: "报告"}
_INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

# 旧版小程序的家属通讯录 / 邀请码不占用 TangKang 数据库结构（tk_app 账号无建表权限），
# 使用本地 JSON 文件持久化，重启后端后数据仍在。
_DATA_DIR = BACKEND_DIR / "data"
_CONTACT_FILE = _DATA_DIR / "family_contacts.json"
_INVITE_FILE = _DATA_DIR / "family_invites.json"
_store_lock = threading.RLock()


def _load_store(path: Path) -> dict:
    """加载存储。

    参数：
        path (Path)：路径。

    返回：
        dict：加载存储的结果。
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_store(path: Path, data: dict) -> None:
    """保存存储。

    参数：
        path (Path)：路径。
        data (dict)：请求数据。

    返回：
        无返回值。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _user_contacts(store: dict, user_id: int) -> list:
    """用户联系人。

    参数：
        store (dict)：存储。
        user_id (int)：用户 ID。

    返回：
        list：`setdefault` 的返回结果。
    """
    contacts = store.setdefault("contacts", {})
    return contacts.setdefault(str(user_id), [])


def _new_invite_code() -> str:
    """新的邀请编码。

    返回：
        str：`join` 的返回结果。
    """
    return "".join(secrets.choice(_INVITE_ALPHABET) for _ in range(8))


def _permission_names(value: int) -> list[str]:
    """权限名称。

    参数：
        value (int)：字段值。

    返回：
        list[str]：由推导式构造的列表。
    """
    return [name for bit, name in PERMISSION_NAMES.items() if value & bit]


def _relation_payload(row: dict, current_user_id: int) -> dict:
    """relation数据。

    参数：
        row (dict)：行。
        current_user_id (int)：当前登录用户。

    返回：
        dict：包含 id、role、elder_id、elder_name、relative_id、relative_name、relation、permission、permission_names、status 等 字段的字典。
    """
    return {
        "id": int(row["id"]),
        "role": "elder" if int(row["user_id"]) == current_user_id else "relative",
        "elder_id": int(row["user_id"]),
        "elder_name": row["elder_nickname"] or row["elder_username"],
        "relative_id": int(row["relative_user_id"]),
        "relative_name": row["relative_nickname"] or row["relative_username"],
        "relation": row["relation"],
        "permission": int(row["permission"]),
        "permission_names": _permission_names(int(row["permission"])),
        "status": int(row["status"]),
        "status_name": {0: "待确认", 1: "已绑定", 2: "已解除"}.get(int(row["status"]), "未知"),
        "invite_code": row["invite_code"],
        "created_at": row["created_at"],
        "accepted_at": row["accepted_at"],
    }


_RELATION_SELECT = """
SELECT fr.*,
       elder.username AS elder_username, elder.nickname AS elder_nickname,
       relative.username AS relative_username, relative.nickname AS relative_nickname
  FROM tk_family_relation fr
  JOIN tk_user elder ON elder.id = fr.user_id
  JOIN tk_user relative ON relative.id = fr.relative_user_id
"""


@router.post("/family/bind")
async def bind_tangkang_family(
    item: TkFamilyBindCreate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """绑定糖康家庭（POST /family/bind）。

    参数：
        item (TkFamilyBindCreate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_relation_payload` 的处理结果。

    异常：
        HTTPException(400)：透传底层异常信息（exc）。
        HTTPException(500)：亲友绑定未返回关系ID。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    try:
        values = await tangkang.call_procedure(
            "sp_bind_family",
            (current_user.id, item.relative_phone, item.relation),
            ("@out_relation_id",),
        )
    except tangkang.TangKangBusinessError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    relation_id = values[0] if values else None
    if relation_id is None:
        raise HTTPException(status_code=500, detail="亲友绑定未返回关系ID")
    row = await tangkang.fetch_one(
        _RELATION_SELECT + " WHERE fr.id=%s",
        (int(relation_id),),
    )
    return _relation_payload(row, current_user.id)


@router.get("/family/contact/list")
async def list_tangkang_contacts(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """列出糖康联系人（GET /family/contact/list）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 data 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _store_lock:
        store = _load_store(_CONTACT_FILE)
        rows = list(_user_contacts(store, current_user.id))
    return {"data": rows}


@router.post("/family/contact/add", status_code=201)
async def add_tangkang_contact(
    payload: dict = Body(...),
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """新增糖康联系人（POST /family/contact/add）。

    参数：
        payload (dict)：请求/令牌载荷字典。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、id 字段的字典。

    异常：
        HTTPException(422)：关系、姓名、手机号均不能为空。
        HTTPException(422)：请输入有效的11位手机号。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    relation = str(payload.get("relation") or "").strip()[:20]
    name = str(payload.get("name") or "").strip()[:50]
    phone = str(payload.get("phone") or "").strip()[:20]
    if not relation or not name or not phone:
        raise HTTPException(status_code=422, detail="关系、姓名、手机号均不能为空")
    if not (phone.isdigit() and len(phone) == 11):
        raise HTTPException(status_code=422, detail="请输入有效的11位手机号")
    with _store_lock:
        store = _load_store(_CONTACT_FILE)
        rows = _user_contacts(store, current_user.id)
        next_id = max([int(item.get("id", 0)) for item in rows] + [0]) + 1
        contact = {"id": next_id, "relation": relation, "name": name, "phone": phone}
        rows.append(contact)
        store["next_id"] = max(int(store.get("next_id", 0)), next_id) + 1
        _save_store(_CONTACT_FILE, store)
    return {"msg": "联系人新增成功", "id": contact["id"]}


@router.put("/family/contact/update/{contact_id}")
async def update_tangkang_contact(
    contact_id: int,
    payload: dict = Body(...),
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康联系人（PUT /family/contact/update/{contact_id}）。

    参数：
        contact_id (int)：记录 ID。
        payload (dict)：请求/令牌载荷字典。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：联系人不存在或无权更新。
        HTTPException(422)：关系、姓名、手机号均不能为空。
        HTTPException(422)：请输入有效的11位手机号。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _store_lock:
        store = _load_store(_CONTACT_FILE)
        rows = _user_contacts(store, current_user.id)
        target = next((item for item in rows if int(item.get("id", 0)) == contact_id), None)
        if target is None:
            raise HTTPException(status_code=404, detail="联系人不存在或无权更新")
        for key, limit in (("relation", 20), ("name", 50), ("phone", 20)):
            if payload.get(key) is not None:
                value = str(payload[key]).strip()[:limit]
                if not value:
                    raise HTTPException(status_code=422, detail="关系、姓名、手机号均不能为空")
                if key == "phone" and not (value.isdigit() and len(value) == 11):
                    raise HTTPException(status_code=422, detail="请输入有效的11位手机号")
                target[key] = value
        _save_store(_CONTACT_FILE, store)
    return {"msg": "联系人更新成功"}


@router.delete("/family/contact/delete/{contact_id}")
async def delete_tangkang_contact(
    contact_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """删除糖康联系人（DELETE /family/contact/delete/{contact_id}）。

    参数：
        contact_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：联系人不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _store_lock:
        store = _load_store(_CONTACT_FILE)
        rows = _user_contacts(store, current_user.id)
        remaining = [item for item in rows if int(item.get("id", 0)) != contact_id]
        if len(remaining) == len(rows):
            raise HTTPException(status_code=404, detail="联系人不存在或无权删除")
        rows[:] = remaining
        _save_store(_CONTACT_FILE, store)
    return {"msg": "联系人删除成功"}


@router.post("/family/bind/create")
async def create_invite_code(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """创建邀请编码（POST /family/bind/create）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 invite_code 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    with _store_lock:
        store = _load_store(_INVITE_FILE)
        invites = store.setdefault("invites", {})
        # 同一用户复用未使用的邀请码，避免产生大量无效码
        for code, info in invites.items():
            if int(info.get("owner_id", 0)) == current_user.id:
                return {"invite_code": code}
        code = _new_invite_code()
        while code in invites:
            code = _new_invite_code()
        invites[code] = {
            "owner_id": current_user.id,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        _save_store(_INVITE_FILE, store)
    return {"invite_code": code}


@router.post("/family/bind/accept")
async def accept_invite_code(
    payload: dict = Body(...),
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """接受邀请编码（POST /family/bind/accept）。

    参数：
        payload (dict)：请求/令牌载荷字典。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(422)：请输入邀请码。
        HTTPException(404)：邀请码不存在或已被使用。
        HTTPException(400)：不能绑定自己。
        HTTPException(409)：透传底层异常信息（exc）。
        HTTPException(500)：亲友绑定未返回关系ID。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    code = str(payload.get("invite_code") or "").strip().upper()
    if not code:
        raise HTTPException(status_code=422, detail="请输入邀请码")
    with _store_lock:
        store = _load_store(_INVITE_FILE)
        invites = store.setdefault("invites", {})
        info = invites.get(code)
        if info is None:
            raise HTTPException(status_code=404, detail="邀请码不存在或已被使用")
        owner_id = int(info.get("owner_id", 0))
        if owner_id == current_user.id:
            raise HTTPException(status_code=400, detail="不能绑定自己")
        try:
            values = await tangkang.call_procedure(
                "sp_bind_family",
                (owner_id, current_user.phone, "亲友"),
                ("@out_relation_id",),
            )
        except tangkang.TangKangBusinessError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        relation_id = values[0] if values else None
        if relation_id is None:
            raise HTTPException(status_code=500, detail="亲友绑定未返回关系ID")
        # 邀请码即表示同意绑定，直接置为已绑定
        await tangkang.execute(
            "UPDATE tk_family_relation SET status=1, accepted_at=NOW() WHERE id=%s AND status=0",
            (int(relation_id),),
        )
        invites.pop(code, None)
        _save_store(_INVITE_FILE, store)
    return {"msg": "绑定成功"}


@router.get("/family/bind/list")
async def list_invite_bindings(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """旧版小程序绑定列表：owners 为我邀请的亲友，families 为我关注的亲友。"""
    rows = await tangkang.fetch_all(
        _RELATION_SELECT
        + """
        WHERE (fr.user_id=%s OR fr.relative_user_id=%s)
          AND NOT (fr.user_id=fr.relative_user_id AND fr.status=0)
          AND fr.status<>2
        ORDER BY fr.id DESC LIMIT 200
        """,
        (current_user.id, current_user.id),
    )
    owners, families = [], []
    for row in rows:
        status_text = "accepted" if int(row["status"]) == 1 else "pending"
        permission = int(row["permission"])
        if int(row["user_id"]) == current_user.id and int(row["relative_user_id"]) != current_user.id:
            owners.append(
                {
                    "id": int(row["id"]),
                    "family_username": row["relative_nickname"] or row["relative_username"],
                    "invite_code": row["invite_code"],
                    "status": status_text,
                    "permissions": _permission_names(permission),
                }
            )
        if int(row["relative_user_id"]) == current_user.id and int(row["user_id"]) != current_user.id:
            families.append(
                {
                    "id": int(row["id"]),
                    "owner_id": int(row["user_id"]),
                    "owner_username": row["elder_nickname"] or row["elder_username"],
                    "owner_account": row["elder_username"],
                    "status": status_text,
                    "permissions": _permission_names(permission),
                }
            )
    return {"owners": owners, "families": families}


@router.delete("/family/bind/delete/{relation_id}")
async def delete_invite_binding(
    relation_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """删除邀请绑定（DELETE /family/bind/delete/{relation_id}）。

    参数：
        relation_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：亲友关系不存在或无权解除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        """
        UPDATE tk_family_relation SET status=2
         WHERE id=%s AND status<>2 AND (user_id=%s OR relative_user_id=%s)
        """,
        (relation_id, current_user.id, current_user.id),
    )
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT id FROM tk_family_relation WHERE id=%s AND (user_id=%s OR relative_user_id=%s)",
            (relation_id, current_user.id, current_user.id),
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="亲友关系不存在或无权解除")
    return {"msg": "亲友绑定已解除"}


@router.get("/family/bindings")
async def list_tangkang_family_bindings(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """列出糖康家庭绑定（GET /family/bindings）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 items、as_elder、as_relative 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    rows = await tangkang.fetch_all(
        _RELATION_SELECT
        + """
        WHERE (fr.user_id=%s OR fr.relative_user_id=%s)
          AND NOT (fr.user_id=fr.relative_user_id AND fr.status=0)
        ORDER BY fr.id DESC LIMIT 200
        """,
        (current_user.id, current_user.id),
    )
    return {
        "items": [_relation_payload(row, current_user.id) for row in rows],
        "as_elder": [
            _relation_payload(row, current_user.id)
            for row in rows
            if int(row["user_id"]) == current_user.id
        ],
        "as_relative": [
            _relation_payload(row, current_user.id)
            for row in rows
            if int(row["relative_user_id"]) == current_user.id
        ],
    }


@router.put("/family/bind/{relation_id}/accept")
async def accept_tangkang_family_binding(
    relation_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """接受糖康家庭绑定（PUT /family/bind/{relation_id}/accept）。

    参数：
        relation_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：待确认的亲友请求不存在或无权确认。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        """
        UPDATE tk_family_relation
           SET status=1, accepted_at=NOW()
         WHERE id=%s AND relative_user_id=%s AND status=0
        """,
        (relation_id, current_user.id),
    )
    if affected == 0:
        raise HTTPException(
            status_code=404,
            detail="待确认的亲友请求不存在或无权确认",
        )
    return {"msg": "亲友绑定已确认"}


@router.put("/family/bind/{relation_id}/permission")
async def update_tangkang_family_permission(
    relation_id: int,
    item: TkFamilyPermissionUpdate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康家庭权限（PUT /family/bind/{relation_id}/permission）。

    参数：
        relation_id (int)：记录 ID。
        item (TkFamilyPermissionUpdate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、permission、permission_names 字段的字典。

    异常：
        HTTPException(404)：已绑定的亲友关系不存在或只有被关注者可设置权限。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    owned = await tangkang.fetch_one(
        """
        SELECT id, permission FROM tk_family_relation
         WHERE id=%s AND user_id=%s AND status=1
        """,
        (relation_id, current_user.id),
    )
    if owned is None:
        raise HTTPException(
            status_code=404,
            detail="已绑定的亲友关系不存在或只有被关注者可设置权限",
        )
    if int(owned["permission"]) != item.permission:
        await tangkang.execute(
            "UPDATE tk_family_relation SET permission=%s WHERE id=%s AND user_id=%s AND status=1",
            (item.permission, relation_id, current_user.id),
        )
    return {
        "msg": "共享权限已更新",
        "permission": item.permission,
        "permission_names": _permission_names(item.permission),
    }


@router.delete("/family/bind/{relation_id}")
async def delete_tangkang_family_binding(
    relation_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """删除糖康家庭绑定（DELETE /family/bind/{relation_id}）。

    参数：
        relation_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：亲友关系不存在或无权解除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        """
        UPDATE tk_family_relation SET status=2
         WHERE id=%s AND status<>2 AND (user_id=%s OR relative_user_id=%s)
        """,
        (relation_id, current_user.id, current_user.id),
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="亲友关系不存在或无权解除")
    return {"msg": "亲友绑定已解除"}


async def _add_shared_glucose(
    result: dict,
    owner_id: int,
    owner_name: str,
    relation_id: int,
    start: date,
    end: date,
) -> None:
    """填充共享摘要中的血糖数据（同时写入旧版小程序展示字段）。"""
    latest = await tangkang.fetch_one(
        """
        SELECT measure_value, measure_at, status_name
          FROM v_family_glucose_latest
         WHERE relation_id=%s
        """,
        (relation_id,),
    )
    records = await tangkang.fetch_all(
        """
        SELECT measure_value, measure_type, meal_type, measure_at, status, remark
          FROM tk_glucose_record
         WHERE user_id=%s AND is_deleted=0 AND measure_at >= %s AND measure_at < %s
         ORDER BY measure_at DESC LIMIT 100
        """,
        (owner_id, start, end),
    )
    result["glucose"] = {"latest": latest, "records": records, "count": len(records)}
    result["owner"] = owner_name
    result["latest_glucose"] = (
        {"value": latest["measure_value"], "time": latest.get("measure_at")}
        if latest
        else {"value": None, "time": None}
    )
    values = [float(row["measure_value"]) for row in records if row.get("measure_value") is not None]
    result["avg_glucose"] = round(sum(values) / len(values), 1) if values else None
    result["glucose_count"] = len(records)
    sport_sum = await tangkang.fetch_one(
        """
        SELECT COALESCE(SUM(calorie), 0) AS total_calories
          FROM tk_exercise_record
         WHERE user_id=%s AND start_at >= %s AND start_at < %s
        """,
        (owner_id, start, end),
    )
    result["total_calories"] = round(float(sport_sum["total_calories"] or 0), 1) if sport_sum else 0


async def _add_shared_medication(result: dict, owner_id: int) -> None:
    """填充共享摘要中的用药依从性与今日待服药数量。"""
    adherence = await tangkang.fetch_one(
        "SELECT * FROM v_medication_adherence_30d WHERE user_id=%s",
        (owner_id,),
    )
    today = await tangkang.fetch_one(
        "SELECT today_pending_medication FROM v_user_overview WHERE user_id=%s",
        (owner_id,),
    )
    result["medication"] = {
        "adherence_30d": adherence,
        "today_pending": int(today["today_pending_medication"]) if today else 0,
    }
    result["medicine_adherence"] = (
        round(float(adherence["adherence_rate"]), 1)
        if adherence and adherence.get("adherence_rate") is not None
        else 0
    )


async def _add_shared_reports(result: dict, owner_id: int) -> None:
    """填充共享摘要中的最新健康报告列表。"""
    result["reports"] = await tangkang.fetch_all(
        """
        SELECT id, report_type, period_start, period_end, health_score,
               suggestion, generated_at, status
          FROM v_latest_health_report
         WHERE user_id=%s ORDER BY report_type
        """,
        (owner_id,),
    )


async def _log_shared_access(
    request: Request,
    current_user: TkUserContext,
    started: datetime,
    owner_id: int,
    days: int,
    permission: int,
) -> None:
    """共享访问审计：写入操作日志，不记录共享健康数据正文。"""
    await tangkang.execute(
        """
        INSERT INTO tk_operation_log
            (user_id, module, action, request_uri, request_param, ip, cost_ms, result_code)
        VALUES (%s, 'family', 'view_shared_health', %s, %s, %s, %s, 200)
        """,
        (
            current_user.id,
            str(request.url.path)[:200],
            f'{{"ownerId": {owner_id}, "days": {days}, "permission": {permission}}}',
            (request.client.host if request.client else None),
            int((datetime.now() - started).total_seconds() * 1000),
        ),
    )


@router.get("/family/shared/{owner_id}/summary")
async def shared_family_summary(
    owner_id: int,
    request: Request,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    days: int = Query(7, ge=1, le=90),
):
    """共享家庭摘要（GET /family/shared/{owner_id}/summary）。

    参数：
        owner_id (int)：记录 ID。
        request (Request)：当前 HTTP 请求对象。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        结果：处理后的 result（共享家庭摘要（GET /family/shared/{owner_id}/summary） 的结果）。

    异常：
        HTTPException(403)：未绑定或无权查看。
        HTTPException(403)：被关注者尚未授权任何共享数据。
        HTTPException(404)：被关注用户不存在或已停用。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    relation = await tangkang.fetch_one(
        """
        SELECT * FROM tk_family_relation
         WHERE user_id=%s AND relative_user_id=%s AND status=1
        """,
        (owner_id, current_user.id),
    )
    if relation is None:
        raise HTTPException(status_code=403, detail="未绑定或无权查看")
    permission = int(relation["permission"])
    if permission == 0:
        raise HTTPException(status_code=403, detail="被关注者尚未授权任何共享数据")

    started = datetime.now()
    end = date.today() + timedelta(days=1)
    start = end - timedelta(days=days)
    overview = await tangkang.fetch_one(
        """
        SELECT user_id, nickname, age, gender, bmi, bmi_level,
               diabetes_type_name, target_glucose_min, target_glucose_max
          FROM v_user_overview WHERE user_id=%s
        """,
        (owner_id,),
    )
    if overview is None:
        raise HTTPException(status_code=404, detail="被关注用户不存在或已停用")
    result = {
        "owner_id": owner_id,
        "owner_name": overview["nickname"],
        "age": overview["age"],
        "gender_name": {0: "未知", 1: "男", 2: "女"}.get(int(overview["gender"] or 0), "未知"),
        "diabetes_type_name": overview["diabetes_type_name"],
        "permission": permission,
        "permission_names": _permission_names(permission),
        "days": days,
        "disclaimer": "共享数据仅供健康管理参考，不构成诊断或治疗建议。",
    }

    if permission & 1:
        await _add_shared_glucose(result, owner_id, overview["nickname"], int(relation["id"]), start, end)
    if permission & 2:
        await _add_shared_medication(result, owner_id)
    if permission & 4:
        await _add_shared_reports(result, owner_id)

    await _log_shared_access(request, current_user, started, owner_id, days, permission)
    return result
