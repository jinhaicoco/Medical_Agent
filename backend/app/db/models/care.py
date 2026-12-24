"""SQLAlchemy ORM 数据表模型定义（家庭照护）。

包含模型：FamilyContact、FamilyBinding、CareAppointment、UserNotificationPreference、UserNotification、ChatSession、AuditLog。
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


class FamilyContact(Base):
    """家庭联系人数据表模型：家庭联系人。"""
    __tablename__ = "family_contact"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    relation: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(20), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now, nullable=True
    )


class FamilyBinding(Base):
    """家庭绑定数据表模型：家庭绑定。"""
    __tablename__ = "family_binding"
    __table_args__ = (
        UniqueConstraint("owner_username", "family_username", name="uq_family_binding_pair"),
        CheckConstraint("status IN ('pending', 'accepted')", name="ck_family_binding_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    family_username: Mapped[Optional[str]] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), nullable=True, index=True
    )
    invite_code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(), nullable=True, index=True)
    permissions_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default=text("'[]'"), nullable=False
    )
    permission_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)


class CareAppointment(Base):
    """照护预约数据表模型：照护预约。"""
    __tablename__ = "care_appointment"
    __table_args__ = (
        Index("ix_care_appointment_user_time", "username", "appointment_at"),
        CheckConstraint(
            "status IN ('scheduled', 'completed', 'cancelled')",
            name="ck_care_appointment_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    provider: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    appointment_at: Mapped[datetime] = mapped_column(DateTime(), index=True)
    reminder_at: Mapped[datetime] = mapped_column(DateTime(), index=True)
    reminder_acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="scheduled")
    notes: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )


class UserNotificationPreference(Base):
    """用户通知偏好设置数据表模型：用户通知偏好设置。"""
    __tablename__ = "user_notification_preference"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), unique=True, index=True
    )
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    wechat_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    quiet_start: Mapped[Optional[TimeType]] = mapped_column(Time(), nullable=True)
    quiet_end: Mapped[Optional[TimeType]] = mapped_column(Time(), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )


class UserNotification(Base):
    """用户通知数据表模型：用户通知。"""
    __tablename__ = "user_notification"
    __table_args__ = (
        UniqueConstraint("username", "idempotency_key", name="uq_user_notification_key"),
        Index("ix_user_notification_user_active_created", "username", "is_active", "created_at"),
        CheckConstraint(
            "kind IN ('medication_due', 'low_stock', 'appointment_due')",
            name="ck_user_notification_kind",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(String(500), nullable=False)
    resource_type: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    resource_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False)
    data_json: Mapped[dict] = mapped_column(JSON, default=dict)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )


class ChatSession(Base):
    """聊天会话数据表模型：聊天会话。"""
    __tablename__ = "chat_session"
    __table_args__ = (Index("ix_chat_session_username_updated", "username", "updated_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(100), unique=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(100), default="新对话")
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )


class AuditLog(Base):
    """审计日志数据表模型：审计记录。"""
    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_actor_created", "actor_username", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_username: Mapped[str] = mapped_column(String(20), index=True)
    action: Mapped[str] = mapped_column(String(50))
    resource_type: Mapped[str] = mapped_column(String(50))
    resource_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    owner_username: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)

__all__ = ['FamilyContact', 'FamilyBinding', 'CareAppointment', 'UserNotificationPreference', 'UserNotification', 'ChatSession', 'AuditLog']
