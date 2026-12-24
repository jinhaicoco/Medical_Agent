"""健康统计数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
from datetime import datetime
from sqlalchemy import case, func, select

from app.db.models import (
    AsyncSessionLocal,
    BloodGlucoseRecord,
    DailySteps,
    DietRecord,
    MedicineIntakeLog,
    MedicinePlan,
    MedicineRecord,
    SportRecord,
)


def _round(value, digits: int = 1):
    """轮次。

    参数：
        value：字段值。
        digits (int)：参数 digits。

    返回：
        返回函数处理后的结果。
    """
    return round(float(value), digits) if value is not None else None


async def glucose_stats(
    username: str,
    start: datetime,
    end: datetime,
    target_min: float = 3.9,
    target_max: float = 7.0,
) -> dict:
    """血糖统计。

    参数：
        username (str)：用户名。
        start (datetime)：开始日期（含）。
        end (datetime)：结束日期（含）。
        target_min (float)：参数 target_min。
        target_max (float)：参数 target_max。

    返回：
        dict：包含 count、average、min、max、target_min、target_max、target_rate、trend 字段的字典。
    """
    async with AsyncSessionLocal() as session:
        conditions = [
            BloodGlucoseRecord.username == username,
            BloodGlucoseRecord.record_time >= start,
            BloodGlucoseRecord.record_time < end,
        ]
        in_range = case(
            (
                (BloodGlucoseRecord.glucose_value >= target_min)
                & (BloodGlucoseRecord.glucose_value <= target_max),
                1,
            ),
            else_=0,
        )
        aggregate = await session.execute(
            select(
                func.count(BloodGlucoseRecord.id),
                func.avg(BloodGlucoseRecord.glucose_value),
                func.min(BloodGlucoseRecord.glucose_value),
                func.max(BloodGlucoseRecord.glucose_value),
                func.sum(in_range),
            ).where(*conditions)
        )
        count, average, minimum, maximum, compliant = aggregate.one()
        trend_result = await session.execute(
            select(
                func.date(BloodGlucoseRecord.record_time).label("day"),
                func.avg(BloodGlucoseRecord.glucose_value).label("average"),
                func.count(BloodGlucoseRecord.id).label("count"),
                func.sum(in_range).label("compliant"),
            )
            .where(*conditions)
            .group_by(func.date(BloodGlucoseRecord.record_time))
            .order_by(func.date(BloodGlucoseRecord.record_time))
        )
        trend = [
            {
                "date": row.day,
                "average": _round(row.average),
                "count": int(row.count),
                "target_rate": round(100 * int(row.compliant or 0) / int(row.count), 1),
            }
            for row in trend_result.all()
        ]
        return {
            "count": int(count or 0),
            "average": _round(average),
            "min": _round(minimum),
            "max": _round(maximum),
            "target_min": target_min,
            "target_max": target_max,
            "target_rate": round(100 * int(compliant or 0) / int(count), 1) if count else None,
            "trend": trend,
        }


async def sport_stats(username: str, start: datetime, end: datetime) -> dict:
    """运动统计。

    参数：
        username (str)：用户名。
        start (datetime)：开始日期（含）。
        end (datetime)：结束日期（含）。

    返回：
        dict：包含 count、total_duration、total_calories、average_duration、total_steps、average_steps、step_days 字段的字典。
    """
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(
                func.count(SportRecord.id),
                func.coalesce(func.sum(SportRecord.duration), 0),
                func.coalesce(func.sum(SportRecord.calories), 0),
                func.avg(SportRecord.duration),
            ).where(
                SportRecord.username == username,
                SportRecord.sport_time >= start,
                SportRecord.sport_time < end,
            )
        )
        count, duration, calories, average_duration = result.one()
        steps = await session.execute(
            select(
                func.coalesce(func.sum(DailySteps.steps), 0),
                func.coalesce(func.avg(DailySteps.steps), 0),
                func.count(DailySteps.id),
            ).where(
                DailySteps.username == username,
                DailySteps.date >= start.date(),
                DailySteps.date < end.date(),
            )
        )
        total_steps, average_steps, step_days = steps.one()
        return {
            "count": int(count or 0),
            "total_duration": int(duration or 0),
            "total_calories": _round(calories),
            "average_duration": _round(average_duration),
            "total_steps": int(total_steps or 0),
            "average_steps": _round(average_steps),
            "step_days": int(step_days or 0),
        }


async def medicine_stats(username: str, start: datetime, end: datetime) -> dict:
    """药品统计。

    参数：
        username (str)：用户名。
        start (datetime)：开始日期（含）。
        end (datetime)：结束日期（含）。

    返回：
        dict：包含 source、scheduled_count、taken_count、missed_count、skipped_count、adherence_rate 字段的字典。
    """
    from app.db.repositories.medicine_plan import adherence_stats

    async with AsyncSessionLocal() as session:
        has_plan = await session.scalar(
            select(1).select_from(MedicinePlan).where(
                MedicinePlan.username == username,
                MedicinePlan.start_date <= end.date(),
                (MedicinePlan.end_date.is_(None)) | (MedicinePlan.end_date >= start.date()),
            ).limit(1)
        )
    if has_plan is not None:
        return await adherence_stats(username, start, end)

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(
                func.count(MedicineRecord.id),
                func.sum(case((MedicineRecord.is_taken.is_(True), 1), else_=0)),
            ).where(
                MedicineRecord.username == username,
                MedicineRecord.take_time >= start,
                MedicineRecord.take_time < end,
            )
        )
        count, taken = result.one()
    return {
        "source": "legacy_record",
        "scheduled_count": int(count or 0),
        "taken_count": int(taken or 0),
        "missed_count": int((count or 0) - (taken or 0)),
        "skipped_count": 0,
        "adherence_rate": round(100 * int(taken or 0) / int(count), 1) if count else None,
    }


async def report_summary(
    username: str,
    start: datetime,
    end: datetime,
    report_type: str,
    target_min: float,
    target_max: float,
) -> dict:
    """报告摘要。

    参数：
        username (str)：用户名。
        start (datetime)：开始日期（含）。
        end (datetime)：结束日期（含）。
        report_type (str)：类型。
        target_min (float)：参数 target_min。
        target_max (float)：参数 target_max。

    返回：
        dict：包含 type、start、end、score、glucose、sport、medicine、diet、exercise_goal_minutes、exercise_goal_rate 等 字段的字典。
    """
    glucose = await glucose_stats(username, start, end, target_min, target_max)
    sport = await sport_stats(username, start, end)
    medicine = await medicine_stats(username, start, end)
    async with AsyncSessionLocal() as session:
        diet = await session.execute(
            select(
                func.count(DietRecord.id),
                func.coalesce(func.sum(DietRecord.calories), 0),
                func.coalesce(func.sum(DietRecord.carbohydrate), 0),
                func.coalesce(func.sum(DietRecord.protein), 0),
                func.coalesce(func.sum(DietRecord.fat), 0),
                func.coalesce(func.sum(DietRecord.fiber), 0),
                func.coalesce(func.sum(DietRecord.sugar), 0),
            ).where(
                DietRecord.username == username,
                DietRecord.meal_time >= start,
                DietRecord.meal_time < end,
            )
        )
        diet_count, diet_calories, carbohydrate, protein, fat, fiber, sugar = diet.one()

    adherence = medicine["adherence_rate"]
    exercise_minutes = {"day": 30, "week": 150, "month": 600}[report_type]
    exercise_rate = min(100, round(100 * sport["total_duration"] / exercise_minutes, 1))
    completeness = sum(
        [
            glucose["count"] > 0,
            diet_count > 0,
            sport["count"] > 0 or sport["step_days"] > 0,
            medicine["scheduled_count"] > 0,
        ]
    ) * 25
    score = round(
        0.4 * (glucose["target_rate"] or 0)
        + 0.3 * (adherence or 0)
        + 0.2 * exercise_rate
        + 0.1 * completeness,
        1,
    )
    return {
        "type": report_type,
        "start": start,
        "end": end,
        "score": score,
        "glucose": glucose,
        "sport": sport,
        "medicine": medicine,
        "diet": {
            "count": int(diet_count or 0),
            "total_calories": _round(diet_calories),
            "total_carbohydrate": _round(carbohydrate),
            "total_protein": _round(protein),
            "total_fat": _round(fat),
            "total_fiber": _round(fiber),
            "total_sugar": _round(sugar),
        },
        "exercise_goal_minutes": exercise_minutes,
        "exercise_goal_rate": exercise_rate,
        "disclaimer": "统计仅供健康管理参考，不构成诊断或治疗建议。",
    }
