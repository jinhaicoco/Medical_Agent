"""登录认证接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /register：注册
- POST /login：登录
- POST /login/wechat：微信登录
- POST /auth/refresh：刷新令牌
- POST /auth/logout：退出登录
- GET /auth/sessions：活跃会话统计
"""
import asyncio
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.common import get_client_ip
from app.api.dependencies import get_current_user, get_db
from app.api.schemas import LogoutRequest, RefreshRequest, UserRegister, WechatLogin
from app.config.jwt_auth import get_password_hash, get_secret_key, verify_password
from app.config.rate_limit import RateLimitExceeded, login_rate_limiter
from app.db.models import Gender, User
from app.db.repositories.auth import (
    blacklist_access_token,
    issue_token_pair,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.services.wechat_client import WechatServiceError, code2session


router = APIRouter(tags=["认证"])


def _rate_keys(request: Request, username: str) -> tuple[str, str]:
    """速率键。

    参数：
        request (Request)：当前 HTTP 请求对象。
        username (str)：用户名。

    返回：
        tuple[str, str]：速率键的结果。
    """
    client_key = f"ip:{get_client_ip(request)}"
    return client_key, f"account:{username.strip().lower()[:80]}"


async def _check_login_rate(request: Request, username: str) -> tuple[str, str]:
    """校验登录速率。

    参数：
        request (Request)：当前 HTTP 请求对象。
        username (str)：用户名。

    返回：
        tuple[str, str]：变量 keys 的值。

    异常：
        HTTPException(429)：尝试次数过多，请稍后再试。
    """
    keys = _rate_keys(request, username)
    for key in keys:
        try:
            await login_rate_limiter.check(key)
        except RateLimitExceeded as exc:
            raise HTTPException(
                status_code=429,
                detail="尝试次数过多，请稍后再试",
                headers={"Retry-After": str(exc.retry_after)},
            ) from exc
    return keys


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(item: UserRegister, db: AsyncSession = Depends(get_db)):
    """注册（POST /register）。

    参数：
        item (UserRegister)：已通过 Pydantic 校验的请求体。
        db (AsyncSession)：数据库会话对象。

    返回：
        dict：包含 msg、username 字段的字典。

    异常：
        HTTPException(409)：用户名已存在。
    """
    existing = await db.scalar(select(User).where(User.username == item.username))
    if existing:
        raise HTTPException(status_code=409, detail="用户名已存在")
    user = User(
        username=item.username,
        hashed_password=await asyncio.to_thread(get_password_hash, item.password),
        age=item.age or 0,
        age_known=item.age is not None,
        gender=Gender(item.gender) if item.gender is not None else Gender.Unknown,
        gender_known=item.gender is not None,
        privacy_accepted_at=datetime.now() if item.privacy_accepted else None,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="用户名已存在") from exc
    await db.refresh(user)
    return {"msg": "注册成功", "username": user.username}


@router.post("/login")
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """登录（POST /login）。

    参数：
        request (Request)：当前 HTTP 请求对象。
        form_data (OAuth2PasswordRequestForm)：请求数据。
        db (AsyncSession)：数据库会话对象。

    返回：
        dict：包含 username 字段的字典。

    异常：
        HTTPException(401)：用户名或密码错误。
        HTTPException(503)：透传底层异常信息（exc）。
    """
    keys = await _check_login_rate(request, form_data.username)
    if len(form_data.username) > 100 or len(form_data.password.encode("utf-8")) > 72:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    user = await db.scalar(select(User).where(User.username == form_data.username))
    password_valid = await asyncio.to_thread(
        verify_password,
        form_data.password,
        user.hashed_password if user else "invalid",
    )
    if user is None or not password_valid:
        for key in keys:
            await login_rate_limiter.record_failure(key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        get_secret_key()
        tokens = await issue_token_pair(db, user, request.headers.get("user-agent"), get_client_ip(request))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    for key in keys:
        await login_rate_limiter.clear(key)
    return {**tokens, "username": user.username}


@router.post("/login/wechat")
async def wechat_login(item: WechatLogin, request: Request, db: AsyncSession = Depends(get_db)):
    """微信登录（POST /login/wechat）。

    参数：
        item (WechatLogin)：已通过 Pydantic 校验的请求体。
        request (Request)：当前 HTTP 请求对象。
        db (AsyncSession)：数据库会话对象。

    返回：
        dict：包含 username、is_new 字段的字典。

    异常：
        HTTPException(502)：透传底层异常信息（exc）。
        HTTPException(409)：微信账号注册冲突，请重试。
        HTTPException(503)：透传底层异常信息（exc）。
    """
    try:
        session_data = await code2session(item.code)
    except WechatServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    openid = session_data["openid"]
    user = await db.scalar(select(User).where(User.wx_openid == openid))
    is_new = False
    if user is None:
        is_new = True
        base_name = "wx_" + openid[-8:]
        username = base_name
        suffix = 1
        while await db.scalar(select(User).where(User.username == username)):
            username = base_name + str(suffix)
            suffix += 1
        user = User(
            username=username,
            hashed_password=await asyncio.to_thread(get_password_hash, secrets.token_urlsafe(24)),
            age=0,
            age_known=False,
            gender=Gender.Unknown,
            gender_known=False,
            wx_openid=openid,
        )
        db.add(user)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            user = await db.scalar(select(User).where(User.wx_openid == openid))
            if user is None:
                raise HTTPException(status_code=409, detail="微信账号注册冲突，请重试")
            is_new = False
    try:
        get_secret_key()
        tokens = await issue_token_pair(db, user, request.headers.get("user-agent"), get_client_ip(request))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {**tokens, "username": user.username, "is_new": is_new}


@router.post("/auth/refresh")
async def refresh_token(item: RefreshRequest, request: Request):
    """刷新令牌（POST /auth/refresh）。

    参数：
        item (RefreshRequest)：已通过 Pydantic 校验的请求体。
        request (Request)：当前 HTTP 请求对象。

    返回：
        结果：处理后的 tokens（刷新令牌（POST /auth/refresh） 的结果）。

    异常：
        HTTPException(401)：刷新令牌无效、已过期或已被撤销。
    """
    tokens = await rotate_refresh_token(item.refresh_token, request.headers.get("user-agent"), get_client_ip(request))
    if tokens is None:
        raise HTTPException(status_code=401, detail="刷新令牌无效、已过期或已被撤销")
    return tokens


@router.post("/auth/logout")
async def logout(
    request: Request,
    item: LogoutRequest = LogoutRequest(),
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False)),
):
    """退出登录（POST /auth/logout）。

    参数：
        request (Request)：当前 HTTP 请求对象。
        item (LogoutRequest)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        credentials (HTTPAuthorizationCredentials)：参数 credentials。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    from app.config.jwt_auth import verify_token

    token_data = verify_token(credentials.credentials) if credentials else None
    if token_data:
        await blacklist_access_token(token_data)
    await revoke_refresh_token(item.refresh_token)
    return {"msg": "退出成功"}


@router.get("/auth/sessions")
async def active_session_count(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """活跃会话统计（GET /auth/sessions）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        db (AsyncSession)：数据库会话对象。

    返回：
        dict：包含 active_sessions 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    from sqlalchemy import func
    from app.db.models import AuthSession

    count = await db.scalar(
        select(func.count()).select_from(AuthSession).where(
            AuthSession.username == current_user.username,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.utcnow(),
        )
    )
    return {"active_sessions": int(count or 0)}
