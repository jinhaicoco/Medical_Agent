"""糖康模式（tangkang schema）依赖项模块：从请求中解析并校验当前糖康用户上下文。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.config.jwt_auth import verify_token
from app.db import tangkang


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login", auto_error=False)


@dataclass(frozen=True)
class TkUserContext:
    """糖康用户上下文类：糖康用户上下文。"""
    id: int
    username: str
    phone: str
    password_hash: str
    nickname: str
    avatar_url: Optional[str]
    gender: int
    birthday: Optional[date]
    status: int
    height_cm: Optional[float]
    weight_kg: Optional[float]
    diabetes_type: int
    diagnosed_at: Optional[date]
    target_glucose_min: float
    target_glucose_max: float
    fasting_target_max: float
    postprandial_target_max: float
    hospital: Optional[str]
    doctor_name: Optional[str]
    allergy_history: Optional[str]
    medical_history: Optional[str]
    created_at: Optional[datetime]

    @classmethod
    def from_row(cls, row: dict) -> "TkUserContext":
        """从……转换行。

        参数：
            row (dict)：行。

        返回：
            'TkUserContext'：`cls` 的返回结果。
        """
        return cls(
            id=int(row["id"]),
            username=row["username"],
            phone=row["phone"],
            password_hash=row["password_hash"],
            nickname=row.get("nickname") or "",
            avatar_url=row.get("avatar_url"),
            gender=int(row.get("gender") or 0),
            birthday=row.get("birthday"),
            status=int(row.get("status") or 0),
            height_cm=float(row["height_cm"]) if row.get("height_cm") is not None else None,
            weight_kg=float(row["weight_kg"]) if row.get("weight_kg") is not None else None,
            diabetes_type=int(row.get("diabetes_type") or 2),
            diagnosed_at=row.get("diagnosed_at"),
            target_glucose_min=float(row.get("target_glucose_min") or 3.9),
            target_glucose_max=float(row.get("target_glucose_max") or 10.0),
            fasting_target_max=float(row.get("fasting_target_max") or 6.1),
            postprandial_target_max=float(row.get("postprandial_target_max") or 7.8),
            hospital=row.get("hospital"),
            doctor_name=row.get("doctor_name"),
            allergy_history=row.get("allergy_history"),
            medical_history=row.get("medical_history"),
            created_at=row.get("created_at"),
        )

    @property
    def password_fingerprint(self) -> str:
        """密码指纹。

        返回：
            str：密码指纹的结果。
        """
        return hashlib.sha256(self.password_hash.encode("utf-8")).hexdigest()[:20]


async def get_tangkang_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
) -> TkUserContext:
    """获取糖康模式下的当前登录用户。

    参数：
        token (Optional[str])：令牌字符串。

    返回：
        TkUserContext：处理后的 user（获取糖康模式下的当前登录用户 的结果）。

    异常：
        exception。
    """
    exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="未登录或登录已过期",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise exception
    token_data = verify_token(token)
    if token_data is None:
        raise exception
    row = await tangkang.get_user_by_username(token_data.username)
    if (
        row is None
        or int(row.get("status") or 0) != 1
        or not token_data.password_fingerprint
    ):
        raise exception
    user = TkUserContext.from_row(row)
    if token_data.password_fingerprint != user.password_fingerprint:
        raise exception
    return user
