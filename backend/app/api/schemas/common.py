"""公共响应相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。
"""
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
    """校验密码。

    参数：
        value (str)：字段值。

    返回：
        str：变量 value 的值。

    异常：
        ValueError：密码长度需为6-72字节。
        ValueError：密码不能包含空白字符。
    """
    if len(value) < 6 or len(value.encode("utf-8")) > 72:
        raise ValueError("密码长度需为6-72字节")
    if not value.strip() or any(character.isspace() for character in value):
        raise ValueError("密码不能包含空白字符")
    return value


def validate_phone(value: Optional[str]) -> Optional[str]:
    """校验手机号。

    参数：
        value (Optional[str])：字段值。

    返回：
        Optional[str]：变量 value 的值。

    异常：
        ValueError：请输入有效的11位手机号。
    """
    if value is None or value == "":
        return None
    value = value.strip()
    if not re.fullmatch(r"1[3-9]\d{9}", value):
        raise ValueError("请输入有效的11位手机号")
    return value


def validate_past_datetime(value: Optional[datetime]) -> Optional[datetime]:
    """校验past日期时间。

    参数：
        value (Optional[datetime])：字段值。

    返回：
        Optional[datetime]：变量 value 的值。

    异常：
        ValueError：记录时间不能晚于当前时间。
    """
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone().replace(tzinfo=None)
    if value > datetime.now():
        raise ValueError("记录时间不能晚于当前时间")
    return value


def _clock_values(values: list[str]) -> list[str]:
    """时钟数值。

    参数：
        values (list[str])：待写入字段字典。

    返回：
        list[str]：`sorted` 的返回结果。

    异常：
        ValueError：时间格式必须为 HH:MM。
    """
    normalized = []
    for value in values:
        try:
            parsed = time.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("时间格式必须为 HH:MM") from exc
        normalized.append(parsed.strftime("%H:%M"))
    return sorted(set(normalized))

__all__ = ['MeasurePeriod', 'MealType', 'Intensity', 'StockUnit', 'WearableRecordType', 'validate_password', 'validate_phone', 'validate_past_datetime']
