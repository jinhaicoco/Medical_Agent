"""创建仅包含当前用户数据的 Excel 兼容 CSV ZIP 导出。"""

import csv
import io
import zipfile
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    BloodGlucoseRecord,
    CareAppointment,
    DailySteps,
    DietRecord,
    DietTemplate,
    HealthObservation,
    MedicineIntakeLog,
    MedicinePlan,
    MedicineRecord,
    MedicineStockLog,
    SportRecord,
    User,
    UserChat,
    UserNotification,
    WearableDataPoint,
)


MAX_EXPORT_ROWS = 10000


def _safe_cell(value):
    """safecell。

    功能说明：safecell。

    参数：
        value：数值。

    返回：
        返回处理结果。
    """
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(item) for item in value)
    if isinstance(value, str):
        # 防止备注等用户输入在 Excel 中被当作公式执行。
        stripped = value.lstrip()
        if stripped.startswith(("=", "+", "-", "@")):
            return "'" + value
    return value


def _csv_bytes(headers: list[str], rows: list[dict]) -> bytes:
    """CSVbytes。

    功能说明：CSVbytes。

    参数：
        headers（list[str]，列表）：请求头。
        rows（list[dict]，列表）：行。

    返回：
        bytes：函数处理结果。
    """
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_safe_cell(row.get(key)) for key in headers])
    return output.getvalue().encode("utf-8-sig")


