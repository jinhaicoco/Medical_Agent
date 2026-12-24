"""SQLAlchemy ORM 数据表模型定义（健康记录）。

包含模型：BloodGlucoseRecord、DietRecord、DietTemplate、SportRecord、DailySteps、WearableDataPoint、WearableSyncState、HealthObservation。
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


class BloodGlucoseRecord(Base):
    """血液血糖记录数据表模型：血液血糖记录。"""
    __tablename__ = "blood_glucose_record"
    __table_args__ = (
        Index("ix_glucose_username_time", "username", "record_time"),
        Index(
            "uq_glucose_user_source_ref",
            "username",
            "source",
            "source_record_id",
            unique=True,
        ),
        CheckConstraint("glucose_value >= 0 AND glucose_value <= 33.3", name="ck_glucose_value"),
        CheckConstraint(
            "measure_period IN ('空腹', '餐前', '餐后2h', '睡前', '随机')",
            name="ck_glucose_period",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    glucose_value: Mapped[float] = mapped_column(Float, nullable=False)
    measure_period: Mapped[str] = mapped_column(String(20), nullable=False)
    record_time: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    remark: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="manual", server_default=text("'manual'"))
    source_record_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now, nullable=True
    )


class DietRecord(Base):
    """饮食记录数据表模型：饮食记录。"""
    __tablename__ = "diet_record"
    __table_args__ = (
        Index("ix_diet_username_time", "username", "meal_time"),
        CheckConstraint("calories IS NULL OR calories >= 0", name="ck_diet_calories"),
        CheckConstraint("carbohydrate IS NULL OR carbohydrate >= 0", name="ck_diet_carbohydrate"),
        CheckConstraint("protein IS NULL OR protein >= 0", name="ck_diet_protein"),
        CheckConstraint("fat IS NULL OR fat >= 0", name="ck_diet_fat"),
        CheckConstraint("fiber IS NULL OR fiber >= 0", name="ck_diet_fiber"),
        CheckConstraint("sugar IS NULL OR sugar >= 0", name="ck_diet_sugar"),
        CheckConstraint("meal_type IN ('早餐', '午餐', '晚餐', '加餐')", name="ck_diet_meal_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    meal_time: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    meal_type: Mapped[str] = mapped_column(String(20), nullable=False)
    food_content: Mapped[str] = mapped_column(Text(), nullable=False)
    carbohydrate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    protein: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fiber: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sugar: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    calories: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    remark: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now, nullable=True
    )


class DietTemplate(Base):
    """饮食模板数据表模型：饮食模板。"""
    __tablename__ = "diet_template"
    __table_args__ = (
        UniqueConstraint("username", "name", name="uq_diet_template_user_name"),
        Index("ix_diet_template_username_updated", "username", "updated_at"),
        CheckConstraint(
            "meal_type IN ('早餐', '午餐', '晚餐', '加餐')",
            name="ck_diet_template_meal_type",
        ),
        CheckConstraint("calories IS NULL OR calories >= 0", name="ck_diet_template_calories"),
        CheckConstraint("carbohydrate IS NULL OR carbohydrate >= 0", name="ck_diet_template_carbohydrate"),
        CheckConstraint("protein IS NULL OR protein >= 0", name="ck_diet_template_protein"),
        CheckConstraint("fat IS NULL OR fat >= 0", name="ck_diet_template_fat"),
        CheckConstraint("fiber IS NULL OR fiber >= 0", name="ck_diet_template_fiber"),
        CheckConstraint("sugar IS NULL OR sugar >= 0", name="ck_diet_template_sugar"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    meal_type: Mapped[str] = mapped_column(String(20), nullable=False)
    food_content: Mapped[str] = mapped_column(Text(), nullable=False)
    calories: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    carbohydrate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    protein: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fiber: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sugar: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    remark: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )


class SportRecord(Base):
    """运动记录数据表模型：运动记录。"""
    __tablename__ = "sport_record"
    __table_args__ = (
        Index("ix_sport_username_time", "username", "sport_time"),
        CheckConstraint("duration > 0 AND duration <= 600", name="ck_sport_duration"),
        CheckConstraint("calories IS NULL OR calories >= 0", name="ck_sport_calories"),
        CheckConstraint(
            "intensity IS NULL OR intensity IN ('低', '中', '高')",
            name="ck_sport_intensity",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    sport_time: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    sport_type: Mapped[str] = mapped_column(String(30), nullable=False)
    duration: Mapped[int] = mapped_column(Integer, nullable=False)
    intensity: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    calories: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    remark: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now, nullable=True
    )


class DailySteps(Base):
    """每日步数数据表模型：每日步数。"""
    __tablename__ = "daily_steps"
    __table_args__ = (
        UniqueConstraint("username", "date", name="uq_daily_steps_user_date"),
        CheckConstraint("steps >= 0", name="ck_daily_steps"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    date: Mapped[DateType] = mapped_column(Date(), index=True)
    steps: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(20), default="wechat")
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )


class WearableDataPoint(Base):
    """穿戴设备数据积分数据表模型：穿戴设备数据积分。"""
    __tablename__ = "wearable_data_point"
    __table_args__ = (
        UniqueConstraint(
            "username",
            "provider",
            "record_type",
            "external_id",
            name="uq_wearable_record_external",
        ),
        Index("ix_wearable_user_type_start", "username", "record_type", "start_time"),
        CheckConstraint(
            "record_type IN ('steps_daily', 'heart_rate', 'sleep', 'weight', 'active_calories_daily')",
            name="ck_wearable_record_type",
        ),
        CheckConstraint("value >= 0", name="ck_wearable_record_value"),
        CheckConstraint("end_time >= start_time", name="ck_wearable_record_interval"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    record_type: Mapped[str] = mapped_column(String(30), nullable=False)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime(), nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai")
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )


class WearableSyncState(Base):
    """穿戴设备Sync状态数据表模型：穿戴设备同步状态。"""
    __tablename__ = "wearable_sync_state"
    __table_args__ = (
        UniqueConstraint("username", "provider", name="uq_wearable_sync_user_provider"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai")
    app_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    last_sync_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    last_record_at: Mapped[Optional[datetime]] = mapped_column(DateTime(), nullable=True)
    last_batch_count: Mapped[int] = mapped_column(Integer, default=0)


class HealthObservation(Base):
    """健康观测记录数据表模型：健康检查观测记录。"""
    __tablename__ = "health_observation"
    __table_args__ = (
        Index("ix_health_observation_user_time", "username", "observed_at"),
        CheckConstraint(
            "kind IN ('weight', 'blood_pressure', 'sleep', 'symptom')",
            name="ck_health_observation_kind",
        ),
        CheckConstraint(
            "(kind = 'weight' AND value IS NOT NULL AND value >= 20 AND value <= 300 "
            "AND systolic IS NULL AND diastolic IS NULL AND value_text IS NULL) OR "
            "(kind = 'sleep' AND value IS NOT NULL AND value >= 0 AND value <= 24 "
            "AND systolic IS NULL AND diastolic IS NULL AND value_text IS NULL) OR "
            "(kind = 'blood_pressure' AND value IS NULL AND systolic IS NOT NULL AND diastolic IS NOT NULL "
            "AND systolic >= 40 AND systolic <= 300 "
            "AND diastolic >= 20 AND diastolic <= 200 AND systolic > diastolic "
            "AND value_text IS NULL) OR "
            "(kind = 'symptom' AND value IS NULL AND systolic IS NULL "
            "AND diastolic IS NULL AND value_text IS NOT NULL)",
            name="ck_health_observation_payload",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(20), ForeignKey("user.username", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    systolic: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    diastolic: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    value_text: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    remark: Mapped[Optional[str]] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), default=datetime.now, onupdate=datetime.now
    )

__all__ = ['BloodGlucoseRecord', 'DietRecord', 'DietTemplate', 'SportRecord', 'DailySteps', 'WearableDataPoint', 'WearableSyncState', 'HealthObservation']
