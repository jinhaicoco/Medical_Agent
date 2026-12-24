"""SQLAlchemy ORM 数据表模型定义（用户与认证）。

包含模型：User、UserChat、AuthSession、TokenBlacklist。
"""
from __future__ import annotations

from datetime import date, datetime
from datetime import date as DateType
from datetime import time as TimeType
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Time,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, Gender
from app.config.jwt_auth import pwd_context


class User(Base):
    """用户数据表模型：用户。"""
    __tablename__ = "user"
    __table_args__ = (
        CheckConstraint("age >= 0 AND age <= 120", name="ck_user_age"),
        CheckConstraint(
            "target_glucose_min > 0 AND target_glucose_max > target_glucose_min",
            name="ck_user_glucose_target",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    # 旧库以 age=0 表示未填写；age_known 用于区分真实年龄和未知年龄。
    age: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    gender: Mapped[Gender] = mapped_column(
        Enum(Gender, native_enum=False), default=Gender.Unknown, server_default="Unknown"
    )
    age_known: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    gender_known: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    nickname: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(20), unique=True, index=True, nullable=True)
    height: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    weight: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    diabetes_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    diagnosis_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    target_glucose_min: Mapped[float] = mapped_column(Float, default=3.9, server_default="3.9")
    target_glucose_max: Mapped[float] = mapped_column(Float, default=7.0, server_default="7.0")
    wx_openid: Mapped[Optional[str]] = mapped_column(String(64), unique=True, index=True, nullable=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    privacy_accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now, nullable=False
    )

    def verify_password(self, plain_password: str) -> bool:
        """校验明文密码与哈希是否匹配。

        参数：
            plain_password (str)：明文密码。

        返回：
            bool：`verify` 的返回结果。
        """
        return pwd_context.verify(plain_password, self.hashed_password)

    @staticmethod
    def get_pwd_hash(plain_password: str) -> str:
        """获取密码哈希。

        参数：
            plain_password (str)：明文密码。

        返回：
            str：`hash` 的返回结果。
        """
        return pwd_context.hash(plain_password)


class UserChat(Base):
    """用户聊天数据表模型：用户聊天。"""
    __tablename__ = "user_chat"
    __table_args__ = (
        Index("ix_user_chat_username_time", "username", "chat_time"),
        Index("ix_user_chat_thread_time", "thread_id", "chat_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    thread_id: Mapped[str] = mapped_column(String(100), index=True)
    user_input: Mapped[str] = mapped_column(Text())
    chat_content: Mapped[str] = mapped_column(Text())
    chat_time: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)


class AuthSession(Base):
    """认证会话数据表模型：认证会话。"""
    __tablename__ = "auth_session"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    refresh_jti: Mapped[str] = mapped_column(String(64), unique=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(), index=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)


class TokenBlacklist(Base):
    """令牌黑名单数据表模型：令牌黑名单。"""
    __tablename__ = "token_blacklist"

    jti_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(), index=True)

__all__ = ['User', 'UserChat', 'AuthSession', 'TokenBlacklist']
