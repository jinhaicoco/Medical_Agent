"""API 公共工具：客户端识别、LIKE 转义、日期区间解析与用户资料序列化。

这里只放与具体业务无关的纯函数，供各路由复用；需要数据库访问的逻辑放在
``app.db.repositories`` 中。
"""
from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import HTTPException, Request

from app.config.config import settings
from app.db.models import Gender, User


def get_client_ip(request: Request) -> str:
    """获取用于限流和审计日志的客户端 IP。

    仅当 ``TRUST_PROXY_HEADERS=true`` 时采信 ``X-Forwarded-For`` 的第一段，
    避免客户端伪造该请求头绕过限流；IPv6 地址会被截断到 45 个字符以适配
    数据库字段长度。取不到连接信息时返回 ``"unknown"``。
    """
    if settings.TRUST_PROXY_HEADERS:
        # 多级代理时第一段是最初的客户端地址；格式不合法时不采信。
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded[:45]
    return request.client.host if request.client else "unknown"


def like_contains(keyword: Optional[str]) -> str:
    """构造安全的 LIKE 包含匹配模式。

    去掉首尾空白并转义 MySQL LIKE 通配符（``\\``、``%``、``_``），返回
    ``%keyword%``，避免用户输入被当作通配符导致全表匹配或绕过去重。
    调用方 SQL 需使用 ``LIKE ... ESCAPE '\\\\'``（或 MySQL 默认转义符）。
    """
    text = (keyword or "").strip()
    escaped = (
        text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )
    return f"%{escaped}%"


def parse_date_range(
    start: Optional[date],
    end: Optional[date],
    default_days: int = 7,
    max_days: int = 366,
) -> tuple[datetime, datetime]:
    """把可选的起止日期补齐为查询区间 ``[start_dt, end_dt)``。

    补齐规则：
    - 两端都为空：取最近 ``default_days`` 天（含今天）；
    - 只传 ``start``：以 ``start`` 为起点向后推 ``default_days`` 天；
    - 只传 ``end``：以 ``end`` 为终点向前推 ``default_days`` 天；
    - 两端都传：按原值使用，不做额外补齐。

    返回的结束时间是「结束日期次日 00:00」，因此数据库查询可直接使用
    ``record_time < end_dt``，既包含结束日当天全部记录，也避免 ``BETWEEN``
    对时间部分敏感的问题。

    异常：
        HTTPException(422)：起始日期晚于结束日期。
        HTTPException(422)：区间跨度超过 ``max_days`` 天。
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
    """解析「可选」日期区间；两端都未提供时返回 ``(None, None)``。

    与 :func:`parse_date_range` 的差别是允许调用方不筛选时间范围：
    - 只传 ``start``：结束日期默认取今天；
    - 只传 ``end``：起始日期默认取 ``end`` 往前 6 天；
    - 两端都为空：不做任何时间过滤。
    """
    if start is None and end is None:
        return None, None
    if start is not None and end is None:
        end = date.today()
    elif end is not None and start is None:
        start = end - timedelta(days=6)
    return parse_date_range(start, end, default_days=7, max_days=max_days)


def user_payload(user: User) -> dict:
    """把 ``User`` ORM 对象序列化为接口返回的用户资料字典。

    两个历史字段需要特殊处理：
    - ``gender`` 仅在 ``gender_known`` 为真时输出，且映射为旧版小程序的
      1=男 / 0=女，避免把未采集默认值误当成真实性别；
    - ``age`` 仅在 ``age_known`` 为真且有值时输出，兼容未填年龄的账号。

    BMI 由身高（cm）/体重（kg）实时计算并保留 1 位小数，缺任一项时为 None。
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
