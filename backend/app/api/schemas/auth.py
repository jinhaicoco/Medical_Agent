from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from datetime import timezone as dt_timezone
from typing import Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas.common import *  # noqa: F401,F403
from app.api.schemas.common import _clock_values  # noqa: F401


class UserRegister(BaseModel):
    username: str = Field(min_length=3, max_length=20, pattern=r"^[\w\u4e00-\u9fa5]+$")
    password: str = Field(min_length=6, max_length=72)
    age: Optional[int] = Field(default=None, ge=0, le=120)
    gender: Optional[int] = Field(default=None, ge=0, le=1)
    privacy_accepted: bool = False

    _password = field_validator("password")(validate_password)

    @field_validator("age")
    @classmethod
    def normalize_age(cls, value):
        return value if value and value > 0 else None


class ChangePassword(BaseModel):
    old_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=6, max_length=72)

    _new_password = field_validator("new_password")(validate_password)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=4096)


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = Field(default=None, max_length=4096)


class WechatLogin(BaseModel):
    code: str = Field(min_length=1, max_length=128)


class WechatPhoneLogin(BaseModel):
    code: str = Field(min_length=1, max_length=512)
    # Optional wx.login code; when present the openid is bound to the account.
    wechat_code: Optional[str] = Field(default=None, min_length=1, max_length=128)


class DeleteAccount(BaseModel):
    password: Optional[str] = Field(default=None, min_length=1, max_length=72)
    wechat_code: Optional[str] = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def validate_reauth(self):
        if bool(self.password) == bool(self.wechat_code):
            raise ValueError("密码或微信 code 必须且只能提供一种")
        return self

__all__ = ['UserRegister', 'ChangePassword', 'RefreshRequest', 'LogoutRequest', 'WechatLogin', 'WechatPhoneLogin', 'DeleteAccount']
