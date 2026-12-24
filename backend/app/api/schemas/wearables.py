"""穿戴设备相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：HealthConnectRecordIn、HealthConnectSyncBatch。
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


class HealthConnectRecordIn(BaseModel):
    """健康Connect记录In数据模型：健康检查连接记录In。"""
    record_type: WearableRecordType
    external_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    start_time: datetime
    end_time: Optional[datetime] = None
    value: float = Field(ge=0, allow_inf_nan=False)
    timezone: str = Field(default="Asia/Shanghai", min_length=1, max_length=64)
    metadata: Optional[dict[str, str]] = Field(default=None, max_length=20)

    @field_validator("timezone")
    @classmethod
    def validate_iana_timezone(cls, value):
        """校验iana时区。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：timezone 必须是有效的 IANA 时区。
        """
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("timezone 必须是有效的 IANA 时区") from exc
        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def normalize_instant(cls, value):
        """规范化时刻。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：Health Connect 时间必须包含时区偏移。
            ValueError：设备记录时间不能明显晚于当前时间。
        """
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Health Connect 时间必须包含时区偏移")
        value = value.astimezone(dt_timezone.utc).replace(tzinfo=None)
        if value > datetime.utcnow() + timedelta(minutes=5):
            raise ValueError("设备记录时间不能明显晚于当前时间")
        return value

    @field_validator("metadata")
    @classmethod
    def validate_metadata(cls, value):
        """校验元数据。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：metadata 字段过长。
        """
        if value is None:
            return None
        if any(len(key) > 40 or len(content) > 120 for key, content in value.items()):
            raise ValueError("metadata 字段过长")
        return value

    @model_validator(mode="after")
    def validate_measurement(self):
        """校验测量。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：end_time 不能早于 start_time。
            ValueError：每日步数必须是0-200000之间的整数。
            ValueError：每日步数记录区间不能超过30小时。
            ValueError：心率需在20-250 bpm之间。
            ValueError：心率记录区间不能超过24小时。
            ValueError：体重需在20-300 kg之间。
            ValueError：体重应为单次测量记录。
            ValueError：睡眠记录需有有效起止时间且时长不超过24小时。
            ValueError：每日活动消耗必须是0-10000 kcal之间的整数。
            ValueError：每日活动消耗记录区间不能超过30小时。
        """
        end_time = self.end_time or self.start_time
        if end_time < self.start_time:
            raise ValueError("end_time 不能早于 start_time")
        duration_hours = (end_time - self.start_time).total_seconds() / 3600
        if self.record_type == "steps_daily":
            if self.value > 200000 or not self.value.is_integer():
                raise ValueError("每日步数必须是0-200000之间的整数")
            if duration_hours > 30:
                raise ValueError("每日步数记录区间不能超过30小时")
        elif self.record_type == "heart_rate":
            if not 20 <= self.value <= 250:
                raise ValueError("心率需在20-250 bpm之间")
            if duration_hours > 24:
                raise ValueError("心率记录区间不能超过24小时")
        elif self.record_type == "weight":
            if not 20 <= self.value <= 300:
                raise ValueError("体重需在20-300 kg之间")
            if duration_hours > 1:
                raise ValueError("体重应为单次测量记录")
        elif self.record_type == "sleep":
            if not 0 < self.value <= 24 or duration_hours <= 0 or duration_hours > 24:
                raise ValueError("睡眠记录需有有效起止时间且时长不超过24小时")
        elif self.record_type == "active_calories_daily":
            if self.value > 10000 or not self.value.is_integer():
                raise ValueError("每日活动消耗必须是0-10000 kcal之间的整数")
            if duration_hours > 30:
                raise ValueError("每日活动消耗记录区间不能超过30小时")
        return self

    def point_values(self) -> dict:
        """积分数值。

        返回：
            dict：包含 provider、record_type、external_id、start_time、end_time、value、unit、timezone、metadata_json 字段的字典。
        """
        units = {
            "steps_daily": "steps",
            "heart_rate": "bpm",
            "sleep": "hours",
            "weight": "kg",
            "active_calories_daily": "kcal",
        }
        return {
            "provider": "health_connect",
            "record_type": self.record_type,
            "external_id": self.external_id,
            "start_time": self.start_time,
            "end_time": self.end_time or self.start_time,
            "value": self.value,
            "unit": units[self.record_type],
            "timezone": self.timezone,
            "metadata_json": self.metadata,
        }


class HealthConnectSyncBatch(BaseModel):
    """健康ConnectSync批量数据模型：健康检查连接同步批量。"""
    records: list[HealthConnectRecordIn] = Field(min_length=1, max_length=1000)
    app_version: Optional[str] = Field(default=None, max_length=40)

    @field_validator("app_version")
    @classmethod
    def strip_app_version(cls, value):
        """去除应用版本。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def reject_duplicate_ids(self):
        """拒绝重复ID 列表。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：同一同步批次中包含重复 external_id。
        """
        keys = [(item.record_type, item.external_id) for item in self.records]
        if len(set(keys)) != len(keys):
            raise ValueError("同一同步批次中包含重复 external_id")
        return self

__all__ = ['HealthConnectRecordIn', 'HealthConnectSyncBatch']
