"""就诊资料 PDF：提供用户记录摘要，不做诊断或治疗建议。"""

import asyncio
import io
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import func, select

from app.db.models import (
    AsyncSessionLocal,
    BloodGlucoseRecord,
    CareAppointment,
    DietRecord,
    HealthObservation,
    MedicineIntakeLog,
    MedicinePlan,
    User,
)
from app.db.repositories.diet import query_diet
from app.db.repositories.glucose import query_glucose
from app.db.repositories.medicine import query_medicine
from app.db.repositories.sport import query_sport
from app.db.repositories.stats import glucose_stats, medicine_stats, sport_stats
from sqlalchemy.orm import selectinload


FONT_NAME = "STSong-Light"
pdfmetrics.registerFont(UnicodeCIDFont(FONT_NAME))
PAGE_SIZE = landscape(A4)
MAX_DETAIL_ROWS = 100


def _safe(value) -> str:
    """safe。

    功能说明：safe。

    参数：
        value：数值。

    返回：
        str：函数处理结果。
    """
    if value is None or value == "":
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    return escape(str(value)).replace("\n", "<br/>")


def _paragraph(value, style):
    """段落。

    功能说明：段落。

    参数：
        value：数值。
        style：入参 style。

    返回：
        返回处理结果（结构见调用处）。
    """
    return Paragraph(_safe(value), style)


def _table(rows, widths, font_size=8):
    """数据表。

    功能说明：数据表。

    参数：
        rows：行。
        widths：入参 widths。
        font_size：入参 font_size。

    返回：
        返回处理结果。
    """
    table = LongTable(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), FONT_NAME),
                ("FONTSIZE", (0, 0), (-1, -1), font_size),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#16324F")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B7C3D0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