async def build_health_export(
    session: AsyncSession,
    username: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
) -> tuple[bytes, int]:
    """构建健康导出。

    功能说明：构建健康导出。

    参数：
        session（AsyncSession，Async会话）：数据库会话对象。
        username（str）：用户名。
        start（Optional[datetime]，datetime）：开始。
        end（Optional[datetime]，datetime）：结束。

    返回：
        tuple[bytes, int]（tuplebytesint）：函数处理结果。

    异常：
        ValueError：参数取值不合法时抛出。
    """
    datasets: list[tuple[str, list[str], list[dict]]] = []
    used = 0

    user = await session.scalar(select(User).where(User.username == username))
    if user is not None:
        datasets.append(
            (
                "profile.csv",
                [
                    "nickname", "phone", "age", "gender", "height_cm", "weight_kg",
                    "diabetes_type", "diagnosis_year", "target_glucose_min", "target_glucose_max",
                ],
                [
                    {
                        "nickname": user.nickname,
                        "phone": user.phone,
                        "age": user.age if user.age_known else None,
                        "gender": user.gender.name if user.gender_known else "未知",
                        "height_cm": user.height,
                        "weight_kg": user.weight,
                        "diabetes_type": user.diabetes_type,
                        "diagnosis_year": user.diagnosis_year,
                        "target_glucose_min": user.target_glucose_min,
                        "target_glucose_max": user.target_glucose_max,
                    }
                ],
            )
        )
        used += 1

    specs = [
        (
            "blood_glucose.csv",
            BloodGlucoseRecord,
            BloodGlucoseRecord.record_time,
            [
                "record_time", "glucose_value_mmol_l", "measure_period",
                "source", "source_record_id", "remark",
            ],
            lambda row: {
                "record_time": row.record_time,
                "glucose_value_mmol_l": row.glucose_value,
                "measure_period": row.measure_period,
                "source": row.source,
                "source_record_id": row.source_record_id,
                "remark": row.remark,
            },
        ),
        (
            "diet.csv",
            DietRecord,
            DietRecord.meal_time,
            [
                "meal_time", "meal_type", "food_content", "calories_kcal",
                "carbohydrate_g", "protein_g", "fat_g", "fiber_g", "sugar_g", "remark",
            ],
            lambda row: {
                "meal_time": row.meal_time,
                "meal_type": row.meal_type,
                "food_content": row.food_content,
                "calories_kcal": row.calories,
                "carbohydrate_g": row.carbohydrate,
                "protein_g": row.protein,
                "fat_g": row.fat,
                "fiber_g": row.fiber,
                "sugar_g": row.sugar,
                "remark": row.remark,
            },
        ),
        (
            "diet_templates.csv",
            DietTemplate,
            DietTemplate.updated_at,
            [
                "name", "meal_type", "food_content", "calories_kcal",
                "carbohydrate_g", "protein_g", "fat_g", "fiber_g", "sugar_g", "remark",
            ],
            lambda row: {
                "name": row.name,
                "meal_type": row.meal_type,
                "food_content": row.food_content,
                "calories_kcal": row.calories,
                "carbohydrate_g": row.carbohydrate,
                "protein_g": row.protein,
                "fat_g": row.fat,
                "fiber_g": row.fiber,
                "sugar_g": row.sugar,
                "remark": row.remark,
            },
        ),
        (
            "sport.csv",
            SportRecord,
            SportRecord.sport_time,
            ["sport_time", "sport_type", "duration_minutes", "intensity", "calories_kcal", "remark"],
            lambda row: {
                "sport_time": row.sport_time,
                "sport_type": row.sport_type,
                "duration_minutes": row.duration,
                "intensity": row.intensity,
                "calories_kcal": row.calories,
                "remark": row.remark,
            },
        ),
        (
            "health_observations.csv",
            HealthObservation,
            HealthObservation.observed_at,
            [
                "observed_at", "kind", "value", "systolic", "diastolic",
                "text", "unit", "remark",
            ],
            lambda row: {
                "observed_at": row.observed_at,
                "kind": row.kind,
                "value": row.value,
                "systolic": row.systolic,
                "diastolic": row.diastolic,
                "text": row.value_text,
                "unit": row.unit,
                "remark": row.remark,
            },
        ),
        (
            "medicine_legacy.csv",
            MedicineRecord,
            MedicineRecord.take_time,
            ["take_time", "medicine_name", "dosage", "is_taken", "remark"],
            lambda row: {
                "take_time": row.take_time,
                "medicine_name": row.medicine_name,
                "dosage": row.dosage,
                "is_taken": row.is_taken,
                "remark": row.remark,
            },
        ),
        (
            "chat_history.csv",
            UserChat,
            UserChat.chat_time,
            ["chat_time", "user_input", "assistant_reply"],
            lambda row: {
                "chat_time": row.chat_time,
                "user_input": row.user_input,
                "assistant_reply": row.chat_content,
            },
        ),
        (
            "medicine_intakes.csv",
            MedicineIntakeLog,
            MedicineIntakeLog.scheduled_time,
            ["scheduled_time", "taken_time", "medicine_name", "dosage", "status"],
            lambda row: {
                "scheduled_time": row.scheduled_time,
                "taken_time": row.taken_time,
                "medicine_name": row.plan.medicine_name if row.plan else "",
                "dosage": row.plan.dosage if row.plan else "",
                "status": row.status,
                "quantity_used": row.quantity_used,
            },
        ),
        (
            "medicine_stock_history.csv",
            MedicineStockLog,
            MedicineStockLog.created_at,
            [
                "created_at", "plan_id", "change_quantity", "balance_after",
                "unit", "reason", "note",
            ],
            lambda row: {
                "created_at": row.created_at,
                "plan_id": row.plan_id,
                "change_quantity": row.change_quantity,
                "balance_after": row.balance_after,
                "unit": row.unit,
                "reason": row.reason,
                "note": row.note,
            },
        ),
        (
            "appointments.csv",
            CareAppointment,
            CareAppointment.appointment_at,
            [
                "title", "provider", "location", "appointment_at", "reminder_at",
                "status", "notes",
            ],
            lambda row: {
                "title": row.title,
                "provider": row.provider,
                "location": row.location,
                "appointment_at": row.appointment_at,
                "reminder_at": row.reminder_at,
                "status": row.status,
                "notes": row.notes,
            },
        ),
        (
            "notifications.csv",
            UserNotification,
            UserNotification.created_at,
            ["created_at", "kind", "title", "body", "resource_type", "resource_id", "is_read"],
            lambda row: {
                "created_at": row.created_at,
                "kind": row.kind,
                "title": row.title,
                "body": row.body,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "is_read": row.is_read,
            },
        ),
        (
            "wearable_records.csv",
            WearableDataPoint,
            WearableDataPoint.start_time,
            [
                "provider", "record_type", "start_time", "end_time",
                "value", "unit", "timezone", "external_id",
            ],
            lambda row: {
                "provider": row.provider,
                "record_type": row.record_type,
                "start_time": row.start_time,
                "end_time": row.end_time,
                "value": row.value,
                "unit": row.unit,
                "timezone": row.timezone,
                "external_id": row.external_id,
            },
        ),
    ]

    for filename, model, time_column, headers, serializer in specs:
        statement = select(model)
        conditions = [model.username == username]
        if start is not None:
            conditions.append(time_column >= start)
        if end is not None:
            conditions.append(time_column < end)
        count = await session.scalar(
            select(func.count()).select_from(model).where(*conditions)
        )
        if used + int(count or 0) > MAX_EXPORT_ROWS:
            raise ValueError(f"导出记录超过安全上限{MAX_EXPORT_ROWS}条，请缩小日期范围")
        result = await session.execute(
            statement.where(*conditions).order_by(time_column.asc(), model.id.asc())
        )
        objects = list(result.scalars().all())
        if model is MedicineIntakeLog:
            # 计划名称需跟随流水一起导出，但用户范围仍由流水 username 限定。
            from sqlalchemy.orm import selectinload

            result = await session.execute(
                select(MedicineIntakeLog)
                .options(selectinload(MedicineIntakeLog.plan))
                .where(*conditions)
                .order_by(time_column.asc(), model.id.asc())
            )
            objects = list(result.scalars().all())
        rows = [serializer(obj) for obj in objects]
        datasets.append((filename, headers, rows))
        used += len(rows)

    plan_conditions = [MedicinePlan.username == username]
    if end is not None:
        last_included_date = (end - timedelta(microseconds=1)).date()
        plan_conditions.append(MedicinePlan.start_date <= last_included_date)
    if start is not None:
        plan_conditions.append(
            (MedicinePlan.end_date.is_(None))
            | (MedicinePlan.end_date >= start.date())
        )
    plan_count = await session.scalar(
        select(func.count()).select_from(MedicinePlan).where(*plan_conditions)
    )
    if used + int(plan_count or 0) > MAX_EXPORT_ROWS:
        raise ValueError(f"导出记录超过安全上限{MAX_EXPORT_ROWS}条，请缩小日期范围")
    plan_result = await session.execute(
        select(MedicinePlan).where(*plan_conditions).order_by(MedicinePlan.start_date, MedicinePlan.id)
    )
    plan_rows = [
        {
            "medicine_name": item.medicine_name,
            "dosage": item.dosage,
            "frequency": item.frequency,
            "times": item.times_json,
            "weekdays": item.weekdays_json,
            "start_date": item.start_date,
            "end_date": item.end_date,
            "is_active": item.is_active,
        }
        for item in plan_result.scalars().all()
    ]
    datasets.append((
        "medicine_plans.csv",
        ["medicine_name", "dosage", "frequency", "times", "weekdays", "start_date", "end_date", "is_active"],
        plan_rows,
    ))
    used += len(plan_rows)

    step_conditions = [DailySteps.username == username]
    if start is not None:
        step_conditions.append(DailySteps.date >= start.date())
    if end is not None:
        step_conditions.append(DailySteps.date < end.date())
    step_count = await session.scalar(
        select(func.count()).select_from(DailySteps).where(*step_conditions)
    )
    if used + int(step_count or 0) > MAX_EXPORT_ROWS:
        raise ValueError(f"导出记录超过安全上限{MAX_EXPORT_ROWS}条，请缩小日期范围")
    step_result = await session.execute(
        select(DailySteps).where(*step_conditions).order_by(DailySteps.date, DailySteps.id)
    )
    step_rows = [
        {"date": item.date, "steps": item.steps, "source": item.source}
        for item in step_result.scalars().all()
    ]
    datasets.append(("daily_steps.csv", ["date", "steps", "source"], step_rows))
    used += len(step_rows)

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for filename, headers, rows in datasets:
            output.writestr(filename, _csv_bytes(headers, rows))
        notes = (
            "糖康智护健康数据导出\n"
            f"导出时间: {datetime.now().isoformat(timespec='seconds')}\n"
            f"记录数: {used}\n"
            "营养值及热量可能为用户或图像模型估算，仅供健康管理参考。\n"
            "文件仅包含当前登录用户的数据，请妥善保管。\n"
        )
        output.writestr("README.txt", notes.encode("utf-8"))
    return archive.getvalue(), used
