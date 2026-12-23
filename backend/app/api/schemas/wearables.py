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
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("timezone 必须是有效的 IANA 时区") from exc
        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def normalize_instant(cls, value):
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
        if value is None:
            return None
        if any(len(key) > 40 or len(content) > 120 for key, content in value.items()):
            raise ValueError("metadata 字段过长")
        return value

    @model_validator(mode="after")
    def validate_measurement(self):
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
    records: list[HealthConnectRecordIn] = Field(min_length=1, max_length=1000)
    app_version: Optional[str] = Field(default=None, max_length=40)

    @field_validator("app_version")
    @classmethod
    def strip_app_version(cls, value):
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def reject_duplicate_ids(self):
        keys = [(item.record_type, item.external_id) for item in self.records]
        if len(set(keys)) != len(keys):
            raise ValueError("同一同步批次中包含重复 external_id")
        return self

__all__ = ['HealthConnectRecordIn', 'HealthConnectSyncBatch']
