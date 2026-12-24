"""用户认证数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import delete, select

from app.config.jwt_auth import (
    REFRESH_TOKEN_EXPIRE_DAYS,
    TokenData,
    create_access_token,
    create_refresh_token,
    hash_token,
    verify_token,
)
from app.db.models import AsyncSessionLocal, AuthSession, TokenBlacklist, User


def _naive_utc(value: datetime) -> datetime:
    """naiveutc。

    参数：
        value (datetime)：字段值。

    返回：
        datetime：`replace` 的返回结果。
    """
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


async def issue_token_pair(session, user: User, user_agent: Optional[str], ip_address: Optional[str]) -> dict:
    """问题令牌配对。

    参数：
        session：数据库会话对象。
        user (User)：当前用户对象。
        user_agent (Optional[str])：当前用户对象。
        ip_address (Optional[str])：IP地址。

    返回：
        dict：包含 access_token、refresh_token、token_type 字段的字典。

    异常：
        RuntimeError：刷新令牌签发失败。
        RuntimeError：运行环境或状态异常时抛出。
    """
    access = create_access_token(data={"sub": user.username}, token_version=user.token_version)
    refresh = create_refresh_token(data={"sub": user.username}, token_version=user.token_version)
    refresh_data = verify_token(refresh, expected_type="refresh")
    if refresh_data is None:
        raise RuntimeError("刷新令牌签发失败")
    session.add(
        AuthSession(
            username=user.username,
            refresh_jti=refresh_data.jti,
            refresh_token_hash=hash_token(refresh),
            expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
            user_agent=(user_agent or "")[:300] or None,
            ip_address=ip_address,
        )
    )
    await session.commit()
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer"}


async def rotate_refresh_token(refresh_token: str, user_agent: Optional[str], ip_address: Optional[str]) -> Optional[dict]:
    """轮换刷新令牌。

    参数：
        refresh_token (str)：刷新令牌。
        user_agent (Optional[str])：当前用户对象。
        ip_address (Optional[str])：IP地址。

    返回：
        Optional[dict]：轮换刷新令牌的结果。
    """
    token_data = verify_token(refresh_token, expected_type="refresh")
    if token_data is None or not token_data.jti:
        return None
    async with AsyncSessionLocal() as session:
        auth_session = await session.scalar(
            select(AuthSession).where(AuthSession.refresh_jti == token_data.jti)
        )
        if (
            auth_session is None
            or auth_session.refresh_token_hash != hash_token(refresh_token)
            or auth_session.revoked_at is not None
            or auth_session.expires_at <= datetime.now(timezone.utc).replace(tzinfo=None)
        ):
            return None
        user = await session.scalar(select(User).where(User.username == token_data.username))
        if user is None or user.token_version != token_data.token_version:
            return None
        await session.delete(auth_session)
        await session.flush()
        return await issue_token_pair(session, user, user_agent, ip_address)


async def revoke_refresh_token(refresh_token: Optional[str]) -> None:
    """撤销刷新令牌。

    参数：
        refresh_token (Optional[str])：刷新令牌。

    返回：
        无返回值。
    """
    if not refresh_token:
        return
    token_data = verify_token(refresh_token, expected_type="refresh")
    if token_data is None or not token_data.jti:
        return
    async with AsyncSessionLocal() as session:
        auth_session = await session.scalar(
            select(AuthSession).where(AuthSession.refresh_jti == token_data.jti)
        )
        if auth_session:
            auth_session.revoked_at = datetime.now()
            await session.commit()


async def blacklist_access_token(token_data: TokenData) -> None:
    """黑名单访问令牌。

    参数：
        token_data (TokenData)：请求数据。

    返回：
        无返回值。
    """
    if not token_data.jti:
        return
    expires_at = _naive_utc(token_data.expires_at) if token_data.expires_at else datetime.now() + timedelta(minutes=30)
    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(TokenBlacklist).where(TokenBlacklist.expires_at <= datetime.now(timezone.utc).replace(tzinfo=None))
        )
        existing = await session.get(TokenBlacklist, hash_token(token_data.jti))
        if existing is None:
            session.add(TokenBlacklist(jti_hash=hash_token(token_data.jti), expires_at=expires_at))
            await session.commit()


async def is_access_token_revoked(session, token_data: TokenData) -> bool:
    """判断是否访问令牌已撤销。

    参数：
        session：数据库会话对象。
        token_data (TokenData)：请求数据。

    返回：
        bool：固定返回的布尔结果。
    """
    if not token_data.jti:
        return False
    return await session.get(TokenBlacklist, hash_token(token_data.jti)) is not None


async def invalidate_user_tokens(session, user: User) -> None:
    """使失效用户令牌。

    参数：
        session：数据库会话对象。
        user (User)：当前用户对象。

    返回：
        无返回值。
    """
    user.token_version += 1
    await session.execute(delete(AuthSession).where(AuthSession.username == user.username))
    await session.commit()
