"""家庭相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：ContactAdd、ContactUpdate、BindAccept、FamilyPermissionUpdate。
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


class ContactAdd(BaseModel):
    """联系人新增数据模型：联系人新增。"""
    relation: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=20)
    phone: str = Field(min_length=11, max_length=20)

    _phone = field_validator("phone", mode="before")(validate_phone)


class ContactUpdate(BaseModel):
    """联系人更新数据模型：联系人更新。"""
    relation: Optional[str] = Field(default=None, min_length=1, max_length=20)
    name: Optional[str] = Field(default=None, min_length=1, max_length=20)
    phone: Optional[str] = Field(default=None, max_length=20)

    _phone = field_validator("phone")(validate_phone)


class BindAccept(BaseModel):
    """BindAccept数据模型：绑定接受。"""
    invite_code: str = Field(min_length=4, max_length=16, pattern=r"^[A-Za-z0-9]+$")


FamilyPermission = Literal["glucose", "diet", "sport", "medicine", "observations"]


class FamilyPermissionUpdate(BaseModel):
    """家庭权限更新数据模型：家庭权限更新。"""
    permissions: list[FamilyPermission] = Field(default_factory=list, max_length=5)
    expires_at: Optional[datetime] = None

    @field_validator("expires_at")
    @classmethod
    def validate_expiry(cls, value):
        """校验过期时间。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：共享权限到期时间必须晚于当前时间。
            ValueError：共享权限一次最多授权一年。
        """
        if value is not None:
            now = datetime.now(value.tzinfo) if value.tzinfo else datetime.now()
            if value <= now:
                raise ValueError("共享权限到期时间必须晚于当前时间")
            if value > now + timedelta(days=366):
                raise ValueError("共享权限一次最多授权一年")
            if value.tzinfo:
                value = value.astimezone().replace(tzinfo=None)
        return value

    @field_validator("permissions")
    @classmethod
    def normalize_permissions(cls, values):
        """规范化权限。

        参数：
            values：待写入字段字典。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return sorted(set(values))

__all__ = ['ContactAdd', 'ContactUpdate', 'BindAccept', 'FamilyPermission', 'FamilyPermissionUpdate']
