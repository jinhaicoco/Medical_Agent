"""家庭与成员接口路由模块（FastAPI APIRouter）。

包含以下接口：
- GET /family/care/people：照护人
- POST /family/contact/add：新增联系人路由
- GET /family/contact/list：列出联系人路由
- PUT /family/contact/update/{contact_id}：更新联系人路由
- DELETE /family/contact/delete/{contact_id}：删除联系人路由
- POST /family/bind/create：创建绑定路由
- POST /family/bind/accept：接受绑定路由
- GET /family/bind/list：列出绑定路由
- PUT /family/bind/{binding_id}/permissions：更新绑定权限路由
- DELETE /family/bind/delete/{binding_id}：删除绑定路由
- GET /family/shared/{owner_username}/summary：共享摘要路由
- GET /family/care/{owner_username}/records/{kind}：共享记录路由
"""
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.api.common import get_client_ip, parse_date_range
from app.api.dependencies import get_current_user
from app.api.schemas import BindAccept, ContactAdd, ContactUpdate, FamilyPermissionUpdate
from app.db.models import (
    AsyncSessionLocal,
    FamilyBinding,
    HealthObservation,
    MedicineIntakeLog,
    MedicinePlan,
    MedicineRecord,
    User,
)
from app.db.repositories.common import PageResult, page_payload
from app.db.repositories.audit import write_audit
from app.db.repositories.diet import query_diet
from app.db.repositories.family import (
    accept_binding,
    add_contact,
    create_binding,
    delete_binding,
    delete_contact,
    get_binding_permissions,
    query_contacts,
    query_family_bindings,
    query_owner_bindings,
    update_binding_permissions,
    update_contact,
)
from app.db.repositories.glucose import query_glucose
from app.db.repositories.sport import query_sport
from app.db.repositories.stats import medicine_stats


router = APIRouter(tags=["亲友绑定与共享"])


@router.get("/family/care/people")
async def care_people(current_user: User = Depends(get_current_user)):
    """照护人（接口 GET /family/care/people）。

    功能说明：后端接口 GET /family/care/people 的处理函数，照护人并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 items 字段的响应字典。
    """
    owner_user = aliased(User)
    now = datetime.now()
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(FamilyBinding, owner_user)
                .join(owner_user, owner_user.username == FamilyBinding.owner_username)
                .where(
                    FamilyBinding.family_username == current_user.username,
                    FamilyBinding.status == "accepted",
                )
                .order_by(FamilyBinding.id.desc())
            )
        ).all()
    return {
        "items": [
            {
                "binding_id": binding.id,
                "owner_username": binding.owner_username,
                "display_name": owner.nickname or owner.username,
                "permissions": list(binding.permissions_json or []),
                "permission_expires_at": binding.permission_expires_at,
                "permission_expired": (
                    binding.permission_expires_at is not None
                    and binding.permission_expires_at <= now
                ),
                "can_view_health_data": bool(binding.permissions_json)
                and (
                    binding.permission_expires_at is None
                    or binding.permission_expires_at > now
                ),
            }
            for binding, owner in rows
        ]
    }


@router.post("/family/contact/add")
async def add_contact_route(item: ContactAdd, current_user: User = Depends(get_current_user)):
    """新增联系人路由（接口 POST /family/contact/add）。

    功能说明：后端接口 POST /family/contact/add 的处理函数，新增联系人路由并返回结果。

    参数：
        item（ContactAdd，Contact新增）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 msg、id 字段的响应字典。
    """
    contact_id = await add_contact(current_user.username, item.relation, item.name, item.phone)
    return {"msg": "联系人新增成功", "id": contact_id}


@router.get("/family/contact/list")
async def list_contact_route(current_user: User = Depends(get_current_user)):
    """列出联系人路由（接口 GET /family/contact/list）。

    功能说明：后端接口 GET /family/contact/list 的处理函数，列出联系人路由并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 data 字段的响应字典。
    """
    records = await query_contacts(current_user.username)
    return {
        "data": [
            {"id": item.id, "relation": item.relation, "name": item.name, "phone": item.phone}
            for item in records
        ]
    }


