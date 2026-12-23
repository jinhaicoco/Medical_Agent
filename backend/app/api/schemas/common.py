from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from datetime import timezone as dt_timezone
from typing import Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator


MeasurePeriod = Literal["空腹", "餐前", "餐后2h", "睡前", "随机"]


MealType = Literal["早餐", "午餐", "晚餐", "加餐"]


Intensity = Literal["低", "中", "高", "轻度", "中等", "剧烈", "low", "medium", "high"]


StockUnit = Literal["片", "粒", "剂", "ml", "盒", "支", "单位"]


WearableRecordType = Literal[
    "steps_daily", "heart_rate", "sleep", "weight", "active_calories_daily"
]


def validate_password(value: str) -> str:
    if len(value) < 6 or len(value.encode("utf-8")) > 72:
        raise ValueError("密码长度需为6-72字节")
    if not value.strip() or any(character.isspace() for character in value):
        raise ValueError("密码不能包含空白字符")
    return value


def validate_phone(value: Optional[str]) -> Optional[str]:
    if value is None or value == "":
        return None
    value = value.strip()
    if not re.fullmatch(r"1[3-9]\d{9}", value):
        raise ValueError("请输入有效的11位手机号")
    return value


def validate_past_datetime(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone().replace(tzinfo=None)
    if value > datetime.now():
        raise ValueError("记录时间不能晚于当前时间")
    return value


def _clock_values(values: list[str]) -> list[str]:
    normalized = []
    for value in values:
        try:
            parsed = time.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("时间格式必须为 HH:MM") from exc
        normalized.append(parsed.strftime("%H:%M"))
    return sorted(set(normalized))

__all__ = ['MeasurePeriod', 'MealType', 'Intensity', 'StockUnit', 'WearableRecordType', 'validate_password', 'validate_phone', 'validate_past_datetime']
