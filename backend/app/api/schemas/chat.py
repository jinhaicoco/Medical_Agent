from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from datetime import timezone as dt_timezone
from typing import Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas.common import *  # noqa: F401,F403
from app.api.schemas.common import _clock_values  # noqa: F401


class ChatRequest(BaseModel):
    user_query: str = Field(min_length=1, max_length=4000)
    thread_id: Optional[str] = Field(default=None, min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class ChatFeedback(BaseModel):
    feedback: Literal[1, 2]


class ChatSessionRename(BaseModel):
    title: str = Field(min_length=1, max_length=100)


__all__ = ['ChatRequest', 'ChatFeedback', 'ChatSessionRename']
