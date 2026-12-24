"""用药相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：MedicinePlanAdd、MedicinePlanUpdate、MedicineIntakeAdd、ReminderSubscribe。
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


class MedicinePlanAdd(BaseModel):
    """药品计划新增数据模型：药品计划新增。"""
    medicine_name: str = Field(min_length=1, max_length=50)
    dosage: Optional[str] = Field(default=None, max_length=30)
    frequency: Literal["daily", "every_other_day", "weekly", "custom"] = "daily"
    times: list[str] = Field(min_length=1, max_length=8)
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    start_date: date = Field(default_factory=date.today)
    end_date: Optional[date] = None
    is_active: bool = True
    stock_quantity: Optional[float] = Field(default=None, ge=0, le=100000, allow_inf_nan=False)
    stock_unit: Optional[StockUnit] = None
    low_stock_threshold: Optional[float] = Field(default=None, ge=0, le=100000, allow_inf_nan=False)

    @field_validator("times")
    @classmethod
    def validate_times(cls, values):
        """校验时间。

        参数：
            values：待写入字段字典。

        返回：
            返回校验/规范化结果，不合法时抛出 ValueError。

        异常：
            ValueError：服药时间格式必须为 HH:MM。
            ValueError：服药时间只能精确到分钟。
        """
        normalized = []
        for value in values:
            try:
                parsed = time.fromisoformat(value)
            except ValueError as exc:
                raise ValueError("服药时间格式必须为 HH:MM") from exc
            if parsed.second or parsed.microsecond:
                raise ValueError("服药时间只能精确到分钟")
            normalized.append(parsed.strftime("%H:%M"))
        return sorted(set(normalized))

    @field_validator("weekdays")
    @classmethod
    def validate_weekdays(cls, values):
        """校验工作日。

        参数：
            values：待写入字段字典。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：weekdays 仅支持1-7（周一至周日）。
        """
        if any(value < 1 or value > 7 for value in values):
            raise ValueError("weekdays 仅支持1-7（周一至周日）")
        return sorted(set(values))

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_plan_dates(cls, value):
        """校验计划日期。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：用药计划开始日期不能早于一年前。
            ValueError：用药计划日期不能超过未来一年。
        """
        if value is None:
            return value
        if value < date.today() - timedelta(days=366):
            raise ValueError("用药计划开始日期不能早于一年前")
        if value > date.today() + timedelta(days=366):
            raise ValueError("用药计划日期不能超过未来一年")
        return value

    @model_validator(mode="after")
    def validate_date_span(self):
        """校验日期跨度。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：单次用药计划跨度不能超过一年。
        """
        if self.end_date and (self.end_date - self.start_date).days > 366:
            raise ValueError("单次用药计划跨度不能超过一年")
        return self

    @model_validator(mode="after")
    def validate_schedule(self):
        """校验计划。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：按周计划必须提供 weekdays。
            ValueError：结束日期不能早于开始日期。
            ValueError：填写库存单位或低库存阈值时，也必须填写 stock_quantity。
            ValueError：记录库存时必须指定 stock_unit。
        """
        if self.frequency in {"weekly", "custom"} and not self.weekdays:
            raise ValueError("按周计划必须提供 weekdays")
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("结束日期不能早于开始日期")
        if self.stock_quantity is None and (self.stock_unit is not None or self.low_stock_threshold is not None):
            raise ValueError("填写库存单位或低库存阈值时，也必须填写 stock_quantity")
        if self.stock_quantity is not None and self.stock_unit is None:
            raise ValueError("记录库存时必须指定 stock_unit")
        return self

    def plan_values(self) -> dict:
        """计划数值。

        返回：
            dict：包含 medicine_name、dosage、frequency、times_json、weekdays_json、start_date、end_date、is_active、stock_quantity、stock_unit 等 字段的字典。
        """
        return {
            "medicine_name": self.medicine_name,
            "dosage": self.dosage,
            "frequency": self.frequency,
            "times_json": self.times,
            "weekdays_json": self.weekdays,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "is_active": self.is_active,
            "stock_quantity": self.stock_quantity,
            "stock_unit": self.stock_unit,
            "low_stock_threshold": self.low_stock_threshold,
        }


class MedicinePlanUpdate(BaseModel):
    """药品计划更新数据模型：药品计划更新。"""
    medicine_name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    dosage: Optional[str] = Field(default=None, max_length=30)
    frequency: Optional[Literal["daily", "every_other_day", "weekly", "custom"]] = None
    times: Optional[list[str]] = Field(default=None, min_length=1, max_length=8)
    weekdays: Optional[list[int]] = Field(default=None, max_length=7)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_active: Optional[bool] = None
    stock_quantity: Optional[float] = Field(default=None, ge=0, le=100000, allow_inf_nan=False)
    stock_unit: Optional[StockUnit] = None
    low_stock_threshold: Optional[float] = Field(default=None, ge=0, le=100000, allow_inf_nan=False)

    @field_validator("times")
    @classmethod
    def validate_times(cls, values):
        """校验时间。

        参数：
            values：待写入字段字典。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        if values is None:
            return values
        return MedicinePlanAdd.validate_times(values)

    @field_validator("weekdays")
    @classmethod
    def validate_weekdays(cls, values):
        """校验工作日。

        参数：
            values：待写入字段字典。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        if values is None:
            return values
        return MedicinePlanAdd.validate_weekdays(values)

    def plan_values(self) -> dict:
        """计划数值。

        返回：
            dict：处理后的 values（计划数值 的结果）。
        """
        values = self.model_dump(exclude_unset=True)
        if "times" in values:
            values["times_json"] = values.pop("times")
        if "weekdays" in values:
            values["weekdays_json"] = values.pop("weekdays")
        return values


class MedicineIntakeAdd(BaseModel):
    """药品摄入新增数据模型：药品摄入新增。"""
    plan_id: int = Field(gt=0)
    scheduled_time: datetime
    taken_time: Optional[datetime] = None
    status: Literal["taken", "missed", "skipped"]
    quantity_used: Optional[float] = Field(default=None, gt=0, le=1000, allow_inf_nan=False)

    _scheduled_past = field_validator("scheduled_time")(validate_past_datetime)
    _taken_past = field_validator("taken_time")(validate_past_datetime)

    @model_validator(mode="after")
    def validate_taken(self):
        """校验已服用。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：实际服药时间不能早于计划时间。
        """
        if self.status == "taken" and self.taken_time and self.taken_time < self.scheduled_time:
            raise ValueError("实际服药时间不能早于计划时间")
        return self


class ReminderSubscribe(BaseModel):
    """提醒Subscribe数据模型：提醒订阅。"""
    template_id: str = Field(min_length=1, max_length=100)
    status: Literal["active", "disabled"] = "active"
    # 微信订阅授权按次消费；客户端不得自行申请多次发送额度。
    remaining_count: int = Field(default=1, ge=0, le=1)

__all__ = ['MedicinePlanAdd', 'MedicinePlanUpdate', 'MedicineIntakeAdd', 'ReminderSubscribe']
