"""糖康模式相关的 Pydantic 数据模型定义：用于请求参数校验与响应数据序列化。

包含模型：TkGlucoseAdd、TkGlucoseUpdate、TkMedicationCreate、TkMedicationUpdate、TkMedicationIntake、TkDietItem、TkDietRecordCreate、TkDietRecordUpdate、TkExerciseCreate、TkExerciseUpdate、TkFamilyBindCreate、TkFamilyPermissionUpdate、TkReportGenerate、TkFeedbackCreate、TkDeviceCreate、TkDeviceUpdate、TkUserSettingUpdate、TkHealthGoalCreate、TkHealthGoalUpdate。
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


class TkGlucoseAdd(BaseModel):
    """糖康血糖新增数据模型：糖康血糖新增。"""
    glucose_value: float = Field(ge=0.5, le=40, allow_inf_nan=False)
    measure_period: Optional[str] = Field(default=None, max_length=20)
    measure_type: Optional[int] = Field(default=None, ge=1, le=6)
    meal_type: int = Field(default=0, ge=0, le=4)
    source: int = Field(default=1, ge=1, le=3)
    remark: Optional[str] = Field(default=None, max_length=255)
    record_time: Optional[datetime] = None

    _past_time = field_validator("record_time")(validate_past_datetime)

    @field_validator("glucose_value")
    @classmethod
    def round_to_database_precision(cls, value):
        """将血糖值四舍五入到 1 位小数（与数据库 DECIMAL 精度一致）。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return round(value, 1)

    @field_validator("measure_period")
    @classmethod
    def normalize_period(cls, value):
        """规范化时段。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        if value is None:
            return None
        aliases = {
            "餐后两小时": "餐后2h",
            "餐后2小时": "餐后2h",
            "早餐后2小时": "餐后2h",
        }
        return aliases.get(value.strip(), value.strip())

    @model_validator(mode="after")
    def validate_measurement_type(self):
        """校验测量类型。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：measure_type 或 measure_period 至少提供一个。
            ValueError：measure_type 与 measure_period 不能同时提供。
            ValueError：测量时段无效。
        """
        if self.measure_type is None and self.measure_period is None:
            raise ValueError("measure_type 或 measure_period 至少提供一个")
        if self.measure_type is not None and self.measure_period is not None:
            raise ValueError("measure_type 与 measure_period 不能同时提供")
        if self.measure_period is not None and self.measure_period not in {
            "空腹", "餐前", "餐后2h", "睡前", "凌晨", "随机"
        }:
            raise ValueError("测量时段无效")
        return self

    def tk_measure_type(self) -> int:
        """糖康测量类型。

        返回：
            返回内部字段 `measure_type` 的取值。
        """
        if self.measure_type is not None:
            return self.measure_type
        return {
            "空腹": 1,
            "餐前": 2,
            "餐后2h": 3,
            "睡前": 4,
            "凌晨": 5,
            "随机": 6,
        }[self.measure_period]


class TkGlucoseUpdate(BaseModel):
    """糖康血糖更新数据模型：糖康血糖更新。"""
    glucose_value: Optional[float] = Field(default=None, ge=0.5, le=40, allow_inf_nan=False)
    measure_period: Optional[str] = Field(default=None, max_length=20)
    measure_type: Optional[int] = Field(default=None, ge=1, le=6)
    meal_type: Optional[int] = Field(default=None, ge=0, le=4)
    remark: Optional[str] = Field(default=None, max_length=255)
    record_time: Optional[datetime] = None

    _past_time = field_validator("record_time")(validate_past_datetime)

    @field_validator("glucose_value")
    @classmethod
    def round_to_database_precision(cls, value):
        """将血糖值四舍五入到 1 位小数（与数据库 DECIMAL 精度一致）。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return round(value, 1) if value is not None else None

    @field_validator("measure_period")
    @classmethod
    def normalize_period(cls, value):
        """规范化时段。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        if value is None:
            return None
        aliases = {
            "餐后两小时": "餐后2h",
            "餐后2小时": "餐后2h",
            "早餐后2小时": "餐后2h",
        }
        return aliases.get(value.strip(), value.strip())

    @model_validator(mode="after")
    def validate_measurement_type(self):
        """校验测量类型。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：measure_type 与 measure_period 不能同时提供。
            ValueError：测量时段无效。
        """
        if self.measure_type is not None and self.measure_period is not None:
            raise ValueError("measure_type 与 measure_period 不能同时提供")
        if self.measure_period is not None and self.measure_period not in {
            "空腹", "餐前", "餐后2h", "睡前", "凌晨", "随机"
        }:
            raise ValueError("测量时段无效")
        return self

    def tk_measure_type(self) -> Optional[int]:
        """糖康测量类型。

        返回：
            Optional[int]：糖康测量类型的结果。
        """
        if self.measure_type is not None:
            return self.measure_type
        if self.measure_period is None:
            return None
        return {
            "空腹": 1,
            "餐前": 2,
            "餐后2h": 3,
            "睡前": 4,
            "凌晨": 5,
            "随机": 6,
        }[self.measure_period]


class TkMedicationCreate(BaseModel):
    """糖康用药创建数据模型：糖康用药创建。"""
    drug_name: str = Field(min_length=1, max_length=100)
    specification: Optional[str] = Field(default=None, max_length=50)
    dosage: float = Field(gt=0, le=999999, allow_inf_nan=False)
    dosage_unit: str = Field(default="mg", min_length=1, max_length=10)
    take_route: int = Field(default=1, ge=1, le=3)
    before_meal: int = Field(default=0, ge=0, le=3)
    start_date: date = Field(default_factory=date.today)
    end_date: Optional[date] = None
    stock_qty: Optional[int] = Field(default=None, ge=0, le=1000000)
    remark: Optional[str] = Field(default=None, max_length=255)
    times: list[str] = Field(min_length=1, max_length=8)
    repeat_days: list[int] = Field(default_factory=lambda: [1, 2, 3, 4, 5, 6, 7])

    @field_validator("times")
    @classmethod
    def validate_times(cls, values):
        """校验时间。

        参数：
            values：待写入字段字典。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return _clock_values(values)

    @field_validator("repeat_days")
    @classmethod
    def validate_repeat_days(cls, values):
        """校验重复天数。

        参数：
            values：待写入字段字典。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：repeat_days 仅支持1-7。
        """
        if any(value < 1 or value > 7 for value in values):
            raise ValueError("repeat_days 仅支持1-7")
        return sorted(set(values))

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value):
        """去除备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def validate_plan(self):
        """校验计划。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：至少选择一个重复星期。
            ValueError：结束日期不能早于开始日期。
        """
        if not self.repeat_days:
            raise ValueError("至少选择一个重复星期")
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("结束日期不能早于开始日期")
        return self


class TkMedicationUpdate(BaseModel):
    """糖康用药更新数据模型：糖康用药更新。"""
    drug_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    specification: Optional[str] = Field(default=None, max_length=50)
    dosage: Optional[float] = Field(default=None, gt=0, le=999999, allow_inf_nan=False)
    dosage_unit: Optional[str] = Field(default=None, min_length=1, max_length=10)
    take_route: Optional[int] = Field(default=None, ge=1, le=3)
    before_meal: Optional[int] = Field(default=None, ge=0, le=3)
    end_date: Optional[date] = None
    stock_qty: Optional[int] = Field(default=None, ge=0, le=1000000)
    remark: Optional[str] = Field(default=None, max_length=255)
    status: Optional[int] = Field(default=None, ge=1, le=2)
    times: Optional[list[str]] = Field(default=None, min_length=1, max_length=8)
    repeat_days: Optional[list[int]] = Field(default=None, min_length=1, max_length=7)

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value):
        """去除备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

    @field_validator("times")
    @classmethod
    def validate_times(cls, values):
        """校验时间。

        参数：
            values：待写入字段字典。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return None if values is None else _clock_values(values)

    @field_validator("repeat_days")
    @classmethod
    def validate_repeat_days(cls, values):
        """校验重复天数。

        参数：
            values：待写入字段字典。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：repeat_days 仅支持1-7。
        """
        if values is None:
            return None
        if any(value < 1 or value > 7 for value in values):
            raise ValueError("repeat_days 仅支持1-7")
        return sorted(set(values))


class TkMedicationIntake(BaseModel):
    """糖康用药摄入数据模型：糖康用药摄入。"""
    status: Literal["taken", "skipped"]
    taken_at: Optional[datetime] = None
    remark: Optional[str] = Field(default=None, max_length=255)

    _past_time = field_validator("taken_at")(validate_past_datetime)

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value):
        """去除备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None