@router.put("/family/contact/update/{contact_id}")
async def update_contact_route(
    contact_id: int,
    item: ContactUpdate,
    current_user: User = Depends(get_current_user),
):
    """更新联系人路由（接口 PUT /family/contact/update/{contact_id}）。

    功能说明：后端接口 PUT /family/contact/update/{contact_id} 的处理函数，更新联系人路由并返回结果。

    参数：
        contact_id（int）：记录 ID。
        item（ContactUpdate，Contact更新）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    ok = await update_contact(
        current_user.username,
        contact_id,
        relation=item.relation,
        name=item.name,
        phone=item.phone,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="联系人不存在或无权更新")
    return {"msg": "联系人更新成功"}


@router.delete("/family/contact/delete/{contact_id}")
async def delete_contact_route(contact_id: int, current_user: User = Depends(get_current_user)):
    """删除联系人路由（接口 DELETE /family/contact/delete/{contact_id}）。

    功能说明：后端接口 DELETE /family/contact/delete/{contact_id} 的处理函数，删除联系人路由并返回结果。

    参数：
        contact_id（int）：记录 ID。
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    if not await delete_contact(current_user.username, contact_id):
        raise HTTPException(status_code=404, detail="联系人不存在或无权删除")
    return {"msg": "联系人删除成功"}


@router.post("/family/bind/create")
async def create_binding_route(current_user: User = Depends(get_current_user)):
    """创建绑定路由（接口 POST /family/bind/create）。

    功能说明：后端接口 POST /family/bind/create 的处理函数，创建绑定路由并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 invite_code 字段的响应字典。
    """
    return {"invite_code": await create_binding(current_user.username)}


@router.post("/family/bind/accept")
async def accept_binding_route(item: BindAccept, current_user: User = Depends(get_current_user)):
    """接受绑定路由（接口 POST /family/bind/accept）。

    功能说明：后端接口 POST /family/bind/accept 的处理函数，接受绑定路由并返回结果。

    参数：
        item（BindAccept）：单条数据对象。
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    result = await accept_binding(current_user.username, item.invite_code)
    messages = {
        "ok": (200, "绑定成功；等待被关注者授权共享数据"),
        "not_found": (404, "邀请码不存在"),
        "already_used": (400, "邀请码已被使用"),
        "self_bind": (400, "不能绑定自己"),
        "expired": (410, "邀请码已过期"),
        "already_bound": (409, "已绑定该亲友"),
    }
    status_code, message = messages[result]
    if status_code != 200:
        raise HTTPException(status_code=status_code, detail=message)
    return {"msg": message}


@router.get("/family/bind/list")
async def list_binding_route(current_user: User = Depends(get_current_user)):
    """列出绑定路由（接口 GET /family/bind/list）。

    功能说明：后端接口 GET /family/bind/list 的处理函数，列出绑定路由并返回结果。

    参数：
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 owners、families 字段的响应字典。
    """
    owners = await query_owner_bindings(current_user.username)
    families = await query_family_bindings(current_user.username)
    return {
        "owners": [
            {
                "id": item.id,
                "family_username": item.family_username,
                "invite_code": item.invite_code,
                "status": item.status,
                "expires_at": item.expires_at,
                "permissions": list(item.permissions_json or []),
                "permission_expires_at": item.permission_expires_at,
            }
            for item in owners
        ],
        "families": [
            {
                "id": item.id,
                "owner_username": item.owner_username,
                "status": item.status,
                "permissions": list(item.permissions_json or []),
                "permission_expires_at": item.permission_expires_at,
            }
            for item in families
        ],
    }


@router.put("/family/bind/{binding_id}/permissions")
async def update_binding_permissions_route(
    binding_id: int,
    item: FamilyPermissionUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """更新绑定权限路由（接口 PUT /family/bind/{binding_id}/permissions）。

    功能说明：后端接口 PUT /family/bind/{binding_id}/permissions 的处理函数，更新绑定权限路由并返回结果。

    参数：
        binding_id（int）：记录 ID。
        item（FamilyPermissionUpdate，家庭Permission更新）：单条数据对象。
        request（Request，请求）：请求对象。
        current_user（User，用户）：当前登录用户。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    expires_at = item.expires_at
    if item.permissions and expires_at is None:
        expires_at = datetime.now() + timedelta(days=90)
    updated = await update_binding_permissions(
        current_user.username,
        binding_id,
        item.permissions,
        expires_at,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="绑定不存在或只有被关注者可管理权限")
    await write_audit(
        actor_username=current_user.username,
        action="update_family_permissions",
        resource_type="family_binding",
        resource_id=binding_id,
        owner_username=current_user.username,
        ip_address=get_client_ip(request),
        detail={
            "family_username": updated["family_username"],
            "permissions": updated["permissions"],
            "expires_at": updated["expires_at"].isoformat() if updated["expires_at"] else None,
        },
    )
    return updated


