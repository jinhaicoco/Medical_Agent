"""预约相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：AppointmentCreate、AppointmentUpdate。
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from datetime import timezone as dt_timezone
from typing import Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas.common import *  # noqa: F401,F403
from app.api.schemas.common import _clock_values  # noqa: F401


class AppointmentCreate(BaseModel):
    """预约创建数据模型：预约创建。"""
    title: str = Field(min_length=1, max_length=100)
    provider: Optional[str] = Field(default=None, max_length=100)
    location: Optional[str] = Field(default=None, max_length=200)
    appointment_at: datetime
    reminder_minutes_before: int = Field(default=1440, ge=0, le=10080)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value):
        """去除标题。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：复诊标题不能为空。
        """
        value = value.strip()
        if not value:
            raise ValueError("复诊标题不能为空")
        return value

    @field_validator("provider", "location", "notes")
    @classmethod
    def strip_appointment_text(cls, value):
        """去除预约文本。

        参数：
            value：字段值。

        返回：
            bool：条件成立返回 True，否则返回 False。
        """
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("appointment_at")
    @classmethod
    def validate_appointment_time(cls, value):
        """校验预约时间。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：复诊时间必须晚于当前时间。
            ValueError：复诊时间不能超过未来五年。
        """
        if value.tzinfo:
            value = value.astimezone().replace(tzinfo=None)
        if value <= datetime.now():
            raise ValueError("复诊时间必须晚于当前时间")
        if value > datetime.now() + timedelta(days=365 * 5):
            raise ValueError("复诊时间不能超过未来五年")
        return value


class AppointmentUpdate(BaseModel):
    """预约更新数据模型：预约更新。"""
    title: Optional[str] = Field(default=None, min_length=1, max_length=100)
    provider: Optional[str] = Field(default=None, max_length=100)
    location: Optional[str] = Field(default=None, max_length=200)
    appointment_at: Optional[datetime] = None
    reminder_minutes_before: Optional[int] = Field(default=None, ge=0, le=10080)
    notes: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[Literal["scheduled", "completed", "cancelled"]] = None

    @field_validator("title")
    @classmethod
    def strip_optional_title(cls, value):
        """去除可选标题。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：复诊标题不能为空。
        """
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("复诊标题不能为空")
        return value

    @field_validator("provider", "location", "notes")
    @classmethod
    def strip_optional_appointment_text(cls, value):
        """去除可选预约文本。

        参数：
            value：字段值。

        返回：
            bool：条件成立返回 True，否则返回 False。
        """
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("appointment_at")
    @classmethod
    def validate_optional_appointment_time(cls, value):
        """校验可选预约时间。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：复诊时间必须晚于当前时间。
            ValueError：复诊时间不能超过未来五年。
        """
        if value is None:
            return None
        if value.tzinfo:
            value = value.astimezone().replace(tzinfo=None)
        if value <= datetime.now():
            raise ValueError("复诊时间必须晚于当前时间")
        if value > datetime.now() + timedelta(days=365 * 5):
            raise ValueError("复诊时间不能超过未来五年")
        return value

    @model_validator(mode="after")
    def reject_null_required_updates(self):
        """拒绝空值必填updates。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：复诊标题不能为空。
            ValueError：复诊时间不能为空。
            ValueError：复诊状态不能为空。
            ValueError：提醒提前时间不能为空。
        """
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("复诊标题不能为空")
        if "appointment_at" in self.model_fields_set and self.appointment_at is None:
            raise ValueError("复诊时间不能为空")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("复诊状态不能为空")
        if (
            "reminder_minutes_before" in self.model_fields_set
            and self.reminder_minutes_before is None
        ):
            raise ValueError("提醒提前时间不能为空")
        return self

__all__ = ['AppointmentCreate', 'AppointmentUpdate']