class TkDietItem(BaseModel):
    """糖康饮食项数据模型：糖康饮食数据项。"""
    food_id: int = Field(gt=0)
    weight_g: float = Field(gt=0, le=5000, allow_inf_nan=False)


class TkDietRecordCreate(BaseModel):
    """糖康饮食记录创建数据模型：糖康饮食记录创建。"""
    meal_type: int = Field(ge=1, le=4)
    eat_at: Optional[datetime] = None
    remark: Optional[str] = Field(default=None, max_length=255)
    photo_url: Optional[str] = Field(default=None, max_length=255)
    items: Optional[list[TkDietItem]] = Field(default=None, max_length=30)
    # 旧版小程序字段（按食物名称 + 热量直接录入，无 food_id）
    food_content: Optional[str] = Field(default=None, max_length=255)
    calories: Optional[float] = Field(default=None, ge=0, le=10000, allow_inf_nan=False)
    amount: Optional[str] = Field(default=None, max_length=30)

    _past_time = field_validator("eat_at")(validate_past_datetime)

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_diet_payload(cls, data):
        """兼容旧版小程序：meal_type 传中文/英文餐别，且只提供 food_content。"""
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        meal_type = normalized.get("meal_type")
        if isinstance(meal_type, str):
            mapping = {
                "早餐": 1, "午餐": 2, "晚餐": 3, "加餐": 4,
                "breakfast": 1, "lunch": 2, "dinner": 3, "snack": 4,
            }
            normalized["meal_type"] = mapping.get(meal_type.strip().lower(), mapping.get(meal_type.strip(), 1))
        return normalized

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value):
        """去除备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def require_items_or_food(self):
        """要求数据项食物。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：items 或 food_content 至少提供一个。
        """
        has_items = bool(self.items)
        has_legacy = bool(self.food_content and self.food_content.strip())
        if not has_items and not has_legacy:
            raise ValueError("items 或 food_content 至少提供一个")
        return self


class TkDietRecordUpdate(BaseModel):
    """糖康饮食记录更新数据模型：糖康饮食记录更新。"""
    meal_type: Optional[int] = None
    eat_at: Optional[datetime] = None
    remark: Optional[str] = Field(default=None, max_length=255)
    photo_url: Optional[str] = Field(default=None, max_length=255)
    items: Optional[list[TkDietItem]] = Field(default=None, max_length=30)
    food_content: Optional[str] = Field(default=None, max_length=255)
    calories: Optional[float] = Field(default=None, ge=0, le=10000, allow_inf_nan=False)
    amount: Optional[str] = Field(default=None, max_length=30)

    _past_time = field_validator("eat_at")(validate_past_datetime)

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_diet_update(cls, data):
        """规范化旧版饮食更新。

        参数：
            data：请求数据。

        返回：
            返回校验/规范化结果，不合法时抛出 ValueError。
        """
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        meal_type = normalized.get("meal_type")
        if isinstance(meal_type, str):
            mapping = {
                "早餐": 1, "午餐": 2, "晚餐": 3, "加餐": 4,
                "breakfast": 1, "lunch": 2, "dinner": 3, "snack": 4,
            }
            normalized["meal_type"] = mapping.get(meal_type.strip().lower(), mapping.get(meal_type.strip(), 1))
        return normalized

    @field_validator("meal_type")
    @classmethod
    def validate_meal_type(cls, value):
        """校验餐次类型。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：餐别无效。
        """
        if value is not None and not 1 <= value <= 4:
            raise ValueError("餐别无效")
        return value


class TkExerciseCreate(BaseModel):
    """糖康运动创建数据模型：糖康运动创建。"""
    exercise_id: Optional[int] = Field(default=None, gt=0)
    exercise_name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    start_at: Optional[datetime] = None
    duration_min: int = Field(ge=1, le=1440)
    intensity: int = Field(default=2, ge=1, le=3)
    met: Optional[float] = Field(default=None, gt=0, le=30, allow_inf_nan=False)
    steps: Optional[int] = Field(default=None, ge=0, le=1000000)
    distance_km: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    remark: Optional[str] = Field(default=None, max_length=255)

    _past_time = field_validator("start_at")(validate_past_datetime)

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value):
        """去除备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

    @model_validator(mode="before")
    @classmethod
    def normalize_miniapp_payload(cls, data):
        """Accept the existing mini-program payload (sport_type/duration/intensity label)."""
        if not isinstance(data, dict):
            return data
        if data.get("exercise_id") is not None or data.get("exercise_name") is not None:
            return data
        if not data.get("sport_type"):
            return data
        normalized = dict(data)
        normalized["exercise_name"] = str(data["sport_type"])[:50]
        duration = data.get("duration_min") or data.get("duration")
        if duration is not None:
            normalized["duration_min"] = duration
        label = data.get("intensity")
        if isinstance(label, str):
            mapping = {
                "低": (1, 3.0),
                "轻度": (1, 3.0),
                "low": (1, 3.0),
                "中": (2, 5.0),
                "中等": (2, 5.0),
                "medium": (2, 5.0),
                "高": (3, 8.0),
                "剧烈": (3, 8.0),
                "high": (3, 8.0),
            }
            intensity_value, met_value = mapping.get(label, (2, 5.0))
            normalized["intensity"] = intensity_value
            normalized.setdefault("met", met_value)
        elif isinstance(label, int):
            normalized.setdefault("met", {1: 3.0, 2: 5.0, 3: 8.0}.get(label, 5.0))
        else:
            normalized.setdefault("met", 5.0)
        return normalized

    @model_validator(mode="after")
    def validate_source(self):
        """校验来源。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：未选择运动项目时，必须提供 exercise_name 和 met。
        """
        if self.exercise_id is None and (self.exercise_name is None or self.met is None):
            raise ValueError("未选择运动项目时，必须提供 exercise_name 和 met")
        return self


