"""健康记录相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：GlucoseAdd、GlucoseUpdate、DietAdd、DietUpdate、SportAdd、SportUpdate、MedicineAdd、MedicineUpdate、MedicineTakenUpdate、WeRunData、HealthObservationCreate、MedicineStockRestock。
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


class GlucoseAdd(BaseModel):
    """血糖新增数据模型：血糖新增。"""
    glucose_value: float = Field(ge=0.1, le=33.3, allow_inf_nan=False)
    measure_period: MeasurePeriod
    remark: Optional[str] = Field(default=None, max_length=500)
    record_time: Optional[datetime] = None

    _past_time = field_validator("record_time")(validate_past_datetime)

    @field_validator("measure_period", mode="before")
    @classmethod
    def normalize_period(cls, value):
        """规范化时段。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        aliases = {"餐后两小时": "餐后2h", "餐后2小时": "餐后2h", "早餐后2小时": "餐后2h"}
        return aliases.get(value, value)


class GlucoseUpdate(BaseModel):
    """血糖更新数据模型：血糖更新。"""
    glucose_value: Optional[float] = Field(default=None, ge=0.1, le=33.3, allow_inf_nan=False)
    measure_period: Optional[MeasurePeriod] = None
    remark: Optional[str] = Field(default=None, max_length=500)
    record_time: Optional[datetime] = None

    _past_time = field_validator("record_time")(validate_past_datetime)

    @field_validator("measure_period", mode="before")
    @classmethod
    def normalize_period(cls, value):
        """规范化时段。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        aliases = {"餐后两小时": "餐后2h", "餐后2小时": "餐后2h", "早餐后2小时": "餐后2h"}
        return aliases.get(value, value)


class DietAdd(BaseModel):
    """饮食新增数据模型：饮食新增。"""
    meal_type: MealType
    food_content: str = Field(min_length=1, max_length=1000)
    calories: Optional[float] = Field(default=None, ge=0, le=10000, allow_inf_nan=False)
    carbohydrate: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    protein: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    fat: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    fiber: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    sugar: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    remark: Optional[str] = Field(default=None, max_length=500)
    meal_time: Optional[datetime] = None

    _past_time = field_validator("meal_time")(validate_past_datetime)


class DietUpdate(BaseModel):
    """饮食更新数据模型：饮食更新。"""
    meal_type: Optional[MealType] = None
    food_content: Optional[str] = Field(default=None, min_length=1, max_length=1000)
    calories: Optional[float] = Field(default=None, ge=0, le=10000, allow_inf_nan=False)
    carbohydrate: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    protein: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    fat: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    fiber: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    sugar: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    remark: Optional[str] = Field(default=None, max_length=500)
    meal_time: Optional[datetime] = None

    _past_time = field_validator("meal_time")(validate_past_datetime)


class SportAdd(BaseModel):
    """运动新增数据模型：运动新增。"""
    sport_type: str = Field(min_length=1, max_length=30)
    duration: int = Field(ge=1, le=600)
    intensity: Optional[Intensity] = None
    remark: Optional[str] = Field(default=None, max_length=500)
    sport_time: Optional[datetime] = None

    _past_time = field_validator("sport_time")(validate_past_datetime)


class SportUpdate(BaseModel):
    """运动更新数据模型：运动更新。"""
    sport_type: Optional[str] = Field(default=None, min_length=1, max_length=30)
    duration: Optional[int] = Field(default=None, ge=1, le=600)
    intensity: Optional[Intensity] = None
    remark: Optional[str] = Field(default=None, max_length=500)
    sport_time: Optional[datetime] = None

    _past_time = field_validator("sport_time")(validate_past_datetime)


class MedicineAdd(BaseModel):
    """药品新增数据模型：药品新增。"""
    medicine_name: str = Field(min_length=1, max_length=50)
    dosage: Optional[str] = Field(default=None, max_length=30)
    is_taken: bool = True
    remark: Optional[str] = Field(default=None, max_length=500)
    take_time: Optional[datetime] = None

    _past_time = field_validator("take_time")(validate_past_datetime)


class MedicineUpdate(BaseModel):
    """药品更新数据模型：药品更新。"""
    medicine_name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    dosage: Optional[str] = Field(default=None, max_length=30)
    is_taken: Optional[bool] = None
    remark: Optional[str] = Field(default=None, max_length=500)
    take_time: Optional[datetime] = None

    _past_time = field_validator("take_time")(validate_past_datetime)


class MedicineTakenUpdate(BaseModel):
    """药品已服用更新数据模型：药品已服用更新。"""
    is_taken: bool


class WeRunData(BaseModel):
    """WeRun数据数据模型：We执行数据。"""
    code: str = Field(min_length=1, max_length=128)
    encryptedData: str = Field(min_length=1, max_length=10000)
    iv: str = Field(min_length=1, max_length=128)


class HealthObservationCreate(BaseModel):
    """健康观测记录创建数据模型：健康检查观测记录创建。"""
    kind: Literal["weight", "blood_pressure", "sleep", "symptom"]
    value: Optional[float] = Field(default=None, allow_inf_nan=False)
    systolic: Optional[int] = None
    diastolic: Optional[int] = None
    text: Optional[str] = Field(default=None, min_length=1, max_length=1000)
    observed_at: Optional[datetime] = None
    remark: Optional[str] = Field(default=None, max_length=500)

    _past_time = field_validator("observed_at")(validate_past_datetime)

    @field_validator("text", "remark")
    @classmethod
    def strip_optional_text(cls, value):
        """去除可选文本。

        参数：
            value：字段值。

        返回：
            bool：条件成立返回 True，否则返回 False。
        """
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def validate_payload(self):
        """校验数据。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：体重需在20-300 kg之间。
            ValueError：体重记录只需要 value 字段。
            ValueError：睡眠时长需在0-24小时之间。
            ValueError：睡眠记录只需要 value 字段。
            ValueError：血压记录需要 systolic 和 diastolic。
            ValueError：血压数值超出允许范围。
            ValueError：收缩压需高于舒张压。
            ValueError：血压记录不接受 value/text 字段。
            ValueError：症状记录需要 text 字段。
            ValueError：症状记录不接受数值字段。
        """
        if self.kind == "weight":
            if self.value is None or not 20 <= self.value <= 300:
                raise ValueError("体重需在20-300 kg之间")
            if any(item is not None for item in (self.systolic, self.diastolic, self.text)):
                raise ValueError("体重记录只需要 value 字段")
        elif self.kind == "sleep":
            if self.value is None or not 0 <= self.value <= 24:
                raise ValueError("睡眠时长需在0-24小时之间")
            if any(item is not None for item in (self.systolic, self.diastolic, self.text)):
                raise ValueError("睡眠记录只需要 value 字段")
        elif self.kind == "blood_pressure":
            if self.systolic is None or self.diastolic is None:
                raise ValueError("血压记录需要 systolic 和 diastolic")
            if not 40 <= self.systolic <= 300 or not 20 <= self.diastolic <= 200:
                raise ValueError("血压数值超出允许范围")
            if self.systolic <= self.diastolic:
                raise ValueError("收缩压需高于舒张压")
            if self.value is not None or self.text is not None:
                raise ValueError("血压记录不接受 value/text 字段")
        elif self.kind == "symptom":
            if self.text is None:
                raise ValueError("症状记录需要 text 字段")
            if any(item is not None for item in (self.value, self.systolic, self.diastolic)):
                raise ValueError("症状记录不接受数值字段")
        return self

    def record_values(self) -> dict:
        """记录数值。

        返回：
            dict：包含 kind、value、systolic、diastolic、value_text、unit、observed_at、remark 字段的字典。
        """
        unit = {
            "weight": "kg",
            "sleep": "hours",
            "blood_pressure": "mmHg",
            "symptom": None,
        }[self.kind]
        return {
            "kind": self.kind,
            "value": self.value,
            "systolic": self.systolic,
            "diastolic": self.diastolic,
            "value_text": self.text,
            "unit": unit,
            "observed_at": self.observed_at or datetime.now(),
            "remark": self.remark,
        }


class MedicineStockRestock(BaseModel):
    """药品库存Restock数据模型：药品库存补货。"""
    quantity: float = Field(gt=0, le=100000, allow_inf_nan=False)
    unit: Optional[StockUnit] = None
    note: Optional[str] = Field(default=None, max_length=300)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value):
        """去除备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

__all__ = ['GlucoseAdd', 'GlucoseUpdate', 'DietAdd', 'DietUpdate', 'SportAdd', 'SportUpdate', 'MedicineAdd', 'MedicineUpdate', 'MedicineTakenUpdate', 'WeRunData', 'HealthObservationCreate', 'MedicineStockRestock']
