"""JWT 认证模块：负责访问令牌 / 刷新令牌的签发、解析、校验与密码哈希处理。
"""
import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config.config import settings


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES
REFRESH_TOKEN_EXPIRE_DAYS = settings.REFRESH_TOKEN_EXPIRE_DAYS


@dataclass(frozen=True)
class TokenData:
    """令牌数据类：令牌数据。"""
    username: str
    token_version: int = 0
    token_type: str = "access"
    jti: Optional[str] = None
    expires_at: Optional[datetime] = None
    password_fingerprint: Optional[str] = None


def get_secret_key() -> str:
    """获取密钥键。

    返回：
        str：变量 secret 的值。

    异常：
        RuntimeError：JWT_SECRET_KEY 未配置、仍为示例值或长度不足32位，请在 .env 中设置随机密钥后再使用认证接口。
        RuntimeError：运行环境或状态异常时抛出。
    """
    secret = settings.JWT_SECRET_KEY.strip()
    if len(secret) < 32 or secret.startswith("replace-with-"):
        raise RuntimeError(
            "JWT_SECRET_KEY 未配置、仍为示例值或长度不足32位，请在 .env 中设置随机密钥后再使用认证接口"
        )
    return secret


def get_password_hash(plain_password: str) -> str:
    # bcrypt 最多处理72字节，统一截断以保证哈希与校验一致。
    """获取密码哈希。

    参数：
        plain_password (str)：明文密码。

    返回：
        str：`hash` 的返回结果。
    """
    pwd_bytes = plain_password.encode("utf-8")[:72]
    pwd_truncated = pwd_bytes.decode("utf-8", errors="ignore")
    return pwd_context.hash(pwd_truncated)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """校验明文密码与哈希是否匹配。

    参数：
        plain_password (str)：明文密码。
        hashed_password (str)：明文密码。

    返回：
        bool：`verify` 的返回结果。
    """
    try:
        pwd_bytes = plain_password.encode("utf-8")[:72]
        pwd_truncated = pwd_bytes.decode("utf-8", errors="ignore")
        return pwd_context.verify(pwd_truncated, hashed_password)
    except (ValueError, TypeError):
        return False


def hash_token(token: str) -> str:
    """哈希令牌。

    参数：
        token (str)：令牌字符串。

    返回：
        str：`hexdigest` 的返回结果。
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _create_token(
    data: dict,
    expires_delta: timedelta,
    token_type: str,
    token_version: int,
) -> str:
    """创建令牌。

    参数：
        data (dict)：请求数据。
        expires_delta (timedelta)：过期时间delta。
        token_type (str)：令牌字符串。
        token_version (int)：令牌字符串。

    返回：
        str：`encode` 的返回结果。
    """
    now = datetime.now(timezone.utc)
    payload = data.copy()
    payload.update(
        {
            "sub": payload["sub"],
            "ver": token_version,
            "type": token_type,
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": now + expires_delta,
        }
    )
    return jwt.encode(payload, get_secret_key(), algorithm=ALGORITHM)


def create_access_token(
    data: dict,
    expires_delta: Optional[timedelta] = None,
    token_version: int = 0,
) -> str:
    """签发访问令牌。

    参数：
        data (dict)：请求数据。
        expires_delta (Optional[timedelta])：过期时间delta。
        token_version (int)：令牌字符串。

    返回：
        str：`_create_token` 的处理结果。
    """
    return _create_token(
        data,
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        "access",
        token_version,
    )


def create_refresh_token(
    data: dict,
    expires_delta: Optional[timedelta] = None,
    token_version: int = 0,
) -> str:
    """签发刷新令牌。

    参数：
        data (dict)：请求数据。
        expires_delta (Optional[timedelta])：过期时间delta。
        token_version (int)：令牌字符串。

    返回：
        str：`_create_token` 的处理结果。
    """
    return _create_token(
        data,
        expires_delta or timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        "refresh",
        token_version,
    )


def verify_token(token: str, expected_type: str = "access") -> Optional[TokenData]:
    """验证令牌。

    参数：
        token (str)：令牌字符串。
        expected_type (str)：类型。

    返回：
        Optional[TokenData]：`TokenData` 的返回结果。
    """
    try:
        payload = jwt.decode(token, get_secret_key(), algorithms=[ALGORITHM])
        username = payload.get("sub")
        token_type = payload.get("type", "access")
        if not username or token_type != expected_type:
            return None
        expires_at = payload.get("exp")
        return TokenData(
            username=username,
            token_version=int(payload.get("ver", 0)),
            token_type=token_type,
            jti=payload.get("jti"),
            expires_at=datetime.fromtimestamp(expires_at, tz=timezone.utc) if expires_at else None,
            password_fingerprint=payload.get("pwdv"),
        )
    except (JWTError, ValueError, TypeError, RuntimeError):
        return None
