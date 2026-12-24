"""通知相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：NotificationPreferencesUpdate。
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


class NotificationPreferencesUpdate(BaseModel):
    """通知偏好设置更新数据模型：通知偏好设置更新。"""
    in_app_enabled: Optional[bool] = None
    wechat_enabled: Optional[bool] = None
    quiet_start: Optional[time] = None
    quiet_end: Optional[time] = None
    timezone: Optional[str] = Field(default=None, min_length=1, max_length=64)

    @field_validator("quiet_start", "quiet_end")
    @classmethod
    def minute_precision(cls, value):
        """分钟精度。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：免打扰时间只支持精确到分钟。
        """
        if value is not None and (value.second or value.microsecond):
            raise ValueError("免打扰时间只支持精确到分钟")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value):
        """校验时区。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：timezone 必须是有效的 IANA 时区。
        """
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("timezone 必须是有效的 IANA 时区") from exc
        return value

    @model_validator(mode="after")
    def validate_quiet_hours(self):
        """校验quiet小时。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：quiet_start 和 quiet_end 必须同时设置。
            ValueError：quiet_start 和 quiet_end 必须同时设置，或同时设为 null。
            ValueError：免打扰开始和结束时间不能相同；关闭时请同时设为 null。
        """
        start_set = "quiet_start" in self.model_fields_set
        end_set = "quiet_end" in self.model_fields_set
        if start_set != end_set:
            raise ValueError("quiet_start 和 quiet_end 必须同时设置")
        if self.quiet_start is not None and self.quiet_end is None:
            raise ValueError("quiet_start 和 quiet_end 必须同时设置，或同时设为 null")
        if self.quiet_start is not None and self.quiet_start == self.quiet_end:
            raise ValueError("免打扰开始和结束时间不能相同；关闭时请同时设为 null")
        return self

__all__ = ['NotificationPreferencesUpdate']