@router.delete("/family/bind/delete/{binding_id}")
async def delete_binding_route(binding_id: int, current_user: User = Depends(get_current_user)):
    """删除绑定路由（接口 DELETE /family/bind/delete/{binding_id}）。

    功能说明：后端接口 DELETE /family/bind/delete/{binding_id} 的处理函数，删除绑定路由并返回结果。

    参数：
        binding_id（int）：记录 ID。
        current_user（User，用户）：当前登录用户。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    if not await delete_binding(current_user.username, binding_id):
        raise HTTPException(status_code=404, detail="绑定不存在或无权操作")
    return {"msg": "已解除绑定"}


@router.get("/family/shared/{owner_username}/summary")
@router.get("/family/care/{owner_username}/summary")
async def shared_summary_route(
    owner_username: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    days: int = Query(7, ge=1, le=90),
):
    """共享摘要路由（接口 GET /family/shared/{owner_username}/summary）。

    功能说明：后端接口 GET /family/shared/{owner_username}/summary 的处理函数，共享摘要路由并返回结果。

    参数：
        owner_username（str）：所有者用户名。
        request（Request，请求）：请求对象。
        current_user（User，用户）：当前登录用户。
        start（Optional[date]，date）：开始。
        end（Optional[date]，date）：结束。
        days（int）：天数。

    返回：
        返回处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    access = await get_binding_permissions(current_user.username, owner_username)
    if access is None:
        raise HTTPException(status_code=403, detail="未绑定或共享权限已过期")
    permissions = set(access["permissions"])
    if not permissions:
        raise HTTPException(status_code=403, detail="该绑定尚未获得健康数据查看授权")

    start_dt, end_dt = parse_date_range(start, end, default_days=days, max_days=90)
    await write_audit(
        actor_username=current_user.username,
        action="view_shared_health",
        resource_type="family_summary",
        resource_id=owner_username,
        owner_username=owner_username,
        ip_address=get_client_ip(request),
        detail={
            "start": start_dt.date().isoformat(),
            "end": (end_dt - timedelta(days=1)).date().isoformat(),
            "permissions": sorted(permissions),
        },
    )
    result = {
        "owner": owner_username,
        "start": start_dt,
        "end": end_dt,
        "permissions": sorted(permissions),
        "permission_expires_at": access["expires_at"],
    }

    if "glucose" in permissions:
        glucose = await query_glucose(owner_username, start_dt, end_dt, page=None)
        async with AsyncSessionLocal() as session:
            owner = await session.scalar(select(User).where(User.username == owner_username))
        target_min = owner.target_glucose_min if owner else 3.9
        target_max = owner.target_glucose_max if owner else 7.0
        values = [item.glucose_value for item in glucose]
        latest = glucose[0] if glucose else None
        result.update(
            {
                "latest_glucose": {
                    "value": latest.glucose_value,
                    "period": latest.measure_period,
                    "time": latest.record_time,
                } if latest else None,
                "avg_glucose": round(sum(values) / len(values), 1) if values else None,
                "glucose_count": len(values),
                "abnormal_glucose": [
                    {
                        "value": item.glucose_value,
                        "period": item.measure_period,
                        "time": item.record_time,
                    }
                    for item in glucose
                    if item.glucose_value < target_min or item.glucose_value > target_max
                ][:5],
            }
        )
    if "sport" in permissions:
        sport = await query_sport(owner_username, start_dt, end_dt, page=None)
        result.update(
            {
                "total_sport_calories": round(sum(item.calories or 0 for item in sport), 1),
                "sport_count": len(sport),
            }
        )
    if "diet" in permissions:
        diet = await query_diet(owner_username, start_dt, end_dt, page=None)
        result.update(
            {
                "diet_count": len(diet),
                "total_diet_calories": round(sum(item.calories or 0 for item in diet), 1),
                "total_diet_carbohydrate": round(sum(item.carbohydrate or 0 for item in diet), 1),
            }
        )
    if "medicine" in permissions:
        adherence = await medicine_stats(owner_username, start_dt, end_dt)
        result.update(
            {
                "medicine_adherence": adherence["adherence_rate"],
                "missed_medicine_count": adherence["missed_count"],
            }
        )
    if "observations" in permissions:
        async with AsyncSessionLocal() as session:
            observations = (
                await session.execute(
                    select(HealthObservation)
                    .where(
                        HealthObservation.username == owner_username,
                        HealthObservation.observed_at >= start_dt,
                        HealthObservation.observed_at < end_dt,
                    )
                    .order_by(HealthObservation.observed_at.desc())
                    .limit(20)
                )
            ).scalars().all()
        result["health_observations"] = [
            {
                "kind": item.kind,
                "value": item.value,
                "systolic": item.systolic,
                "diastolic": item.diastolic,
                "text": item.value_text,
                "unit": item.unit,
                "observed_at": item.observed_at,
            }
            for item in observations
        ]
    return result


