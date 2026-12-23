from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import HTTPException, Request

from app.config.config import settings
from app.db.models import Gender, User


def get_client_ip(request: Request) -> str:
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded[:45]
    return request.client.host if request.client else "unknown"


def parse_date_range(
    start: Optional[date],
    end: Optional[date],
    default_days: int = 7,
    max_days: int = 366,
) -> tuple[datetime, datetime]:
    if start is None and end is None:
        end_date = date.today()
        start_date = end_date - timedelta(days=default_days - 1)
    elif start is None:
        end_date = end
        start_date = end_date - timedelta(days=default_days - 1)
    elif end is None:
        start_date = start
        end_date = start + timedelta(days=default_days - 1)
    else:
        start_date, end_date = start, end
    if start_date > end_date:
        raise HTTPException(status_code=422, detail="start 不能晚于 end")
    if (end_date - start_date).days + 1 > max_days:
        raise HTTPException(status_code=422, detail=f"日期范围不能超过{max_days}天")
    return (
        datetime.combine(start_date, time.min),
        datetime.combine(end_date + timedelta(days=1), time.min),
    )


def optional_date_range(
    start: Optional[date], end: Optional[date], max_days: int = 3660
) -> tuple[Optional[datetime], Optional[datetime]]:
    if start is None and end is None:
        return None, None
    if start is not None and end is None:
        end = date.today()
    elif end is not None and start is None:
        start = end - timedelta(days=6)
    return parse_date_range(start, end, default_days=7, max_days=max_days)


def user_payload(user: User) -> dict:
    gender = None
    if getattr(user, "gender_known", False):
        gender = {Gender.Male: 1, Gender.FeMale: 0}.get(user.gender)
    height = user.height
    weight = user.weight
    bmi = round(weight / ((height / 100) ** 2), 1) if height and weight else None
    return {
        "id": user.id,
        "username": user.username,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url,
        "phone": user.phone,
        "age": user.age if getattr(user, "age_known", False) and user.age else None,
        "gender": gender,
        "height": height,
        "weight": weight,
        "bmi": bmi,
        "diabetes_type": user.diabetes_type,
        "diagnosis_year": user.diagnosis_year,
        "target_glucose_min": user.target_glucose_min,
        "target_glucose_max": user.target_glucose_max,
        "privacy_accepted_at": user.privacy_accepted_at,
        "created_at": user.created_at,
    }
