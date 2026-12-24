"""API 公共工具模块：提供统一响应结构、分页参数解析、时间处理等路由层通用辅助函数。
"""
from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import HTTPException, Request

from app.config.config import settings
from app.db.models import Gender, User


def get_client_ip(request: Request) -> str:
    """获取客户端IP。

    功能说明：获取客户端IP。

    参数：
        request（Request，请求）：请求对象。

    返回：
        str：函数处理结果。
    """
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
    """解析日期范围。

    功能说明：解析日期范围。

    参数：
        start（Optional[date]，date）：开始。
        end（Optional[date]，date）：结束。
        default_days（int）：天数。
        max_days（int）：天数。

    返回：
        tuple[datetime, datetime]（tupledatetimedatetime）：函数处理结果。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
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
    """可选日期范围。

    功能说明：可选日期范围。

    参数：
        start（Optional[date]，date）：开始。
        end（Optional[date]，date）：结束。
        max_days（int）：天数。

    返回：
        tuple[Optional[datetime], Optional[datetime]]（tuple可选datetime可选datetime）：函数处理结果。
    """
    if start is None and end is None:
        return None, None
    if start is not None and end is None:
        end = date.today()
    elif end is not None and start is None:
        start = end - timedelta(days=6)
    return parse_date_range(start, end, default_days=7, max_days=max_days)


def user_payload(user: User) -> dict:
    """用户数据。

    功能说明：用户数据。

    参数：
        user（User，用户）：当前用户对象。

    返回：
        dict：函数处理结果。
    """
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
