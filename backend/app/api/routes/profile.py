"""个人资料接口路由模块（FastAPI APIRouter）。

包含以下接口：
- GET /user/info：获取用户信息
- PUT /user/info：更新个人资料
- PUT /user/change-password：变更密码
- POST /user/privacy-consent：接受privacy
- GET /user/export：导出健康数据
- POST /user/avatar：上传头像
- DELETE /user：删除账户
"""
import asyncio
import uuid
from contextlib import AsyncExitStack
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.checkpoint import persistent_agent
from app.api.common import get_client_ip, optional_date_range, user_payload
from app.api.dependencies import get_current_user, get_db
from app.api.schemas import ChangePassword, DeleteAccount, UpdateProfile
from app.config.config import settings
from app.config.jwt_auth import get_password_hash, verify_password
from app.db.models import (
    AuditLog,
    AuthSession,
    BloodGlucoseRecord,
    CareAppointment,
    ChatSession,
    DailySteps,
    DietRecord,
    DietTemplate,
    FamilyBinding,
    FamilyContact,
    Gender,
    HealthObservation,
    MedicineIntakeLog,
    MedicinePlan,
    MedicineRecord,
    MedicineStockLog,
    ReminderLog,
    ReminderSubscription,
    SportRecord,
    UserNotification,
    UserNotificationPreference,
    WearableDataPoint,
    WearableSyncState,
    User,
    UserChat,
)
from app.db.repositories.audit import write_audit
from app.db.repositories.auth import invalidate_user_tokens
from app.services.health_export import build_health_export
from app.services.wechat_client import WechatServiceError, code2session


router = APIRouter(tags=["用户资料"])


@router.get("/user/info")
async def get_user_info(current_user: User = Depends(get_current_user)):
    """获取用户信息（GET /user/info）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`user_payload` 的返回结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return user_payload(current_user)


@router.put("/user/info")
@router.put("/user/profile")
async def update_profile(
    item: UpdateProfile,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新个人资料（PUT /user/info）。

    参数：
        item (UpdateProfile)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        db (AsyncSession)：数据库会话对象。

    返回：
        结果：`user_payload` 的返回结果。

    异常：
        HTTPException(422)：血糖目标下限必须小于上限。
        HTTPException(409)：手机号已被其他账号使用。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    values = item.model_dump(exclude_unset=True)
    if "age" in values:
        current_user.age_known = values["age"] is not None
        current_user.age = values["age"] or 0
    if "gender" in values:
        current_user.gender_known = values["gender"] is not None
        current_user.gender = Gender(values["gender"]) if values["gender"] is not None else Gender.Unknown
    target_min = values.get("target_glucose_min", current_user.target_glucose_min)
    target_max = values.get("target_glucose_max", current_user.target_glucose_max)
    if target_min >= target_max:
        raise HTTPException(status_code=422, detail="血糖目标下限必须小于上限")
    for key, value in values.items():
        if key not in {"age", "gender"}:
            setattr(current_user, key, value)
    current_user.updated_at = datetime.now()
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="手机号已被其他账号使用") from exc
    await db.refresh(current_user)
    return user_payload(current_user)


@router.put("/user/change-password")
async def change_password(
    item: ChangePassword,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """变更密码（PUT /user/change-password）。

    参数：
        item (ChangePassword)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        db (AsyncSession)：数据库会话对象。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(400)：原密码错误。
        HTTPException(400)：新密码不能与原密码相同。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await asyncio.to_thread(verify_password, item.old_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="原密码错误")
    if await asyncio.to_thread(verify_password, item.new_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="新密码不能与原密码相同")
    current_user.hashed_password = await asyncio.to_thread(get_password_hash, item.new_password)
    current_user.updated_at = datetime.now()
    await invalidate_user_tokens(db, current_user)
    return {"msg": "密码修改成功，所有设备需要重新登录"}


@router.post("/user/privacy-consent")
async def accept_privacy(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """接受privacy（POST /user/privacy-consent）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        db (AsyncSession)：数据库会话对象。

    返回：
        dict：包含 msg、privacy_accepted_at 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    current_user.privacy_accepted_at = datetime.now()
    current_user.updated_at = datetime.now()
    await db.commit()
    return {"msg": "已记录隐私政策同意时间", "privacy_accepted_at": current_user.privacy_accepted_at}


@router.get("/user/export")
async def export_health_data(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
):
    """导出健康数据（GET /user/export）。

    参数：
        request (Request)：当前 HTTP 请求对象。
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        db (AsyncSession)：数据库会话对象。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。

    返回：
        Response：直接返回给客户端的响应（如 CSV 文件流）。

    异常：
        HTTPException(413)：透传底层异常信息（exc）。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = optional_date_range(start, end, max_days=366)
    try:
        archive, row_count = await build_health_export(
            db,
            current_user.username,
            start_dt,
            end_dt,
        )
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    await write_audit(
        actor_username=current_user.username,
        action="export_health_data",
        resource_type="health_data",
        owner_username=current_user.username,
        ip_address=get_client_ip(request),
        detail={
            "start": start_dt.date().isoformat() if start_dt else None,
            "end": (end_dt.date() - timedelta(days=1)).isoformat() if end_dt else None,
            "rows": row_count,
        },
        session=db,
    )
    range_name = (
        f"{start_dt.date().strftime('%Y%m%d')}_{(end_dt.date() - timedelta(days=1)).strftime('%Y%m%d')}"
        if start_dt and end_dt
        else "all"
    )
    return Response(
        content=archive,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="health_records_{range_name}.zip"',
            "X-Export-Row-Count": str(row_count),
            "Cache-Control": "no-store",
        },
    )


