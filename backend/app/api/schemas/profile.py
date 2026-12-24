"""个人资料相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：TkUserRegister、TkProfileUpdate、UpdateProfile。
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


class TkUserRegister(BaseModel):
    """糖康用户注册数据模型：糖康用户注册。"""
    username: str = Field(min_length=3, max_length=50, pattern=r"^[\w\u4e00-\u9fa5]+$")
    phone: str = Field(min_length=11, max_length=20)
    password: str = Field(min_length=6, max_length=72)
    nickname: Optional[str] = Field(default=None, max_length=50)
    gender: int = Field(default=0, ge=0, le=2)
    birthday: Optional[date] = None

    _password = field_validator("password")(validate_password)
    _phone = field_validator("phone", mode="before")(validate_phone)

    @field_validator("nickname")
    @classmethod
    def strip_nickname(cls, value):
        """去除昵称。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None


class TkProfileUpdate(BaseModel):
    """糖康资料更新数据模型：糖康个人资料更新。"""
    nickname: Optional[str] = Field(default=None, min_length=1, max_length=50)
    avatar_url: Optional[str] = Field(default=None, max_length=255)
    # 旧版小程序只提交年龄，服务端换算为生日存储
    age: Optional[int] = Field(default=None, ge=0, le=120)
    gender: Optional[int] = Field(default=None, ge=0, le=2)
    birthday: Optional[date] = None
    height_cm: Optional[float] = Field(default=None, ge=50, le=250, allow_inf_nan=False)
    weight_kg: Optional[float] = Field(default=None, ge=10, le=300, allow_inf_nan=False)
    diabetes_type: Optional[int] = Field(default=None, ge=1, le=5)
    diagnosed_at: Optional[date] = None
    target_glucose_min: Optional[float] = Field(default=None, ge=0.5, le=40, allow_inf_nan=False)
    target_glucose_max: Optional[float] = Field(default=None, ge=0.5, le=40, allow_inf_nan=False)
    fasting_target_max: Optional[float] = Field(default=None, ge=0.5, le=40, allow_inf_nan=False)
    postprandial_target_max: Optional[float] = Field(default=None, ge=0.5, le=40, allow_inf_nan=False)
    hospital: Optional[str] = Field(default=None, max_length=100)
    doctor_name: Optional[str] = Field(default=None, max_length=50)
    allergy_history: Optional[str] = Field(default=None, max_length=255)
    medical_history: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_targets(self):
        """校验目标。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：血糖目标下限必须小于上限。
        """
        if (
            self.target_glucose_min is not None
            and self.target_glucose_max is not None
            and self.target_glucose_min >= self.target_glucose_max
        ):
            raise ValueError("血糖目标下限必须小于上限")
        return self


class UpdateProfile(BaseModel):
    """更新资料数据模型：更新个人资料。"""
    age: Optional[int] = Field(default=None, ge=0, le=120)
    gender: Optional[int] = Field(default=None, ge=0, le=1)
    nickname: Optional[str] = Field(default=None, min_length=1, max_length=50)
    avatar_url: Optional[str] = Field(default=None, max_length=500)
    phone: Optional[str] = Field(default=None, max_length=20)
    height: Optional[float] = Field(default=None, ge=50, le=250, allow_inf_nan=False)
    weight: Optional[float] = Field(default=None, ge=20, le=300, allow_inf_nan=False)
    diabetes_type: Optional[Literal["1型", "2型", "妊娠期", "其他"]] = None
    diagnosis_year: Optional[int] = Field(default=None, ge=1900, le=date.today().year)
    target_glucose_min: Optional[float] = Field(default=None, gt=0, le=20, allow_inf_nan=False)
    target_glucose_max: Optional[float] = Field(default=None, gt=0, le=30, allow_inf_nan=False)

    _phone = field_validator("phone")(validate_phone)

    @field_validator("age")
    @classmethod
    def normalize_age(cls, value):
        """规范化年龄。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value if value and value > 0 else None

    @field_validator("nickname", "avatar_url")
    @classmethod
    def empty_to_none(cls, value):
        """空为。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        if isinstance(value, str) and not value.strip():
            return None
        return value.strip() if isinstance(value, str) else value

    @field_validator("avatar_url")
    @classmethod
    def validate_avatar_url(cls, value):
        """校验头像地址。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：头像路径无效。
            ValueError：头像需为 HTTP(S) 地址或 /uploads/avatars/ 下的文件。
        """
        if value is None:
            return value
        if value.startswith("/uploads/avatars/"):
            filename = value.removeprefix("/uploads/avatars/")
            if not filename or "/" in filename or "\\" in filename or filename in {".", ".."}:
                raise ValueError("头像路径无效")
        elif not value.startswith(("https://", "http://")):
            raise ValueError("头像需为 HTTP(S) 地址或 /uploads/avatars/ 下的文件")
        return value

    @model_validator(mode="after")
    def validate_targets(self):
        """校验目标。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：血糖目标下限必须小于上限。
        """
        if self.target_glucose_min is not None and self.target_glucose_max is not None:
            if self.target_glucose_min >= self.target_glucose_max:
                raise ValueError("血糖目标下限必须小于上限")
        return self

__all__ = ['TkUserRegister', 'TkProfileUpdate', 'UpdateProfile']
