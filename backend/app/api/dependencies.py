"""FastAPI 依赖项模块：提供数据库会话、当前登录用户、管理员权限校验等依赖注入函数。
"""
import secrets

from fastapi import Depends, HTTPException, Header, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.config import settings
from app.config.jwt_auth import verify_token
from app.db.models import AsyncSessionLocal, User
from app.db.repositories.auth import is_access_token_revoked


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login", auto_error=False)


async def get_db():
    """获取数据库会话。

    功能说明：获取数据库会话。

    返回：
        无返回值（None）。
    """
    async with AsyncSessionLocal() as session:
        yield session


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """获取当前登录用户。

    功能说明：获取当前登录用户。

    参数：
        token（str）：令牌字符串。
        db（AsyncSession，Async会话）：数据库会话对象。

    返回：
        User（用户）：函数处理结果。

    异常：
        credentials_exception：出现该错误时抛出，具体条件见函数内 raise 语句。
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="未登录或登录已过期",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise credentials_exception
    token_data = verify_token(token)
    if token_data is None:
        raise credentials_exception
    user = await db.scalar(select(User).where(User.username == token_data.username))
    if user is None or user.token_version != token_data.token_version:
        raise credentials_exception
    if await is_access_token_revoked(db, token_data):
        raise credentials_exception
    return user


async def require_internal_token(x_internal_token: str = Header(default="")) -> None:
    """要求内部令牌。

    功能说明：要求内部令牌。

    参数：
        x_internal_token（str）：令牌字符串。

    返回：
        无返回值（None）。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    if not settings.INTERNAL_API_TOKEN:
        raise HTTPException(status_code=503, detail="内部任务接口未配置")
    if not secrets.compare_digest(x_internal_token, settings.INTERNAL_API_TOKEN):
        raise HTTPException(status_code=403, detail="内部任务鉴权失败")
