"""糖康模式（tangkang schema）登录认证接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /register：注册糖康用户
- POST /login：登录糖康用户
- POST /login/wechat：微信OpenID登录
- POST /login/wechat-phone：微信手机号登录
- POST /auth/logout：退出登录糖康用户
- POST /auth/refresh：刷新糖康令牌
- GET /auth/sessions：列出糖康会话
- DELETE /auth/sessions/{session_id}：撤销糖康会话
- GET /user/info：获取糖康个人资料
- PUT /user/info：更新糖康个人资料
- PUT /user/change-password：变更糖康密码

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
import asyncio
import hashlib
import secrets
from datetime import date, datetime, timedelta
from typing import Optional

import aiomysql
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.schemas import (
    ChangePassword,
    LogoutRequest,
    RefreshRequest,
    TkProfileUpdate,
    TkUserRegister,
    WechatLogin,
    WechatPhoneLogin,
)
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.config.config import settings
from app.config.jwt_auth import (
    REFRESH_TOKEN_EXPIRE_DAYS,
    create_access_token,
    create_refresh_token,
    get_password_hash,
    hash_token,
    verify_password,
    verify_token,
)
from app.config.rate_limit import RateLimitExceeded, login_rate_limiter
from app.db import tangkang
from app.services.wechat_client import WechatServiceError, code2session, get_phone_number


router = APIRouter(tags=["TangKang 账号"])


def _client_ip(request: Request) -> str:
    """客户端IP。

    参数：
        request (Request)：当前 HTTP 请求对象。

    返回：
        str：客户端IP的结果。
    """
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded[:45]
    return request.client.host if request.client else "unknown"


def _profile_payload(user: TkUserContext) -> dict:
    """个人资料数据。

    参数：
        user (TkUserContext)：当前用户对象。

    返回：
        dict：包含 id、username、phone、nickname、avatar_url、gender、birthday、age、height、weight 等 字段的字典。
    """
    age = None
    if user.birthday:
        today = date.today()
        age = today.year - user.birthday.year - (
            (today.month, today.day) < (user.birthday.month, user.birthday.day)
        )
    phone = user.phone or ""
    if phone.startswith("wx_"):
        # 微信一键登录自动创建的账号没有真实手机号，占位值不对外展示
        phone = ""
    return {
        "id": user.id,
        "username": user.username,
        "phone": phone,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url,
        "gender": {0: None, 1: 1, 2: 0}.get(user.gender),
        "birthday": user.birthday,
        "age": age,
        "height": user.height_cm,
        "weight": user.weight_kg,
        "bmi": (
            round(user.weight_kg / ((user.height_cm / 100) ** 2), 1)
            if user.weight_kg and user.height_cm
            else None
        ),
        "diabetes_type": user.diabetes_type,
        "diagnosed_at": user.diagnosed_at,
        "target_glucose_min": user.target_glucose_min,
        "target_glucose_max": user.target_glucose_max,
        "fasting_target_max": user.fasting_target_max,
        "postprandial_target_max": user.postprandial_target_max,
        "hospital": user.hospital,
        "doctor_name": user.doctor_name,
        "allergy_history": user.allergy_history,
        "medical_history": user.medical_history,
        "created_at": user.created_at,
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_tangkang_user(item: TkUserRegister):
    """注册糖康用户（POST /register）。

    参数：
        item (TkUserRegister)：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 msg、id、username 字段的字典。

    异常：
        HTTPException(409)：用户名或手机号已注册。
    """
    password_hash = await asyncio.to_thread(get_password_hash, item.password)
    try:
        user_id = await tangkang.insert_user(
            username=item.username,
            phone=item.phone,
            password_hash=password_hash,
            nickname=item.nickname or item.username,
            gender=item.gender,
            birthday=item.birthday,
            register_source=1,
        )
    except aiomysql.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="用户名或手机号已注册") from exc
    return {"msg": "注册成功", "id": user_id, "username": item.username}


def _password_fingerprint(password_hash: str) -> str:
    """密码指纹。

    参数：
        password_hash (str)：明文密码。

    返回：
        str：密码指纹的结果。
    """
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:20]


async def _issue_token_pair(user: dict, request: Request) -> dict:
    """问题令牌配对。

    参数：
        user (dict)：当前用户对象。
        request (Request)：当前 HTTP 请求对象。

    返回：
        dict：包含 access_token、refresh_token、token_type、expires_in、refresh_expires_in、session_id 字段的字典。

    异常：
        HTTPException(500)：刷新令牌签发失败。
    """
    fingerprint = _password_fingerprint(user["password_hash"])
    access_expire_minutes = min(settings.ACCESS_TOKEN_EXPIRE_MINUTES, 30)
    refresh_expire_days = min(settings.REFRESH_TOKEN_EXPIRE_DAYS, REFRESH_TOKEN_EXPIRE_DAYS)
    access_token = create_access_token(
        data={"sub": user["username"], "pwdv": fingerprint},
        expires_delta=timedelta(minutes=access_expire_minutes),
    )
    refresh_token = create_refresh_token(
        data={"sub": user["username"], "pwdv": fingerprint},
        expires_delta=timedelta(days=refresh_expire_days),
    )
    refresh_data = verify_token(refresh_token, expected_type="refresh")
    if refresh_data is None or not refresh_data.jti:
        raise HTTPException(status_code=500, detail="刷新令牌签发失败")
    session_id = await tangkang.create_auth_session(
        int(user["id"]),
        refresh_data.jti,
        hash_token(refresh_token),
        request.headers.get("user-agent"),
        _client_ip(request),
        datetime.now() + timedelta(days=refresh_expire_days),
    )
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": access_expire_minutes * 60,
        "refresh_expires_in": refresh_expire_days * 86400,
        "session_id": session_id,
    }


@router.post("/login")
async def login_tangkang_user(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    """登录糖康用户（POST /login）。

    参数：
        request (Request)：当前 HTTP 请求对象。
        form_data (OAuth2PasswordRequestForm)：请求数据。

    返回：
        dict：包含 username 字段的字典。

    异常：
        HTTPException(429)：尝试次数过多，请稍后再试。
        HTTPException(401)：用户名或密码错误。
    """
    keys = [
        f"ip:{_client_ip(request)}",
        f"account:{form_data.username.lower()[:80]}",
    ]
    for key in keys:
        try:
            await login_rate_limiter.check(key)
        except RateLimitExceeded as exc:
            raise HTTPException(
                status_code=429,
                detail="尝试次数过多，请稍后再试",
                headers={"Retry-After": str(exc.retry_after)},
            ) from exc

    user = await tangkang.get_user_by_login(form_data.username)
    valid = await asyncio.to_thread(
        verify_password,
        form_data.password,
        user["password_hash"] if user else "invalid",
    )
    if user is None or int(user.get("status") or 0) != 1 or not valid:
        for key in keys:
            await login_rate_limiter.record_failure(key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    for key in keys:
        await login_rate_limiter.clear(key)
    await tangkang.execute(
        "UPDATE tk_user SET last_login_at=NOW(), last_login_ip=%s WHERE id=%s AND status=1",
        (_client_ip(request), user["id"]),
    )
    tokens = await _issue_token_pair(user, request)
    return {**tokens, "username": user["username"]}


async def _create_wechat_user(openid: str, unionid: Optional[str] = None) -> dict:
    """Create a TangKang account bound to a WeChat openid on first one-tap login."""
    suffix = hashlib.sha256(openid.encode("utf-8")).hexdigest()[:12]
    username = f"wx_{suffix}"
    # tk_user.phone 为 NOT NULL + UNIQUE，用 wx_ 前缀占位，资料接口不会展示
    placeholder_phone = username
    nickname = "糖友_" + str(int(suffix[:8], 16) % 10000).zfill(4)
    password_hash = await asyncio.to_thread(
        get_password_hash, secrets.token_urlsafe(24)
    )
    try:
        user_id = await tangkang.insert_user(
            username=username,
            phone=placeholder_phone,
            password_hash=password_hash,
            nickname=nickname,
            gender=0,
            birthday=None,
            register_source=2,
        )
    except aiomysql.IntegrityError:
        # 并发请求可能已创建同一 openid 的账号
        existing = await tangkang.get_user_by_openid(openid)
        if existing is not None:
            return existing
        raise HTTPException(status_code=500, detail="微信账号创建失败，请重试")
    try:
        await tangkang.bind_wechat(user_id, openid, unionid)
    except ValueError as exc:
        existing = await tangkang.get_user_by_openid(openid)
        if existing is not None:
            return existing
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    user = await tangkang.get_user_by_username(username)
    if user is None:
        raise HTTPException(status_code=500, detail="微信账号创建失败，请重试")
    return user


@router.post("/login/wechat")
async def wechat_openid_login(item: WechatLogin, request: Request):
    """WeChat one-tap login using the wx.login code (no phone authorization).

    The first login with an unbound openid creates an account automatically;
    later logins reuse the bound account.
    """
    ip_key = f"ip:{_client_ip(request)}"
    try:
        await login_rate_limiter.check(ip_key)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail="尝试次数过多，请稍后再试",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    try:
        session_data = await code2session(item.code)
    except WechatServiceError as exc:
        await login_rate_limiter.record_failure(ip_key)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    openid = session_data["openid"]
    unionid = session_data.get("unionid")
    user = await tangkang.get_user_by_openid(openid)
    is_new = False
    if user is None:
        is_new = True
        user = await _create_wechat_user(openid, unionid)
    if int(user.get("status") or 0) != 1:
        raise HTTPException(status_code=403, detail="该账号不可用，请联系管理员")
    await login_rate_limiter.clear(ip_key)
    await tangkang.execute(
        "UPDATE tk_user SET last_login_at=NOW(), last_login_ip=%s WHERE id=%s AND status=1",
        (_client_ip(request), user["id"]),
    )
    tokens = await _issue_token_pair(user, request)
    return {
        **tokens,
        "username": user["username"],
        "login_mode": "openid",
        "is_new": is_new,
    }


@router.post("/login/wechat-phone")
async def wechat_phone_login(item: WechatPhoneLogin, request: Request):
    """One-tap WeChat login using the user's WeChat-authorized phone number.

    The phone is obtained server-side from a one-time code; no openid column is
    required. A new TangKang account is created if that phone is not registered.
    """
    ip_key = f"ip:{_client_ip(request)}"
    try:
        await login_rate_limiter.check(ip_key)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail="尝试次数过多，请稍后再试",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    try:
        phone = await get_phone_number(item.code)
    except WechatServiceError as exc:
        await login_rate_limiter.record_failure(ip_key)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = await tangkang.get_user_by_login(phone)
    is_new = False
    if user is None:
        is_new = True
        password_hash = await asyncio.to_thread(
            get_password_hash, secrets.token_urlsafe(24)
        )
        try:
            await tangkang.insert_user(
                username=phone,
                phone=phone,
                password_hash=password_hash,
                nickname="糖友_" + phone[-4:],
                gender=0,
                birthday=None,
                register_source=2,
            )
        except aiomysql.IntegrityError:
            # A concurrent request may have created the same phone account.
            pass
        user = await tangkang.get_user_by_login(phone)
    if user is None or int(user.get("status") or 0) != 1:
        raise HTTPException(status_code=403, detail="该账号不可用，请联系管理员")
    if item.wechat_code:
        try:
            wechat_session = await code2session(item.wechat_code)
        except WechatServiceError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        try:
            await tangkang.bind_wechat(
                int(user["id"]),
                wechat_session["openid"],
                wechat_session.get("unionid"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    await login_rate_limiter.clear(ip_key)
    await tangkang.execute(
        "UPDATE tk_user SET last_login_at=NOW(), last_login_ip=%s WHERE id=%s AND status=1",
        (_client_ip(request), user["id"]),
    )
    tokens = await _issue_token_pair(user, request)
    return {**tokens, "username": user["username"], "is_new": is_new}


@router.post("/auth/logout")
async def logout_tangkang_user(
    item: LogoutRequest = LogoutRequest(),
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """退出登录糖康用户（POST /auth/logout）。

    参数：
        item (LogoutRequest)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、revoked_refresh_sessions、access_token_note、username 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    revoked = 0
    if item.refresh_token:
        token_data = verify_token(item.refresh_token, expected_type="refresh")
        if token_data and token_data.jti and token_data.username == current_user.username:
            auth_session = await tangkang.get_auth_session(token_data.jti)
            if (
                auth_session is not None
                and auth_session["refresh_hash"] == hash_token(item.refresh_token)
                and await tangkang.revoke_auth_session(int(auth_session["id"]))
            ):
                revoked = 1
    return {
        "msg": "刷新会话已撤销；请同时清除客户端令牌",
        "revoked_refresh_sessions": revoked,
        "access_token_note": "access token 无状态，最长30分钟后过期",
        "username": current_user.username,
    }