async def collect_visit_report_data(username: str, start: datetime, end: datetime) -> dict:
    """收集就诊报告数据。

    功能说明：收集就诊报告数据。

    参数：
        username（str）：用户名。
        start（datetime）：开始。
        end（datetime）：结束。

    返回：
        dict：函数处理结果。
    """
    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.username == username))
        diet_result = await session.execute(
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
        diet_count, calories, carbohydrate, protein, fat, fiber, sugar = diet_result.one()
        source_result = await session.execute(
            select(BloodGlucoseRecord.source, func.count(BloodGlucoseRecord.id))
            .where(
                BloodGlucoseRecord.username == username,
                BloodGlucoseRecord.record_time >= start,
                BloodGlucoseRecord.record_time < end,
            )
            .group_by(BloodGlucoseRecord.source)
        )
        sources = {source or "unknown": int(count) for source, count in source_result.all()}
        plans = (
            await session.execute(
                select(MedicinePlan)
                .where(
                    MedicinePlan.username == username,
                    MedicinePlan.is_active.is_(True),
                )
                .order_by(MedicinePlan.medicine_name, MedicinePlan.id)
            )
        ).scalars().all()
        observations = (
            await session.execute(
                select(HealthObservation)
                .where(
                    HealthObservation.username == username,
                    HealthObservation.observed_at >= start,
                    HealthObservation.observed_at < end,
                )
                .order_by(HealthObservation.observed_at.desc(), HealthObservation.id.desc())
                .limit(MAX_DETAIL_ROWS)
            )
        ).scalars().all()
        observation_count = await session.scalar(
            select(func.count()).select_from(HealthObservation).where(
                HealthObservation.username == username,
                HealthObservation.observed_at >= start,
                HealthObservation.observed_at < end,
            )
        )
        upcoming_appointments = (
            await session.execute(
                select(CareAppointment)
                .where(
                    CareAppointment.username == username,
                    CareAppointment.status == "scheduled",
                    CareAppointment.appointment_at >= start,
                    CareAppointment.appointment_at < end,
                )
                .order_by(CareAppointment.appointment_at)
                .limit(20)
            )
        ).scalars().all()
        intake_count = await session.scalar(
            select(func.count()).select_from(MedicineIntakeLog).where(
                MedicineIntakeLog.username == username,
                MedicineIntakeLog.scheduled_time >= start,
                MedicineIntakeLog.scheduled_time < end,
            )
        )
        intakes = (
            await session.execute(
                select(MedicineIntakeLog)
                .options(selectinload(MedicineIntakeLog.plan))
                .where(
                    MedicineIntakeLog.username == username,
                    MedicineIntakeLog.scheduled_time >= start,
                    MedicineIntakeLog.scheduled_time < end,
                )
                .order_by(MedicineIntakeLog.scheduled_time.desc())
                .limit(MAX_DETAIL_ROWS)
            )
        ).scalars().all()

    glucose, diet, sport, medicine = await asyncio.gather(
        query_glucose(username, start, end, page=1, page_size=MAX_DETAIL_ROWS),
        query_diet(username, start, end, page=1, page_size=MAX_DETAIL_ROWS),
        query_sport(username, start, end, page=1, page_size=MAX_DETAIL_ROWS),
        query_medicine(username, start, end, page=1, page_size=MAX_DETAIL_ROWS),
    )
    glucose_summary = await glucose_stats(
        username,
        start,
        end,
        user.target_glucose_min if user else 3.9,
        user.target_glucose_max if user else 7.0,
    )
    medicine_summary = await medicine_stats(username, start, end)
    sport_summary = await sport_stats(username, start, end)

    return {
        "username": username,
        "nickname": user.nickname if user else None,
        "age": user.age if user and user.age_known else None,
        "gender": user.gender.name if user and user.gender_known else None,
        "diabetes_type": user.diabetes_type if user else None,
        "start": start,
        "end": end,
        "generated_at": datetime.now(),
        "glucose": glucose,
        "glucose_summary": glucose_summary,
        "glucose_sources": sources,
        "diet": diet,
        "diet_total": {
            "count": int(diet_count or 0),
            "calories": float(calories or 0),
            "carbohydrate": float(carbohydrate or 0),
            "protein": float(protein or 0),
            "fat": float(fat or 0),
            "fiber": float(fiber or 0),
            "sugar": float(sugar or 0),
        },
        "sport": sport,
        "sport_summary": sport_summary,
        "medicine": medicine,
        "medicine_summary": medicine_summary,
        "intakes": intakes,
        "intake_count": int(intake_count or 0),
        "plans": plans,
        "observations": observations,
        "observation_count": int(observation_count or 0),
        "appointments": upcoming_appointments,
        "truncated": {
            "glucose": glucose.total > len(glucose.items),
            "diet": diet.total > len(diet.items),
            "sport": sport.total > len(sport.items),
            "medicine": medicine.total > len(medicine.items),
            "intakes": int(intake_count or 0) > len(intakes),
            "observations": int(observation_count or 0) > len(observations),
        },
    }


def render_visit_report(data: dict) -> bytes:
    """渲染就诊报告。

    功能说明：渲染就诊报告。

    参数：
        data（dict）：请求数据。

    返回：
        bytes：函数处理结果。
    """
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName=FONT_NAME,
        fontSize=20,
        leading=26,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#16324F"),
        spaceAfter=12,
    )
    heading_style = ParagraphStyle(
        "ReportHeading",
        parent=styles["Heading2"],
        fontName=FONT_NAME,
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#16324F"),
        spaceBefore=10,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["BodyText"],
        fontName=FONT_NAME,
        fontSize=8,
        leading=11,
        alignment=TA_LEFT,
    )
    small_style = ParagraphStyle(
        "ReportSmall",
        parent=body_style,
        fontSize=7,
        leading=9,
    )

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=PAGE_SIZE,
        rightMargin=28,
        leftMargin=28,
        topMargin=36,
        bottomMargin=34,
        title="糖康智护就诊资料摘要",
        author="糖康智护",
    )
    story = [
        Paragraph("糖康智护 · 就诊资料摘要", title_style),
        Paragraph(
            f"用户：{_safe(data['nickname'] or data['username'])}　"
            f"报告期间：{_safe(data['start'])} 至 {_safe(data['end'] - timedelta(days=1))}　"
            f"生成时间：{_safe(data['generated_at'])}",
            body_style,
        ),
    ]
    profile_items = []
    for label, key in (("年龄", "age"), ("性别", "gender"), ("糖尿病类型", "diabetes_type")):
        value = data.get(key)
        if value is not None:
            profile_items.append(f"{label}：{_safe(value)}")
    if profile_items:
        story.extend([Spacer(1, 5), Paragraph("　".join(profile_items), body_style)])
    story.extend(
        [
            Spacer(1, 5),
            Paragraph(
                "重要说明：本报告仅汇总用户录入或设备导入的数据，部分营养/热量值可能为估算；"
                "不构成诊断、治疗建议或用药指示，请由医护人员结合临床情况解读。",
                small_style,
            ),
            Paragraph("期间摘要", heading_style),
        ]
    )

    glucose = data["glucose_summary"]
    medicine = data["medicine_summary"]
    sport = data["sport_summary"]
    diet = data["diet_total"]
    summary_rows = [
        ["类别", "记录数/结果", "摘要"],
        [
            "血糖",
            str(glucose["count"]),
            (
                f"均值 {_safe(glucose['average'])} mmol/L；范围 "
                f"{_safe(glucose['min'])}–{_safe(glucose['max'])}；"
                f"目标范围 {_safe(glucose['target_min'])}–{_safe(glucose['target_max'])} mmol/L；"
                f"目标范围内记录比例 {_safe(glucose['target_rate'])}%"
            ),
        ],
        [
            "用药",
            f"{medicine['taken_count']}/{medicine['scheduled_count']}",
            f"记录依从率：{_safe(medicine['adherence_rate'])}%（来源：{_safe(medicine['source'])}）",
        ],
        [
            "运动",
            str(sport["count"]),
            f"总时长 {_safe(sport['total_duration'])} 分钟；估算消耗 {_safe(sport['total_calories'])} kcal；步数 {_safe(sport['total_steps'])}",
        ],
        [
            "饮食",
            str(diet["count"]),
            (
                f"热量 {_safe(round(diet['calories'], 1))} kcal；"
                f"碳水 {_safe(round(diet['carbohydrate'], 1))}g；"
                f"蛋白质 {_safe(round(diet['protein'], 1))}g；"
                f"脂肪 {_safe(round(diet['fat'], 1))}g；"
                f"纤维 {_safe(round(diet['fiber'], 1))}g"
            ),
        ],
        [
            "健康观察",
            str(data["observation_count"]),
            "包括体重、血压、睡眠及症状记录（详见下表）",
        ],
    ]
    summary = Table(summary_rows, colWidths=[90, 90, 600], repeatRows=1)
    summary.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), FONT_NAME),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF5")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B7C3D0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(summary)

    def add_section(title: str, headers: list[str], rows: list[list], widths: list[int], truncated=False):
        """新增章节。

        功能说明：新增章节。

        参数：
            title（str）：标题。
            headers（list[str]，列表）：请求头。
            rows（list[list]，列表）：行。
            widths（list[int]，列表）：入参 widths。
            truncated：入参 truncated。

        返回：
            无返回值（None）。
        """
        story.append(Paragraph(title, heading_style))
        if not rows:
            story.append(Paragraph("此期间暂无记录。", body_style))
            return
        formatted = [[_paragraph(value, small_style) for value in headers]]
        formatted.extend(
            [[_paragraph(value, small_style) for value in row]
             for row in rows]
        )
        story.append(_table(formatted, widths, font_size=7))
        if truncated:
            story.append(Paragraph(f"记录较多，仅展示最近 {len(rows)} 条。", small_style))

    glucose_rows = [
        [
            item.record_time,
            round(item.glucose_value, 2),
            item.measure_period,
            item.source,
            item.remark or "",
        ]
        for item in data["glucose"].items
    ]
    add_section(
        "血糖记录",
        ["时间", "血糖 mmol/L", "时段", "来源", "备注"],
        glucose_rows,
        [100, 70, 75, 75, 465],
        data["truncated"]["glucose"],
    )
    trend = glucose["trend"]
    displayed_trend = trend[-60:]
    add_section(
        "每日血糖趋势（每日均值）",
        ["日期", "均值 mmol/L", "记录数", "目标范围内比例 %"],
        [
            [item["date"], item["average"], item["count"], item["target_rate"]]
            for item in displayed_trend
        ],
        [150, 150, 120, 300],
        len(trend) > len(displayed_trend),
    )
    story.append(
        Paragraph(
            "血糖数据来源：" + _safe("；".join(f"{key}: {value}" for key, value in data["glucose_sources"].items())),
            small_style,
        )
    )

    plan_rows = [
        [
            item.medicine_name,
            item.dosage or "",
            item.frequency,
            "、".join(item.times_json or []),
            (
                f"{item.stock_quantity:g} {item.stock_unit or ''}"
                if item.stock_quantity is not None
                else "未记录"
            ),
        ]
        for item in data["plans"]
    ]
    add_section(
        "当前启用用药计划与库存（库存由用户维护）",
        ["药品", "剂量", "频率", "计划时间", "当前库存"],
        plan_rows,
        [150, 100, 115, 170, 245],
    )

    medicine_rows = [
        [
            item.take_time,
            item.medicine_name,
            item.dosage or "",
            "已服" if item.is_taken else "未服",
            item.remark or "",
        ]
        for item in data["medicine"].items
    ]
    add_section(
        "历史用药记录（旧版逐次记录）",
        ["时间", "药品", "剂量", "状态", "备注"],
        medicine_rows,
        [115, 145, 90, 65, 365],
        data["truncated"]["medicine"],
    )

    intake_rows = [
        [
            item.scheduled_time,
            item.plan.medicine_name if item.plan else "",
            item.status,
            item.taken_time,
            item.quantity_used if item.quantity_used is not None else "",
        ]
        for item in data["intakes"]
    ]
    add_section(
        "计划用药流水",
        ["计划时间", "药品", "状态", "记录服用时间", "消耗数量"],
        intake_rows,
        [125, 165, 75, 145, 250],
        data["truncated"]["intakes"],
    )

    diet_rows = [
        [
            item.meal_time,
            item.meal_type,
            item.food_content,
            item.calories if item.calories is not None else "",
            item.carbohydrate if item.carbohydrate is not None else "",
            item.remark or "",
        ]
        for item in data["diet"].items
    ]
    add_section(
        "饮食记录",
        ["时间", "餐次", "食物", "热量 kcal", "碳水 g", "备注"],
        diet_rows,
        [95, 60, 250, 75, 65, 215],
        data["truncated"]["diet"],
    )

    sport_rows = [
        [
            item.sport_time,
            item.sport_type,
            item.duration,
            item.intensity or "",
            item.calories if item.calories is not None else "",
            item.remark or "",
        ]
        for item in data["sport"].items
    ]
    add_section(
        "运动记录",
        ["时间", "项目", "分钟", "强度", "估算 kcal", "备注"],
        sport_rows,
        [100, 115, 55, 60, 75, 355],
        data["truncated"]["sport"],
    )

    observation_rows = [
        [
            item.observed_at,
            item.kind,
            (
                f"{item.value:g} {item.unit or ''}"
                if item.value is not None
                else (
                    f"{item.systolic}/{item.diastolic} mmHg"
                    if item.kind == "blood_pressure"
                    else item.value_text or ""
                )
            ),
            item.remark or "",
        ]
        for item in data["observations"]
    ]
    add_section(
        "健康观察与用户备注",
        ["时间", "类型", "数值/症状", "备注"],
        observation_rows,
        [115, 85, 280, 280],
        data["truncated"]["observations"],
    )

    appointment_rows = [
        [item.appointment_at, item.title, item.provider or "", item.location or "", item.notes or ""]
        for item in data["appointments"]
    ]
    add_section(
        "期间复诊安排",
        ["预约时间", "事项", "机构/医生", "地点", "备注"],
        appointment_rows,
        [115, 130, 125, 130, 260],
    )

    def footer(canvas, _doc):
        """页脚。

        功能说明：页脚。

        参数：
            canvas：入参 canvas。
            _doc：入参 _doc。

        返回：
            无返回值（None）。
        """
        canvas.saveState()
        canvas.setFont(FONT_NAME, 7)
        canvas.setFillColor(colors.HexColor("#667788"))
        canvas.drawString(28, 18, "糖康智护｜仅为用户记录摘要，请由医护人员结合临床情况解读。")
        canvas.drawRightString(PAGE_SIZE[0] - 28, 18, f"第 {canvas.getPageNumber()} 页")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