@router.post("/user/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """上传头像（POST /user/avatar）。

    参数：
        file (UploadFile)：文件。
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        db (AsyncSession)：数据库会话对象。

    返回：
        dict：包含 avatar_url 字段的字典。

    异常：
        HTTPException(400)：图片内容为空。
        HTTPException(413)：图片大小不能超过5MB。
        HTTPException(415)：仅支持 JPEG、PNG、WebP 图片。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    content = await file.read(settings.MAX_IMAGE_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="图片内容为空")
    if len(content) > settings.MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="图片大小不能超过5MB")
    if content.startswith(b"\xff\xd8\xff"):
        extension = "jpg"
    elif content.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = "png"
    elif content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        extension = "webp"
    else:
        raise HTTPException(status_code=415, detail="仅支持 JPEG、PNG、WebP 图片")
    directory = Path(settings.UPLOAD_DIR) / "avatars"
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{current_user.id}_{uuid.uuid4().hex}.{extension}"
    path = directory / filename
    await asyncio.to_thread(path.write_bytes, content)
    current_user.avatar_url = f"/uploads/avatars/{filename}"
    current_user.updated_at = datetime.now()
    await db.commit()
    return {"avatar_url": current_user.avatar_url}


@router.delete("/user")
async def delete_account(
    item: DeleteAccount,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除账户（DELETE /user）。

    参数：
        item (DeleteAccount)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        db (AsyncSession)：数据库会话对象。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(400)：密码验证失败。
        HTTPException(502)：透传底层异常信息（exc）。
        HTTPException(403)：微信账号与当前登录账号不一致。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if item.password:
        if not await asyncio.to_thread(verify_password, item.password, current_user.hashed_password):
            raise HTTPException(status_code=400, detail="密码验证失败")
    else:
        try:
            session_data = await code2session(item.wechat_code)
        except WechatServiceError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if not current_user.wx_openid or session_data.get("openid") != current_user.wx_openid:
            raise HTTPException(status_code=403, detail="微信账号与当前登录账号不一致")
    username = current_user.username
    threads = sorted(
        (await db.execute(select(ChatSession.thread_id).where(ChatSession.username == username))).scalars().all()
    )
    models_by_username = [
        UserChat,
        BloodGlucoseRecord,
        DietRecord,
        DietTemplate,
        SportRecord,
        MedicineRecord,
        FamilyContact,
        MedicineIntakeLog,
        MedicineStockLog,
        UserNotification,
        UserNotificationPreference,
        WearableDataPoint,
        WearableSyncState,
        ReminderLog,
        ReminderSubscription,
        DailySteps,
        HealthObservation,
        CareAppointment,
        ChatSession,
        AuthSession,
    ]
    async with AsyncExitStack() as stack:
        # 所有会话锁覆盖 checkpoint 清理和数据库删除，避免并发聊天重新写入。
        for thread_id in threads:
            await stack.enter_async_context(persistent_agent.thread_lock(thread_id))
        for thread_id in threads:
            await persistent_agent.delete_thread(thread_id, acquire_lock=False)
        for model in models_by_username:
            await db.execute(delete(model).where(model.username == username))
        await db.execute(
            delete(AuditLog).where((AuditLog.actor_username == username) | (AuditLog.owner_username == username))
        )
        await db.execute(delete(MedicinePlan).where(MedicinePlan.username == username))
        await db.execute(
            delete(FamilyBinding).where(
                (FamilyBinding.owner_username == username) | (FamilyBinding.family_username == username)
            )
        )
        await db.delete(current_user)
        await db.commit()
    if current_user.avatar_url and current_user.avatar_url.startswith("/uploads/avatars/"):
        avatar_dir = (Path(settings.UPLOAD_DIR) / "avatars").resolve()
        path = (avatar_dir / Path(current_user.avatar_url).name).resolve()
        if path.parent == avatar_dir:
            await asyncio.to_thread(path.unlink, missing_ok=True)
    return {"msg": "账号及关联健康数据已删除"}