@router.post("/auth/refresh")
async def refresh_tangkang_tokens(item: RefreshRequest, request: Request):
    """刷新糖康令牌（POST /auth/refresh）。

    参数：
        item (RefreshRequest)：已通过 Pydantic 校验的请求体。
        request (Request)：当前 HTTP 请求对象。

    返回：
        dict：包含 username 字段的字典。

    异常：
        HTTPException(401)：刷新令牌无效或已过期。
        HTTPException(401)：刷新令牌已失效，请重新登录。
        HTTPException(401)：账号不可用，请重新登录。
        HTTPException(401)：密码已修改，请重新登录。
        HTTPException(401)：刷新令牌已使用，请重新登录。
    """
    token_data = verify_token(item.refresh_token, expected_type="refresh")
    if token_data is None or not token_data.jti:
        raise HTTPException(status_code=401, detail="刷新令牌无效或已过期")
    auth_session = await tangkang.get_auth_session(token_data.jti)
    if (
        auth_session is None
        or auth_session["revoked_at"] is not None
        or auth_session["expires_at"] <= datetime.now()
        or auth_session["refresh_hash"] != hash_token(item.refresh_token)
    ):
        raise HTTPException(status_code=401, detail="刷新令牌已失效，请重新登录")
    user = await tangkang.get_user_by_username(token_data.username)
    if user is None or int(user.get("status") or 0) != 1:
        raise HTTPException(status_code=401, detail="账号不可用，请重新登录")
    if token_data.password_fingerprint != _password_fingerprint(user["password_hash"]):
        raise HTTPException(status_code=401, detail="密码已修改，请重新登录")
    # 原子撤销旧 refresh token；重放旧 token 会因 revoked_at 非空而失败。
    if not await tangkang.rotate_auth_session(
        int(auth_session["id"]), auth_session["refresh_hash"]
    ):
        raise HTTPException(status_code=401, detail="刷新令牌已使用，请重新登录")
    tokens = await _issue_token_pair(user, request)
    return {**tokens, "username": user["username"]}


