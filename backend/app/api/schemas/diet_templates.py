from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from datetime import timezone as dt_timezone
from typing import Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas.common import *  # noqa: F401,F403
from app.api.schemas.common import _clock_values  # noqa: F401


class DietTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    meal_type: MealType
    food_content: str = Field(min_length=1, max_length=1000)
    calories: Optional[float] = Field(default=None, ge=0, le=10000, allow_inf_nan=False)
    carbohydrate: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    protein: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    fat: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    fiber: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    sugar: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    remark: Optional[str] = Field(default=None, max_length=500)

    @field_validator("name", "food_content")
    @classmethod
    def strip_required_text(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("内容不能为空")
        return value

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value):
        return value.strip() or None if value is not None else None


class DietTemplateUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    meal_type: Optional[MealType] = None
    food_content: Optional[str] = Field(default=None, min_length=1, max_length=1000)
    calories: Optional[float] = Field(default=None, ge=0, le=10000, allow_inf_nan=False)
    carbohydrate: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    protein: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    fat: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    fiber: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    sugar: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    remark: Optional[str] = Field(default=None, max_length=500)

    @field_validator("name", "food_content")
    @classmethod
    def strip_optional_text(cls, value):
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("内容不能为空")
        return value

    @field_validator("remark")
    @classmethod
    def strip_optional_remark(cls, value):
        return value.strip() or None if value is not None else None


class DietTemplateFromRecord(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value):
        return value.strip() or None if value is not None else None


class DietTemplateUse(BaseModel):
    meal_type: Optional[MealType] = None
    meal_time: Optional[datetime] = None
    remark: Optional[str] = Field(default=None, max_length=500)

    _past_time = field_validator("meal_time")(validate_past_datetime)

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value):
        return value.strip() or None if value is not None else None

__all__ = ['DietTemplateCreate', 'DietTemplateUpdate', 'DietTemplateFromRecord', 'DietTemplateUse']
