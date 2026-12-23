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
    client_key = f"ip:{get_client_ip(request)}"
    return client_key, f"account:{username.strip().lower()[:80]}"


async def _check_login_rate(request: Request, username: str) -> tuple[str, str]:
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
    from app.config.jwt_auth import verify_token

    token_data = verify_token(credentials.credentials) if credentials else None
    if token_data:
        await blacklist_access_token(token_data)
    await revoke_refresh_token(item.refresh_token)
    return {"msg": "退出成功"}


@router.get("/auth/sessions")
async def active_session_count(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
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