class TkExerciseUpdate(BaseModel):
    """糖康运动更新数据模型：糖康运动更新。"""
    exercise_name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    start_at: Optional[datetime] = None
    duration_min: Optional[int] = Field(default=None, ge=1, le=1440)
    intensity: Optional[int] = Field(default=None, ge=1, le=3)
    met: Optional[float] = Field(default=None, gt=0, le=30, allow_inf_nan=False)
    steps: Optional[int] = Field(default=None, ge=0, le=1000000)
    distance_km: Optional[float] = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    remark: Optional[str] = Field(default=None, max_length=255)

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_sport_update(cls, data):
        """兼容旧版小程序：sport_type/duration/intensity 中文或英文强度。"""
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        if not normalized.get("exercise_name") and normalized.get("sport_type"):
            normalized["exercise_name"] = str(normalized["sport_type"])[:50]
        if normalized.get("duration_min") is None and normalized.get("duration") is not None:
            normalized["duration_min"] = normalized["duration"]
        label = normalized.get("intensity")
        if isinstance(label, str):
            mapping = {
                "低": (1, 3.0), "轻度": (1, 3.0), "low": (1, 3.0),
                "中": (2, 5.0), "中等": (2, 5.0), "medium": (2, 5.0),
                "高": (3, 8.0), "剧烈": (3, 8.0), "high": (3, 8.0),
            }
            intensity_value, met_value = mapping.get(label.strip().lower(), mapping.get(label.strip(), (2, 5.0)))
            normalized["intensity"] = intensity_value
            normalized.setdefault("met", met_value)
        return normalized


