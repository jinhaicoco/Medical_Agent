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
    async with AsyncSessionLocal() as session:
        yield session


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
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
    if not settings.INTERNAL_API_TOKEN:
        raise HTTPException(status_code=503, detail="内部任务接口未配置")
    if not secrets.compare_digest(x_internal_token, settings.INTERNAL_API_TOKEN):
        raise HTTPException(status_code=403, detail="内部任务鉴权失败")