@router.get("/family/care/{owner_username}/records/{kind}")
async def shared_records_route(
    owner_username: str,
    kind: Literal["glucose", "diet", "sport", "medicine", "observations"],
    request: Request,
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    page: int = Query(1, ge=1, le=1000),
    page_size: int = Query(20, ge=1, le=100),
):
    """共享记录路由（接口 GET /family/care/{owner_username}/records/{kind}）。

    功能说明：后端接口 GET /family/care/{owner_username}/records/{kind} 的处理函数，共享记录路由并返回结果。

    参数：
        owner_username（str）：所有者用户名。
        kind（Literal['glucose', 'diet', 'sport', 'medicine', 'observations']，Literalglucosedietsportmedicineobservations）：入参 kind。
        request（Request，请求）：请求对象。
        current_user（User，用户）：当前登录用户。
        start（Optional[date]，date）：开始。
        end（Optional[date]，date）：结束。
        page（int）：页码。
        page_size（int）：每页数量。

    返回：
        dict：包含 legacy_record_count、legacy_items、note 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    access = await get_binding_permissions(current_user.username, owner_username)
    if access is None:
        raise HTTPException(status_code=403, detail="未绑定或共享权限已过期")
    if kind not in set(access["permissions"]):
        raise HTTPException(status_code=403, detail="该绑定未授权查看此类健康数据")
    start_dt, end_dt = parse_date_range(start, end, default_days=30, max_days=90)
    await write_audit(
        actor_username=current_user.username,
        action="view_shared_records",
        resource_type=kind,
        resource_id=owner_username,
        owner_username=owner_username,
        ip_address=get_client_ip(request),
        detail={
            "start": start_dt.date().isoformat(),
            "end": (end_dt - timedelta(days=1)).date().isoformat(),
            "page": page,
            "page_size": page_size,
        },
    )

    if kind == "glucose":
        result = await query_glucose(owner_username, start_dt, end_dt, page, page_size)
        items = [
            {
                "id": item.id,
                "record_time": item.record_time,
                "glucose_value": item.glucose_value,
                "measure_period": item.measure_period,
                "source": item.source,
                "remark": item.remark,
            }
            for item in result.items
        ]
        return page_payload(PageResult(items, result.total, result.page, result.page_size))

    if kind == "diet":
        result = await query_diet(owner_username, start_dt, end_dt, page, page_size)
        items = [
            {
                "id": item.id,
                "meal_time": item.meal_time,
                "meal_type": item.meal_type,
                "food_content": item.food_content,
                "calories": item.calories,
                "carbohydrate": item.carbohydrate,
                "protein": item.protein,
                "fat": item.fat,
                "fiber": item.fiber,
                "sugar": item.sugar,
                "remark": item.remark,
            }
            for item in result.items
        ]
        return page_payload(PageResult(items, result.total, result.page, result.page_size))

    if kind == "sport":
        result = await query_sport(owner_username, start_dt, end_dt, page, page_size)
        items = [
            {
                "id": item.id,
                "sport_time": item.sport_time,
                "sport_type": item.sport_type,
                "duration": item.duration,
                "intensity": item.intensity,
                "calories": item.calories,
                "remark": item.remark,
            }
            for item in result.items
        ]
        return page_payload(PageResult(items, result.total, result.page, result.page_size))

    if kind == "observations":
        conditions = [
            HealthObservation.username == owner_username,
            HealthObservation.observed_at >= start_dt,
            HealthObservation.observed_at < end_dt,
        ]
        async with AsyncSessionLocal() as session:
            total = await session.scalar(
                select(func.count()).select_from(HealthObservation).where(*conditions)
            )
            result = await session.execute(
                select(HealthObservation)
                .where(*conditions)
                .order_by(HealthObservation.observed_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            items = [
                {
                    "id": item.id,
                    "kind": item.kind,
                    "value": item.value,
                    "systolic": item.systolic,
                    "diastolic": item.diastolic,
                    "text": item.value_text,
                    "unit": item.unit,
                    "observed_at": item.observed_at,
                    "remark": item.remark,
                }
                for item in result.scalars().all()
            ]
        return page_payload(PageResult(items, int(total or 0), page, page_size))

    async with AsyncSessionLocal() as session:
        conditions = [
            MedicineIntakeLog.username == owner_username,
            MedicineIntakeLog.scheduled_time >= start_dt,
            MedicineIntakeLog.scheduled_time < end_dt,
        ]
        count = await session.scalar(
            select(func.count()).select_from(MedicineIntakeLog).where(*conditions)
        )
        result = await session.execute(
            select(MedicineIntakeLog, MedicinePlan.medicine_name, MedicinePlan.dosage)
            .join(MedicinePlan, MedicinePlan.id == MedicineIntakeLog.plan_id)
            .where(*conditions)
            .order_by(MedicineIntakeLog.scheduled_time.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [
            {
                "id": log.id,
                "medicine_name": name,
                "dosage": dosage,
                "scheduled_time": log.scheduled_time,
                "taken_time": log.taken_time,
                "status": log.status,
                "quantity_used": log.quantity_used,
            }
            for log, name, dosage in result.all()
        ]
        legacy_count = await session.scalar(
            select(func.count()).select_from(MedicineRecord).where(
                MedicineRecord.username == owner_username,
                MedicineRecord.take_time >= start_dt,
                MedicineRecord.take_time < end_dt,
            )
        )
        legacy_result = await session.execute(
            select(MedicineRecord)
            .where(
                MedicineRecord.username == owner_username,
                MedicineRecord.take_time >= start_dt,
                MedicineRecord.take_time < end_dt,
            )
            .order_by(MedicineRecord.take_time.desc(), MedicineRecord.id.desc())
            .limit(page_size)
        )
        legacy_items = [
            {
                "id": item.id,
                "medicine_name": item.medicine_name,
                "dosage": item.dosage,
                "take_time": item.take_time,
                "is_taken": item.is_taken,
                "remark": item.remark,
                "source": "legacy_record",
            }
            for item in legacy_result.scalars().all()
        ]
    return {
        **page_payload(
            PageResult(items, int(count or 0), page, page_size)
        ),
        "legacy_record_count": int(legacy_count or 0),
        "legacy_items": legacy_items,
        "note": "legacy_record_count 是旧版用药记录数量；旧记录不等同于计划服药流水。",
    }