class TkFamilyBindCreate(BaseModel):
    """糖康家庭Bind创建数据模型：糖康家庭绑定创建。"""
    relative_phone: str = Field(min_length=11, max_length=20)
    relation: str = Field(min_length=1, max_length=20)

    _phone = field_validator("relative_phone", mode="before")(validate_phone)


class TkFamilyPermissionUpdate(BaseModel):
    """糖康家庭权限更新数据模型：糖康家庭权限更新。"""
    permission: int = Field(ge=0, le=7)


class TkReportGenerate(BaseModel):
    """糖康报告Generate数据模型：糖康报告生成。"""
    report_type: Literal[1, 2]
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_period(self):
        """校验时段。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：结束日期不能早于开始日期。
            ValueError：报告周期不能超过一年。
        """
        if self.end_date < self.start_date:
            raise ValueError("结束日期不能早于开始日期")
        if (self.end_date - self.start_date).days > 366:
            raise ValueError("报告周期不能超过一年")
        return self


class TkFeedbackCreate(BaseModel):
    """糖康反馈创建数据模型：糖康反馈创建。"""
    feedback_type: int = Field(default=1, ge=1, le=3)
    content: str = Field(min_length=1, max_length=1000)
    contact: Optional[str] = Field(default=None, max_length=50)
    images: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("content")
    @classmethod
    def strip_content(cls, value):
        """去除内容。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：反馈内容不能为空。
        """
        value = value.strip()
        if not value:
            raise ValueError("反馈内容不能为空")
        return value

    @field_validator("contact")
    @classmethod
    def strip_contact(cls, value):
        """去除联系人。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

    @field_validator("images")
    @classmethod
    def validate_images(cls, values):
        """校验图片。

        参数：
            values：待写入字段字典。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：图片地址必须是 HTTP(S) 或 /uploads/ 路径，且不超过255字符。
        """
        for value in values:
            if len(value) > 255 or not value.startswith(("https://", "http://", "/uploads/")):
                raise ValueError("图片地址必须是 HTTP(S) 或 /uploads/ 路径，且不超过255字符")
        return values


class TkDeviceCreate(BaseModel):
    """糖康设备创建数据模型：糖康设备创建。"""
    device_sn: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
    device_name: str = Field(min_length=1, max_length=50)
    device_type: int = Field(default=1, ge=1, le=5)
    brand: Optional[str] = Field(default=None, max_length=50)
    model: Optional[str] = Field(default=None, max_length=50)

    @field_validator("device_name", "brand", "model")
    @classmethod
    def strip_device_text(cls, value):
        """去除设备文本。

        参数：
            value：字段值。

        返回：
            bool：条件成立返回 True，否则返回 False。
        """
        if value is None:
            return None
        value = value.strip()
        return value or None


class TkDeviceUpdate(BaseModel):
    """糖康设备更新数据模型：糖康设备更新。"""
    device_name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    brand: Optional[str] = Field(default=None, max_length=50)
    model: Optional[str] = Field(default=None, max_length=50)

    @field_validator("device_name", "brand", "model")
    @classmethod
    def strip_optional_device_text(cls, value):
        """去除可选设备文本。

        参数：
            value：字段值。

        返回：
            bool：条件成立返回 True，否则返回 False。
        """
        if value is None:
            return None
        value = value.strip()
        return value or None


class TkUserSettingUpdate(BaseModel):
    """糖康用户设置更新数据模型：糖康用户设置更新。"""
    big_font_mode: Optional[bool] = None
    simple_mode: Optional[bool] = None
    voice_broadcast: Optional[bool] = None
    glucose_unit: Optional[int] = Field(default=None, ge=1, le=2)
    notify_glucose: Optional[bool] = None
    notify_medication: Optional[bool] = None
    notify_report: Optional[bool] = None
    privacy_share: Optional[bool] = None
    theme_color: Optional[str] = Field(default=None, max_length=20)

    @field_validator("theme_color")
    @classmethod
    def validate_theme_color(cls, value):
        """校验themecolor。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。

        异常：
            ValueError：主题色必须是 #RRGGBB 格式。
        """
        if value is None:
            return None
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise ValueError("主题色必须是 #RRGGBB 格式")
        return value.upper()


class TkHealthGoalCreate(BaseModel):
    """糖康健康目标创建数据模型：糖康健康检查目标创建。"""
    goal_type: int = Field(ge=1, le=5)
    target_value: float = Field(gt=0, le=1000000, allow_inf_nan=False)
    unit: str = Field(default="", max_length=20)
    start_date: date = Field(default_factory=date.today)
    end_date: Optional[date] = None
    remark: Optional[str] = Field(default=None, max_length=255)

    @field_validator("remark")
    @classmethod
    def strip_goal_remark(cls, value):
        """去除目标备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def validate_goal_dates(self):
        """校验目标日期。

        返回：
            校验通过返回模型实例自身，不合法时抛出 ValueError。

        异常：
            ValueError：结束日期不能早于开始日期。
        """
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("结束日期不能早于开始日期")
        return self


