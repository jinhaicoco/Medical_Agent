"""认证相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：UserRegister、ChangePassword、RefreshRequest、LogoutRequest、WechatLogin、WechatPhoneLogin、DeleteAccount。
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


class UserRegister(BaseModel):
    """用户注册数据模型：用户注册。"""
    username: str = Field(min_length=3, max_length=20, pattern=r"^[\w\u4e00-\u9fa5]+$")
    password: str = Field(min_length=6, max_length=72)
    age: Optional[int] = Field(default=None, ge=0, le=120)
    gender: Optional[int] = Field(default=None, ge=0, le=1)
    privacy_accepted: bool = False

    _password = field_validator("password")(validate_password)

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


class ChangePassword(BaseModel):
    """变更密码数据模型：变更密码。"""
    old_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=6, max_length=72)

    _new_password = field_validator("new_password")(validate_password)


class RefreshRequest(BaseModel):
    """刷新请求数据模型：刷新请求。"""
    refresh_token: str = Field(min_length=20, max_length=4096)


class LogoutRequest(BaseModel):
    """Logout请求数据模型：退出登录请求。"""
    refresh_token: Optional[str] = Field(default=None, max_length=4096)


class WechatLogin(BaseModel):
    """微信登录数据模型：微信登录。"""
    code: str = Field(min_length=1, max_length=128)


class WechatPhoneLogin(BaseModel):
    """微信手机号登录数据模型：微信手机号登录。"""
    code: str = Field(min_length=1, max_length=512)
    # Optional wx.login code; when present the openid is bound to the account.
    wechat_code: Optional[str] = Field(default=None, min_length=1, max_length=128)


class DeleteAccount(BaseModel):
    """删除账户数据模型：删除账户。"""
    password: Optional[str] = Field(default=None, min_length=1, max_length=72)
    wechat_code: Optional[str] = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def validate_reauth(self):
        """校验重新认证。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：密码或微信 code 必须且只能提供一种。
        """
        if bool(self.password) == bool(self.wechat_code):
            raise ValueError("密码或微信 code 必须且只能提供一种")
        return self

__all__ = ['UserRegister', 'ChangePassword', 'RefreshRequest', 'LogoutRequest', 'WechatLogin', 'WechatPhoneLogin', 'DeleteAccount']
