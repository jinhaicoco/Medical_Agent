from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from datetime import timezone as dt_timezone
from typing import Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas.common import *  # noqa: F401,F403
from app.api.schemas.common import _clock_values  # noqa: F401


class AdminArticleCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    category: str = Field(min_length=1, max_length=30)
    cover_url: Optional[str] = Field(default=None, max_length=255)
    summary: Optional[str] = Field(default=None, max_length=500)
    content: Optional[str] = Field(default=None, max_length=200000)
    author: Optional[str] = Field(default=None, max_length=50)
    tags: Optional[str] = Field(default=None, max_length=255)
    status: int = Field(default=0, ge=0, le=2)
    published_at: Optional[datetime] = None


class AdminArticleUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=150)
    category: Optional[str] = Field(default=None, min_length=1, max_length=30)
    cover_url: Optional[str] = Field(default=None, max_length=255)
    summary: Optional[str] = Field(default=None, max_length=500)
    content: Optional[str] = Field(default=None, max_length=200000)
    author: Optional[str] = Field(default=None, max_length=50)
    tags: Optional[str] = Field(default=None, max_length=255)
    status: Optional[int] = Field(default=None, ge=0, le=2)
    published_at: Optional[datetime] = None


class AdminBannerCreate(BaseModel):
    position: int = Field(default=1, ge=1, le=3)
    title: str = Field(min_length=1, max_length=100)
    image_url: str = Field(min_length=1, max_length=255)
    link_type: int = Field(default=1, ge=1, le=4)
    link_value: Optional[str] = Field(default=None, max_length=255)
    sort_no: int = Field(default=0, ge=0, le=255)
    status: int = Field(default=1, ge=0, le=1)
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None

    @model_validator(mode="after")
    def validate_window(self):
        if self.start_at and self.end_at and self.end_at < self.start_at:
            raise ValueError("结束时间不能早于开始时间")
        return self


class AdminBannerUpdate(BaseModel):
    position: Optional[int] = Field(default=None, ge=1, le=3)
    title: Optional[str] = Field(default=None, min_length=1, max_length=100)
    image_url: Optional[str] = Field(default=None, min_length=1, max_length=255)
    link_type: Optional[int] = Field(default=None, ge=1, le=4)
    link_value: Optional[str] = Field(default=None, max_length=255)
    sort_no: Optional[int] = Field(default=None, ge=0, le=255)
    status: Optional[int] = Field(default=None, ge=0, le=1)
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None


class AdminTipCreate(BaseModel):
    tip_content: str = Field(min_length=1, max_length=500)
    category: str = Field(default="日常", min_length=1, max_length=30)
    tip_date: Optional[date] = None
    weight: int = Field(default=1, ge=0, le=100000)
    status: int = Field(default=1, ge=0, le=1)


class AdminTipUpdate(BaseModel):
    tip_content: Optional[str] = Field(default=None, min_length=1, max_length=500)
    category: Optional[str] = Field(default=None, min_length=1, max_length=30)
    tip_date: Optional[date] = None
    weight: Optional[int] = Field(default=None, ge=0, le=100000)
    status: Optional[int] = Field(default=None, ge=0, le=1)


class AdminFaqCreate(BaseModel):
    question: str = Field(min_length=1, max_length=200)
    answer: Optional[str] = Field(default=None, max_length=10000)
    category: str = Field(default="通用", min_length=1, max_length=30)
    hot_score: int = Field(default=0, ge=0, le=1000000)
    status: int = Field(default=1, ge=0, le=1)


class AdminFaqUpdate(BaseModel):
    question: Optional[str] = Field(default=None, min_length=1, max_length=200)
    answer: Optional[str] = Field(default=None, max_length=10000)
    category: Optional[str] = Field(default=None, min_length=1, max_length=30)
    hot_score: Optional[int] = Field(default=None, ge=0, le=1000000)
    status: Optional[int] = Field(default=None, ge=0, le=1)


class AdminDictionaryCreate(BaseModel):
    dict_type: str = Field(min_length=1, max_length=50)
    dict_key: str = Field(min_length=1, max_length=50)
    dict_value: str = Field(min_length=1, max_length=100)
    sort_no: int = Field(default=0, ge=0, le=1000000)
    remark: Optional[str] = Field(default=None, max_length=255)
    status: int = Field(default=1, ge=0, le=1)


class AdminDictionaryUpdate(BaseModel):
    dict_value: Optional[str] = Field(default=None, min_length=1, max_length=100)
    sort_no: Optional[int] = Field(default=None, ge=0, le=1000000)
    remark: Optional[str] = Field(default=None, max_length=255)
    status: Optional[int] = Field(default=None, ge=0, le=1)


class AdminCouponTemplateCreate(BaseModel):
    coupon_name: str = Field(min_length=1, max_length=100)
    coupon_type: int = Field(ge=1, le=3)
    threshold_amount: float = Field(default=0, ge=0, allow_inf_nan=False)
    discount_amount: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    discount_rate: Optional[float] = Field(default=None, gt=0, lt=1, allow_inf_nan=False)
    valid_days: int = Field(default=30, ge=1, le=3650)
    total_qty: int = Field(default=0, ge=0, le=10000000)
    per_limit: int = Field(default=1, ge=1, le=100)
    scope: int = Field(default=1, ge=1, le=3)
    status: int = Field(default=1, ge=0, le=1)
    start_at: datetime
    end_at: datetime

    @model_validator(mode="after")
    def validate_template(self):
        if self.end_at < self.start_at:
            raise ValueError("优惠券结束时间不能早于开始时间")
        if self.coupon_type == 2:
            if self.discount_rate is None:
                raise ValueError("折扣券需要 discount_rate")
        elif self.discount_amount is None:
            raise ValueError("满减/立减券需要 discount_amount")
        return self


class AdminCouponTemplateUpdate(BaseModel):
    coupon_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    threshold_amount: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    discount_amount: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    discount_rate: Optional[float] = Field(default=None, gt=0, lt=1, allow_inf_nan=False)
    valid_days: Optional[int] = Field(default=None, ge=1, le=3650)
    total_qty: Optional[int] = Field(default=None, ge=0, le=10000000)
    per_limit: Optional[int] = Field(default=None, ge=1, le=100)
    scope: Optional[int] = Field(default=None, ge=1, le=3)
    status: Optional[int] = Field(default=None, ge=0, le=1)
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None


class AdminFeedbackReply(BaseModel):
    reply: str = Field(min_length=1, max_length=1000)

    @field_validator("reply")
    @classmethod
    def strip_reply(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("回复内容不能为空")
        return value

__all__ = ['AdminArticleCreate', 'AdminArticleUpdate', 'AdminBannerCreate', 'AdminBannerUpdate', 'AdminTipCreate', 'AdminTipUpdate', 'AdminFaqCreate', 'AdminFaqUpdate', 'AdminDictionaryCreate', 'AdminDictionaryUpdate', 'AdminCouponTemplateCreate', 'AdminCouponTemplateUpdate', 'AdminFeedbackReply']