class TkHealthGoalUpdate(BaseModel):
    """糖康健康目标更新数据模型：糖康健康检查目标更新。"""
    target_value: Optional[float] = Field(default=None, gt=0, le=1000000, allow_inf_nan=False)
    unit: Optional[str] = Field(default=None, max_length=20)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    status: Optional[int] = Field(default=None, ge=0, le=2)
    remark: Optional[str] = Field(default=None, max_length=255)

    @field_validator("remark")
    @classmethod
    def strip_optional_goal_remark(cls, value):
        """去除可选目标备注。

        参数：
            value：字段值。

        返回：
            返回规范化后的字段值（可为 None），不合法时抛出 ValueError。
        """
        return value.strip() or None if value is not None else None

__all__ = ['TkGlucoseAdd', 'TkGlucoseUpdate', 'TkMedicationCreate', 'TkMedicationUpdate', 'TkMedicationIntake', 'TkDietItem', 'TkDietRecordCreate', 'TkDietRecordUpdate', 'TkExerciseCreate', 'TkExerciseUpdate', 'TkFamilyBindCreate', 'TkFamilyPermissionUpdate', 'TkReportGenerate', 'TkFeedbackCreate', 'TkDeviceCreate', 'TkDeviceUpdate', 'TkUserSettingUpdate', 'TkHealthGoalCreate', 'TkHealthGoalUpdate']
