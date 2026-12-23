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
    glucose_value: float = Field(ge=0.1, le=33.3, allow_inf_nan=False)
    measure_period: MeasurePeriod
    remark: Optional[str] = Field(default=None, max_length=500)
    record_time: Optional[datetime] = None

    _past_time = field_validator("record_time")(validate_past_datetime)

    @field_validator("measure_period", mode="before")
    @classmethod
    def normalize_period(cls, value):
        aliases = {"餐后两小时": "餐后2h", "餐后2小时": "餐后2h", "早餐后2小时": "餐后2h"}
        return aliases.get(value, value)


class GlucoseUpdate(BaseModel):
    glucose_value: Optional[float] = Field(default=None, ge=0.1, le=33.3, allow_inf_nan=False)
    measure_period: Optional[MeasurePeriod] = None
    remark: Optional[str] = Field(default=None, max_length=500)
    record_time: Optional[datetime] = None

    _past_time = field_validator("record_time")(validate_past_datetime)

    @field_validator("measure_period", mode="before")
    @classmethod
    def normalize_period(cls, value):
        aliases = {"餐后两小时": "餐后2h", "餐后2小时": "餐后2h", "早餐后2小时": "餐后2h"}
        return aliases.get(value, value)


class DietAdd(BaseModel):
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
    sport_type: str = Field(min_length=1, max_length=30)
    duration: int = Field(ge=1, le=600)
    intensity: Optional[Intensity] = None
    remark: Optional[str] = Field(default=None, max_length=500)
    sport_time: Optional[datetime] = None

    _past_time = field_validator("sport_time")(validate_past_datetime)


class SportUpdate(BaseModel):
    sport_type: Optional[str] = Field(default=None, min_length=1, max_length=30)
    duration: Optional[int] = Field(default=None, ge=1, le=600)
    intensity: Optional[Intensity] = None
    remark: Optional[str] = Field(default=None, max_length=500)
    sport_time: Optional[datetime] = None

    _past_time = field_validator("sport_time")(validate_past_datetime)


class MedicineAdd(BaseModel):
    medicine_name: str = Field(min_length=1, max_length=50)
    dosage: Optional[str] = Field(default=None, max_length=30)
    is_taken: bool = True
    remark: Optional[str] = Field(default=None, max_length=500)
    take_time: Optional[datetime] = None

    _past_time = field_validator("take_time")(validate_past_datetime)


class MedicineUpdate(BaseModel):
    medicine_name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    dosage: Optional[str] = Field(default=None, max_length=30)
    is_taken: Optional[bool] = None
    remark: Optional[str] = Field(default=None, max_length=500)
    take_time: Optional[datetime] = None

    _past_time = field_validator("take_time")(validate_past_datetime)


class MedicineTakenUpdate(BaseModel):
    is_taken: bool


class WeRunData(BaseModel):
    code: str = Field(min_length=1, max_length=128)
    encryptedData: str = Field(min_length=1, max_length=10000)
    iv: str = Field(min_length=1, max_length=128)


class HealthObservationCreate(BaseModel):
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
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def validate_payload(self):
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
    quantity: float = Field(gt=0, le=100000, allow_inf_nan=False)
    unit: Optional[StockUnit] = None
    note: Optional[str] = Field(default=None, max_length=300)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value):
        return value.strip() or None if value is not None else None

__all__ = ['GlucoseAdd', 'GlucoseUpdate', 'DietAdd', 'DietUpdate', 'SportAdd', 'SportUpdate', 'MedicineAdd', 'MedicineUpdate', 'MedicineTakenUpdate', 'WeRunData', 'HealthObservationCreate', 'MedicineStockRestock']
