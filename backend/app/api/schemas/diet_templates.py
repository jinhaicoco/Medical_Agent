"""饮食模板相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：DietTemplateCreate、DietTemplateUpdate、DietTemplateFromRecord、DietTemplateUse。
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


class DietTemplateCreate(BaseModel):
    """饮食模板创建数据模型：饮食模板创建。"""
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
        """去除必填文本。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：内容不能为空。
        """
        value = value.strip()
        if not value:
            raise ValueError("内容不能为空")
        return value

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value):
        """去除备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None


class DietTemplateUpdate(BaseModel):
    """饮食模板更新数据模型：饮食模板更新。"""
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
        """去除可选文本。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：内容不能为空。
        """
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("内容不能为空")
        return value

    @field_validator("remark")
    @classmethod
    def strip_optional_remark(cls, value):
        """去除可选备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None


class DietTemplateFromRecord(BaseModel):
    """饮食模板从记录数据模型：饮食模板从记录。"""
    name: Optional[str] = Field(default=None, min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value):
        """去除名称。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None


class DietTemplateUse(BaseModel):
    """饮食模板Use数据模型：饮食模板使用。"""
    meal_type: Optional[MealType] = None
    meal_time: Optional[datetime] = None
    remark: Optional[str] = Field(default=None, max_length=500)

    _past_time = field_validator("meal_time")(validate_past_datetime)

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value):
        """去除备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

__all__ = ['DietTemplateCreate', 'DietTemplateUpdate', 'DietTemplateFromRecord', 'DietTemplateUse']
