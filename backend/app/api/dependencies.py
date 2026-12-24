"""FastAPI 依赖注入：数据库会话、当前登录用户解析与内部任务鉴权。

鉴权流程（``get_current_user``）：
1. 从 ``Authorization: Bearer <token>`` 取出访问令牌（未携带时为 None）；
2. 校验 JWT 签名与过期时间，失败统一返回 401；
3. 按用户名查库，比对 ``token_version``（改密/禁用后旧令牌立即失效）；
4. 检查访问令牌是否已撤销（退出登录/刷新轮换后写入黑名单）。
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


# auto_error=False：未带令牌时把 None 交给 get_current_user 统一决定错误响应。
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login", auto_error=False)


async def get_db():
    """提供一个请求级异步数据库会话，请求结束后自动关闭。"""
    async with AsyncSessionLocal() as session:
        yield session


def _unauthorized() -> HTTPException:
    """构造统一的 401 响应（附带 Bearer 认证提示头）。"""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="未登录或登录已过期",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """解析并返回当前登录用户；任意一步校验失败都返回 401。

    校验项：令牌是否存在、JWT 是否有效、用户是否存在、令牌版本是否匹配、
    访问令牌是否已撤销。统一使用同一错误文案，避免向攻击者泄露具体原因。
    """
    credentials_exception = _unauthorized()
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
    """校验内部任务请求头 ``X-Internal-Token``。

    未配置 ``INTERNAL_API_TOKEN`` 时返回 503（功能不可用），而不是放行；
    使用 ``secrets.compare_digest`` 做常量时间比较，避免时序侧信道。
    """
    if not settings.INTERNAL_API_TOKEN:
        raise HTTPException(status_code=503, detail="内部任务接口未配置")
    if not secrets.compare_digest(x_internal_token, settings.INTERNAL_API_TOKEN):
        raise HTTPException(status_code=403, detail="内部任务鉴权失败")
