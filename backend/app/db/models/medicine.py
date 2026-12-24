"""SQLAlchemy ORM 数据表模型定义（用药）。

包含模型：MedicineRecord、MedicinePlan、MedicineIntakeLog、ReminderSubscription、ReminderLog、MedicineStockLog。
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


class MedicineRecord(Base):
    """保留旧版“一条用药记录”接口，新业务使用 MedicinePlan/MedicineIntakeLog。"""

    __tablename__ = "medicine_record"
    __table_args__ = (Index("ix_medicine_username_time", "username", "take_time"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    take_time: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    medicine_name: Mapped[str] = mapped_column(String(50), nullable=False)
    dosage: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_taken: Mapped[bool] = mapped_column(Boolean, default=True)
    remark: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now, nullable=True
    )


class MedicinePlan(Base):
    """药品计划数据表模型：药品计划。"""
    __tablename__ = "medicine_plan"
    __table_args__ = (
        Index("ix_medicine_plan_username_active", "username", "is_active"),
        CheckConstraint(
            "frequency IN ('daily', 'every_other_day', 'weekly', 'custom')",
            name="ck_medicine_plan_frequency",
        ),
        CheckConstraint(
            "stock_quantity IS NULL OR stock_quantity >= 0",
            name="ck_medicine_plan_stock_quantity",
        ),
        CheckConstraint(
            "low_stock_threshold IS NULL OR low_stock_threshold >= 0",
            name="ck_medicine_plan_stock_threshold",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    medicine_name: Mapped[str] = mapped_column(String(50), nullable=False)
    dosage: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    frequency: Mapped[str] = mapped_column(String(20), default="daily")
    times_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    weekdays_json: Mapped[list[int]] = mapped_column(JSON, default=list)
    start_date: Mapped[date] = mapped_column(Date(), default=date.today)
    end_date: Mapped[Optional[date]] = mapped_column(Date(), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    stock_quantity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    stock_unit: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    low_stock_threshold: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )


class MedicineIntakeLog(Base):
    """药品摄入日志数据表模型：药品摄入记录。"""
    __tablename__ = "medicine_intake_log"
    __table_args__ = (
        UniqueConstraint("plan_id", "scheduled_time", name="uq_intake_plan_time"),
        Index("ix_intake_username_scheduled", "username", "scheduled_time"),
        CheckConstraint("status IN ('pending', 'taken', 'missed', 'skipped')", name="ck_intake_status"),
        CheckConstraint("quantity_used IS NULL OR quantity_used > 0", name="ck_intake_quantity_used"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("medicine_plan.id", ondelete="CASCADE"), index=True
    )
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    scheduled_time: Mapped[datetime] = mapped_column(DateTime())
    taken_time: Mapped[Optional[datetime]] = mapped_column(DateTime(), nullable=True)
    quantity_used: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )
    plan: Mapped[Optional["MedicinePlan"]] = relationship()


class ReminderSubscription(Base):
    """提醒订阅数据表模型：提醒订阅。"""
    __tablename__ = "reminder_subscription"
    __table_args__ = (
        UniqueConstraint("username", "template_id", name="uq_reminder_subscription"),
        CheckConstraint("status IN ('active', 'disabled')", name="ck_reminder_subscription_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    template_id: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(10), default="active")
    remaining_count: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )


class ReminderLog(Base):
    """提醒日志数据表模型：提醒记录。"""
    __tablename__ = "reminder_log"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_reminder_log_key"),
        Index("ix_reminder_log_username_send", "username", "send_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    plan_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("medicine_plan.id", ondelete="SET NULL"), nullable=True
    )
    template_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    scheduled_time: Mapped[datetime] = mapped_column(DateTime())
    send_time: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    status: Mapped[str] = mapped_column(String(20))
    error: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(160))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    lease_until: Mapped[Optional[datetime]] = mapped_column(DateTime(), nullable=True)
    claim_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)


class MedicineStockLog(Base):
    """药品库存日志数据表模型：药品库存记录。"""
    __tablename__ = "medicine_stock_log"
    __table_args__ = (
        Index("ix_medicine_stock_log_plan_time", "plan_id", "created_at"),
        CheckConstraint("change_quantity != 0", name="ck_medicine_stock_change"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("medicine_plan.id", ondelete="CASCADE"), index=True
    )
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    change_quantity: Mapped[float] = mapped_column(Float)
    balance_after: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(30))
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)

__all__ = ['MedicineRecord', 'MedicinePlan', 'MedicineIntakeLog', 'ReminderSubscription', 'ReminderLog', 'MedicineStockLog']
