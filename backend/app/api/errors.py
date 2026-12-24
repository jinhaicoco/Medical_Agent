"""统一异常处理模块。

提供两项全局能力：
1. 把 FastAPI/Pydantic 的英文参数校验错误转成中文可读提示，前端可直接 toast；
2. 未捕获异常统一记录带 request_id 的异常日志，并返回结构化 JSON（不泄露堆栈）。
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


logger = logging.getLogger(__name__)

# 常见请求字段的中文名称，用于把校验错误翻译成用户能看懂的提示
_FIELD_LABELS = {
    "glucose_value": "血糖值",
    "measure_period": "测量时段",
    "record_time": "记录时间",
    "meal_type": "餐别",
    "meal_time": "用餐时间",
    "eat_at": "用餐时间",
    "food_content": "食物名称",
    "weight_g": "重量",
    "calories": "热量",
    "carbohydrate": "碳水化合物",
    "protein": "蛋白质",
    "fat": "脂肪",
    "duration_min": "运动时长",
    "intensity": "运动强度",
    "sport_type": "运动类型",
    "exercise_name": "运动名称",
    "start_at": "开始时间",
    "drug_name": "药品名称",
    "dosage": "剂量",
    "dosage_unit": "剂量单位",
    "times": "服药时间",
    "repeat_days": "重复日期",
    "device_sn": "设备编号",
    "device_name": "设备名称",
    "device_type": "设备类型",
    "remark": "备注",
    "keyword": "关键词",
    "content": "内容",
    "phone": "手机号",
    "password": "密码",
    "username": "用户名",
    "nickname": "昵称",
    "title": "标题",
    "message": "消息内容",
    "role": "角色",
}


def _field_label(loc: Any) -> str:
    """从校验错误位置中取出字段名并转为中文标签。"""
    parts = [str(part) for part in (loc or ()) if part not in ("body", "query", "path")]
    if not parts:
        return "请求参数"
    field = parts[-1]
    label = _FIELD_LABELS.get(field, field)
    if len(parts) > 1:
        prefix = ".".join(parts[:-1])
        return f"{prefix}.{label}"
    return label


def _translate_validation_error(error: dict) -> str:
    """把单条 Pydantic 校验错误翻译成中文提示。"""
    error_type = str(error.get("type") or "")
    ctx = error.get("ctx") or {}
    label = _field_label(error.get("loc"))
    if error_type == "missing":
        return f"缺少必填项：{label}"
    if error_type in ("int_parsing", "float_parsing", "decimal_parsing", "int_type"):
        return f"{label}必须是数字"
    if error_type == "string_too_long":
        return f"{label}过长（最多 {ctx.get('max_length', '')} 个字符）"
    if error_type == "string_too_short":
        return f"{label}过短（至少 {ctx.get('min_length', '')} 个字符）"
    if error_type in ("string_type", "str_type"):
        return f"{label}必须是文本"
    if error_type in ("greater_than", "greater_than_equal"):
        return f"{label}不能小于 {ctx.get('gt', ctx.get('ge', ''))}"
    if error_type in ("less_than", "less_than_equal"):
        return f"{label}不能大于 {ctx.get('lt', ctx.get('le', ''))}"
    if error_type in ("date_parsing", "date_from_datetime_parsing", "date_type"):
        return f"{label}日期格式应为 YYYY-MM-DD"
    if error_type in ("datetime_parsing", "datetime_from_date_parsing", "datetime_type"):
        return f"{label}时间格式不正确"
    if error_type == "time_parsing":
        return f"{label}时间格式应为 HH:MM"
    if error_type == "bool_parsing":
        return f"{label}应为布尔值"
    if error_type == "literal_error":
        return f"{label}取值不在允许范围内"
    if error_type == "list_type":
        return f"{label}应为列表"
    if error_type == "json_invalid":
        return "请求体不是合法的 JSON"
    return f"{label}格式不正确"


def register_exception_handlers(application: FastAPI) -> None:
    """注册全局异常处理器。

    参数：
        application（FastAPI）：FastAPI 应用实例。
    """

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """参数校验失败：返回中文提示（保持 FastAPI 的 422 结构）。"""
        detail = [
            {
                "loc": list(error.get("loc") or ()),
                "msg": _translate_validation_error(error),
                "type": error.get("type"),
            }
            for error in (exc.errors() or [])
        ]
        if not detail:
            detail = [{"loc": [], "msg": "请求参数不正确", "type": "value_error"}]
        return JSONResponse(status_code=422, content={"detail": detail})

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        """未捕获异常：记录带 request_id 的堆栈，返回统一 JSON。"""
        request_id = getattr(request.state, "request_id", "") or ""
        logger.exception(
            "未处理异常 request_id=%s method=%s path=%s",
            request_id,
            request.method,
            request.url.path,
            exc_info=exc,
        )
        content = {"detail": "服务器内部错误，请稍后重试"}
        if request_id:
            content["request_id"] = request_id
        return JSONResponse(status_code=500, content=content)