@router.get("/auth/sessions")
async def list_tangkang_sessions(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """列出糖康会话（GET /auth/sessions）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return {"items": await tangkang.list_auth_sessions(current_user.id)}


@router.delete("/auth/sessions/{session_id}")
async def revoke_tangkang_session(
    session_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """撤销糖康会话（DELETE /auth/sessions/{session_id}）。

    参数：
        session_id (int)：数据库会话对象。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：会话不存在、已撤销或无权操作。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await tangkang.revoke_owned_auth_session(current_user.id, session_id):
        raise HTTPException(status_code=404, detail="会话不存在、已撤销或无权操作")
    return {"msg": "登录会话已撤销"}


@router.get("/user/info")
@router.get("/user/profile")
async def get_tangkang_profile(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """获取糖康个人资料（GET /user/info）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_profile_payload` 的处理结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return _profile_payload(current_user)


@router.put("/user/info")
@router.put("/user/profile")
async def update_tangkang_profile(
    item: TkProfileUpdate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康个人资料（PUT /user/info）。

    参数：
        item (TkProfileUpdate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_profile_payload` 的处理结果。

    异常：
        HTTPException(401)：账号状态异常，请重新登录。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    values = item.model_dump(exclude_unset=True)
    if "age" in values:
        age = values.pop("age")
        if age and age > 0 and "birthday" not in values:
            today = date.today()
            values["birthday"] = date(today.year - int(age), 1, 1)
    user_fields = {"nickname", "avatar_url", "gender", "birthday"}
    profile_fields = {
        "height_cm",
        "weight_kg",
        "diabetes_type",
        "diagnosed_at",
        "target_glucose_min",
        "target_glucose_max",
        "fasting_target_max",
        "postprandial_target_max",
        "hospital",
        "doctor_name",
        "allergy_history",
        "medical_history",
    }
    user_values = {key: value for key, value in values.items() if key in user_fields}
    profile_values = {key: value for key, value in values.items() if key in profile_fields}
    if user_values:
        assignments = ", ".join(f"`{key}`=%s" for key in user_values)
        await tangkang.execute(
            f"UPDATE tk_user SET {assignments} WHERE id=%s AND status=1",
            tuple(user_values.values()) + (current_user.id,),
        )
    if profile_values:
        assignments = ", ".join(f"`{key}`=%s" for key in profile_values)
        await tangkang.execute(
            f"UPDATE tk_user_profile SET {assignments} WHERE user_id=%s",
            tuple(profile_values.values()) + (current_user.id,),
        )
    row = await tangkang.get_user_by_username(current_user.username)
    if row is None:
        raise HTTPException(status_code=401, detail="账号状态异常，请重新登录")
    return _profile_payload(TkUserContext.from_row(row))


@router.put("/user/change-password")
async def change_tangkang_password(
    item: ChangePassword,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """变更糖康密码（PUT /user/change-password）。

    参数：
        item (ChangePassword)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、revoked_sessions 字段的字典。

    异常：
        HTTPException(400)：原密码错误。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await asyncio.to_thread(
        verify_password, item.old_password, current_user.password_hash
    ):
        raise HTTPException(status_code=400, detail="原密码错误")
    password_hash = await asyncio.to_thread(get_password_hash, item.new_password)
    await tangkang.execute(
        "UPDATE tk_user SET password_hash=%s WHERE id=%s AND status=1",
        (password_hash, current_user.id),
    )
    revoked = await tangkang.revoke_all_auth_sessions(current_user.id)
    return {
        "msg": "密码修改成功；所有 refresh 会话已撤销，旧 access token 也会因密码指纹不匹配而失效",
        "revoked_sessions": revoked,
    }
