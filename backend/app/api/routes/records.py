"""健康记录接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /glucose/add：新增血糖记录
- GET /glucose/list：列出血糖记录
- GET /glucose/import/template.csv：血糖导入模板
- POST /glucose/import/csv：导入血糖记录
- PUT /glucose/update/{record_id}：更新血糖记录
- DELETE /glucose/delete/{record_id}：删除血糖记录
- GET /glucose/stats：血糖统计
- POST /diet/recognize：识别饮食
- POST /diet/add：新增饮食记录
- GET /diet/list：列出饮食记录
- PUT /diet/update/{record_id}：更新饮食记录
- DELETE /diet/delete/{record_id}：删除饮食记录
- POST /sport/werun：同步微信运动
- POST /sport/add：新增运动记录
- GET /sport/list：列出运动记录
- GET /sport/steps：获取步数
- GET /sport/stats：运动统计
- PUT /sport/update/{record_id}：更新运动记录
- DELETE /sport/delete/{record_id}：删除运动记录
- POST /medicine/add：新增药品记录
- GET /medicine/list：列出药品记录
- PUT /medicine/taken/{record_id}：更新药品已服用记录
- PUT /medicine/update/{record_id}：更新药品记录
- DELETE /medicine/delete/{record_id}：删除药品记录
- GET /medicine/stats：药品统计
- GET /report/summary：报告
"""
import base64
import json
from datetime import date, datetime, timedelta
from typing import Literal, Optional

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from app.api.common import optional_date_range, parse_date_range
from app.api.dependencies import get_current_user
from app.api.schemas import (
    DietAdd,
    DietUpdate,
    GlucoseAdd,
    GlucoseUpdate,
    MedicineAdd,
    MedicineTakenUpdate,
    MedicineUpdate,
    SportAdd,
    SportUpdate,
    WeRunData,
)
from app.config.config import settings
from app.config.rate_limit import enforce_limit, vision_rate_limiter
from app.config.wechat_crypto import decrypt_wechat_data
from app.db.models import User
from app.db.repositories.common import page_payload
from app.db.repositories.diet import add_diet, delete_diet, query_diet, update_diet
from app.db.repositories.audit import write_audit
from app.db.repositories.glucose import add_glucose, delete_glucose, query_glucose, update_glucose
from app.db.repositories.medicine import add_medicine, delete_medicine, query_medicine, update_medicine, update_medicine_taken
from app.db.repositories.sport import add_sport, delete_sport, query_sport, update_sport
from app.db.repositories.stats import glucose_stats, medicine_stats, report_summary, sport_stats
from app.db.repositories.steps import query_daily_steps, sync_wechat_steps
from app.services.wechat_client import WechatServiceError, code2session
from app.services.glucose_import import GlucoseImportError, import_glucose_csv


router = APIRouter(tags=["健康记录"])


def glucose_payload(item) -> dict:
    """血糖数据。

    参数：
        item：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 id、glucose_value、measure_period、record_time、remark、source、source_record_id 字段的字典。
    """
    return {
        "id": item.id,
        "glucose_value": item.glucose_value,
        "measure_period": item.measure_period,
        "record_time": item.record_time,
        "remark": item.remark,
        "source": item.source,
        "source_record_id": item.source_record_id,
    }


def diet_payload(item) -> dict:
    """饮食数据。

    参数：
        item：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 id、meal_type、food_content、meal_time、calories、carbohydrate、protein、fat、fiber、sugar 等 字段的字典。
    """
    return {
        "id": item.id,
        "meal_type": item.meal_type,
        "food_content": item.food_content,
        "meal_time": item.meal_time,
        "calories": item.calories,
        "carbohydrate": item.carbohydrate,
        "protein": item.protein,
        "fat": item.fat,
        "fiber": item.fiber,
        "sugar": item.sugar,
        "remark": item.remark,
    }


def sport_payload(item) -> dict:
    """运动数据。

    参数：
        item：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 id、sport_type、duration、intensity、calories、sport_time、remark 字段的字典。
    """
    return {
        "id": item.id,
        "sport_type": item.sport_type,
        "duration": item.duration,
        "intensity": item.intensity,
        "calories": item.calories,
        "sport_time": item.sport_time,
        "remark": item.remark,
    }


def medicine_payload(item) -> dict:
    """药品数据。

    参数：
        item：已通过 Pydantic 校验的请求体。

    返回：
        dict：包含 id、medicine_name、dosage、is_taken、take_time、remark 字段的字典。
    """
    return {
        "id": item.id,
        "medicine_name": item.medicine_name,
        "dosage": item.dosage,
        "is_taken": item.is_taken,
        "take_time": item.take_time,
        "remark": item.remark,
    }


def list_payload(result, serializer) -> dict:
    """列出数据。

    参数：
        result：结果。
        serializer：参数 serializer。

    返回：
        dict：包含 items、total、page、page_size、data 字段的字典。
    """
    items = [serializer(item) for item in result.items]
    # data 别名兼容旧版小程序，新前端应使用 items/total/page/page_size。
    return {**page_payload(result), "items": items, "data": items}


@router.post("/glucose/add")
async def add_glucose_record(item: GlucoseAdd, current_user: User = Depends(get_current_user)):
    """新增血糖记录（POST /glucose/add）。

    参数：
        item (GlucoseAdd)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、id 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    record_id = await add_glucose(
        current_user.username,
        item.glucose_value,
        item.measure_period,
        item.remark,
        item.record_time,
    )
    return {"msg": "血糖记录新增成功", "id": record_id}


@router.get("/glucose/list")
async def list_glucose_record(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出血糖记录（GET /glucose/list）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：分页结果，包含 items、data、total、page、page_size。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = optional_date_range(start, end)
    result = await query_glucose(current_user.username, start_dt, end_dt, page, page_size)
    return list_payload(result, glucose_payload)


@router.get("/glucose/import/template.csv")
async def glucose_import_template(current_user: User = Depends(get_current_user)):
    """血糖导入模板（GET /glucose/import/template.csv）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        Response：直接返回给客户端的响应（如 CSV 文件流）。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    content = "record_time,glucose_value,measure_period,source_record_id\r\n"
    return Response(
        content=("\ufeff" + content).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="glucose_import_template.csv"'},
    )


@router.post("/glucose/import/csv")
async def import_glucose_records(
    file: UploadFile = File(...),
    source: str = Query("csv", min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    current_user: User = Depends(get_current_user),
):
    """导入血糖记录（POST /glucose/import/csv）。

    参数：
        file (UploadFile)：文件。
        source (str)：来源。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：处理后的 result（导入血糖记录（POST /glucose/import/csv） 的结果）。

    异常：
        HTTPException(415)：请上传 .csv 文件。
        HTTPException(415)：文件类型必须是 CSV。
        HTTPException(413)：CSV 文件不能超过5MB。
        HTTPException(422)：透传底层异常信息（exc）。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if file.filename and not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="请上传 .csv 文件")
    if file.content_type not in {
        None,
        "text/csv",
        "application/csv",
        "application/vnd.ms-excel",
        "text/plain",
        "application/octet-stream",
    }:
        raise HTTPException(status_code=415, detail="文件类型必须是 CSV")
    content = await file.read(settings.MAX_GLUCOSE_IMPORT_BYTES + 1)
    await file.close()
    if len(content) > settings.MAX_GLUCOSE_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="CSV 文件不能超过5MB")
    try:
        result = await import_glucose_csv(current_user.username, content, source)
    except GlucoseImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await write_audit(
        actor_username=current_user.username,
        action="import_glucose_csv",
        resource_type="blood_glucose_record",
        owner_username=current_user.username,
        detail={
            "source": source,
            "rows_in_file": result["rows_in_file"],
            "imported": result["imported"],
            "duplicates": result["duplicates"],
        },
    )
    return result


@router.put("/glucose/update/{record_id}")
async def update_glucose_record(record_id: int, item: GlucoseUpdate, current_user: User = Depends(get_current_user)):
    """更新血糖记录（PUT /glucose/update/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        item (GlucoseUpdate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权更新。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    ok = await update_glucose(
        current_user.username,
        record_id,
        glucose_value=item.glucose_value,
        measure_period=item.measure_period,
        remark=item.remark,
        record_time=item.record_time,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="记录不存在或无权更新")
    return {"msg": "血糖记录更新成功"}


@router.delete("/glucose/delete/{record_id}")
async def delete_glucose_record(record_id: int, current_user: User = Depends(get_current_user)):
    """删除血糖记录（DELETE /glucose/delete/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await delete_glucose(current_user.username, record_id):
        raise HTTPException(status_code=404, detail="记录不存在或无权删除")
    return {"msg": "删除成功"}


@router.get("/glucose/stats")
async def glucose_statistics(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    days: int = Query(7, ge=1, le=90),
):
    """血糖统计（GET /glucose/stats）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = parse_date_range(start, end, default_days=days, max_days=366)
    return await glucose_stats(
        current_user.username,
        start_dt,
        end_dt,
        current_user.target_glucose_min,
        current_user.target_glucose_max,
    )


# 饮食图片识别的系统提示词：约定返回 JSON 字段与估算口径，避免模型输出自由文本。
FOOD_RECOGNITION_PROMPT = (
    "你是临床营养与糖尿病饮食管理助手。请仔细识别图片中的食物（主食、菜肴、汤饮、水果等），"
    "结合烹饪方式（如油炸、加糖、勾芡）和常见餐具/手掌参照估算份量。"
    "多种食物时 food 用中文顿号“、”连接并按占比从大到小排列（最多5种）；"
    "grams、calories、carbohydrate、protein、fat、fiber、sugar 均为图片中全部食物的合计估算，"
    "单位分别为 g 和 kcal。看不清或无法判断时数值填 null，不要编造；完全无法识别食物时 food 填“未知食物”。"
    "严格只返回JSON："
    "{\"food\":\"食物名称\",\"grams\":数字或null,\"calories\":数字或null,"
    "\"carbohydrate\":数字或null,\"protein\":数字或null,"
    "\"fat\":数字或null,\"fiber\":数字或null,\"sugar\":数字或null}"
)


def _is_supported_image(content: bytes) -> bool:
    """通过文件魔数判断是否为 JPEG / PNG / WebP，不信任客户端声明的 MIME。"""
    return bool(
        content.startswith(b"\xff\xd8\xff")
        or content.startswith(b"\x89PNG\r\n\x1a\n")
        or (content.startswith(b"RIFF") and content[8:12] == b"WEBP")
    )


def _extract_model_text(response_data: dict) -> str:
    """取出模型回复正文，并剥离 Markdown 代码围栏或 JSON 前后的说明文字。

    异常：
        HTTPException(502)：正文为空（推理模型可能把 token 全用在 reasoning 上）。
    """
    choice = response_data["choices"][0]
    text = (choice["message"].get("content") or "").strip()
    if not text:
        raise HTTPException(status_code=502, detail="视觉识别结果为空，请重试或手动录入")
    if text.startswith("```"):
        return text.strip("`").removeprefix("json").strip()
    # 模型偶尔在 JSON 前后附带说明文字，截取首个对象再解析
    match = re.search(r"\{[\s\S]*\}", text)
    return match.group(0) if match else text


def _optional_estimate(info: dict, name: str, maximum: float) -> Optional[float]:
    """读取模型给出的营养估算值：缺失返回 None，越界视为无效，最多保留 1 位小数。"""
    value = info.get(name)
    if value is None:
        return None
    number = float(value)
    if not 0 <= number <= maximum:
        return None
    return round(number, 1)


def _normalize_recognition(info: dict) -> dict:
    """把模型 JSON 规范化为前端使用的识别结果（防御缺字段、越界与超长文本）。"""
    food = str(info.get("food") or "未知食物").strip()[:100] or "未知食物"
    grams = _optional_estimate(info, "grams", 10000)
    calories_value = _optional_estimate(info, "calories", 10000)
    calories = int(round(calories_value)) if calories_value is not None else None
    nutrition = {
        key: _optional_estimate(info, key, 1000)
        for key in ("carbohydrate", "protein", "fat", "fiber", "sugar")
    }
    return {
        "food": food,
        "grams": grams,
        "calories": calories,
        **nutrition,
        "is_estimate": True,
        "disclaimer": "营养值为图片模型估算，仅供参考，建议按实际份量核对。",
    }


async def _request_vision_estimate(content: bytes, mime: str) -> dict:
    """调用视觉模型识别饮食图片并解析结果。

    异常：
        HTTPException(502)：上游请求失败、返回非 JSON 或字段类型异常。
    """
    data_url = f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"
    payload = {
        "model": settings.MIMO_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": data_url}},
                    {"type": "text", "text": FOOD_RECOGNITION_PROMPT},
                ],
            }
        ],
        "max_tokens": 4096,
    }
    try:
        async with httpx.AsyncClient(timeout=settings.VISION_REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.post(
                settings.MIMO_BASE_URL.rstrip("/") + "/chat/completions",
                headers={"Authorization": "Bearer " + settings.MIMO_API_KEY},
                json=payload,
            )
        response.raise_for_status()
        result_text = _extract_model_text(response.json())
        return _normalize_recognition(json.loads(result_text))
    except HTTPException:
        # 上层明确的 502 文案（如结果为空）直接透传，避免被下面的兜底覆盖。
        raise
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, json.JSONDecodeError):
        raise HTTPException(status_code=502, detail="视觉识别服务调用或结果解析失败")


@router.post("/diet/recognize")
async def recognize_diet(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """识别饮食图片并估算营养（POST /diet/recognize）。

    处理流程：限流 → 读取并校验图片（非空、大小、魔数与 MIME）→ 校验模型配置 →
    调用视觉模型 → 规范化返回。识别结果仅为估算，前端需保留免责声明。

    异常：
        HTTPException(400)：图片内容为空。
        HTTPException(413)：图片大小超过 ``MAX_IMAGE_BYTES``。
        HTTPException(415)：不是受支持的 JPEG / PNG / WebP 图片。
        HTTPException(503)：视觉识别服务未配置。
        HTTPException(502)：模型调用失败、结果为空或解析失败。
        HTTPException(429)：超过图片识别限流配额。
    """
    await enforce_limit(vision_rate_limiter, f"user:{current_user.username}")
    content = await file.read(settings.MAX_IMAGE_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="图片内容为空")
    if len(content) > settings.MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="图片大小不能超过5MB")
    if not _is_supported_image(content) or not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=415, detail="仅支持 JPEG、PNG、WebP 图片")
    if not settings.MIMO_API_KEY or not settings.MIMO_BASE_URL:
        raise HTTPException(status_code=503, detail="视觉识别服务未配置")
    return await _request_vision_estimate(content, file.content_type or "image/jpeg")


@router.post("/diet/add")
async def add_diet_record(item: DietAdd, current_user: User = Depends(get_current_user)):
    """新增饮食记录（POST /diet/add）。

    参数：
        item (DietAdd)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、id 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    record_id = await add_diet(
        current_user.username,
        item.meal_type,
        item.food_content,
        item.carbohydrate,
        item.calories,
        item.remark,
        item.meal_time,
        protein=item.protein,
        fat=item.fat,
        fiber=item.fiber,
        sugar=item.sugar,
    )
    return {"msg": "饮食记录新增成功", "id": record_id}


@router.get("/diet/list")
async def list_diet_record(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出饮食记录（GET /diet/list）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：分页结果，包含 items、data、total、page、page_size。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = optional_date_range(start, end)
    result = await query_diet(current_user.username, start_dt, end_dt, page, page_size)
    return list_payload(result, diet_payload)


@router.put("/diet/update/{record_id}")
async def update_diet_record(record_id: int, item: DietUpdate, current_user: User = Depends(get_current_user)):
    """更新饮食记录（PUT /diet/update/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        item (DietUpdate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权更新。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    ok = await update_diet(
        current_user.username,
        record_id,
        meal_type=item.meal_type,
        food_content=item.food_content,
        carbohydrate=item.carbohydrate,
        protein=item.protein,
        fat=item.fat,
        fiber=item.fiber,
        sugar=item.sugar,
        calories=item.calories,
        remark=item.remark,
        meal_time=item.meal_time,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="记录不存在或无权更新")
    return {"msg": "饮食记录更新成功"}


@router.delete("/diet/delete/{record_id}")
async def delete_diet_record(record_id: int, current_user: User = Depends(get_current_user)):
    """删除饮食记录（DELETE /diet/delete/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await delete_diet(current_user.username, record_id):
        raise HTTPException(status_code=404, detail="记录不存在或无权删除")
    return {"msg": "删除成功"}


@router.post("/sport/werun")
async def sync_werun(item: WeRunData, current_user: User = Depends(get_current_user)):
    """同步微信运动（POST /sport/werun）。

    参数：
        item (WeRunData)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 today_steps、week_steps、synced 字段的字典。

    异常：
        HTTPException(502)：透传底层异常信息（exc）。
        HTTPException(403)：微信账号与当前登录账号不一致。
        ValueError：openId 不匹配。
        HTTPException(400)：步数数据解密或校验失败。
        HTTPException(400)：步数数据格式无效。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
        ValueError：参数取值不合法时抛出。
    """
    try:
        session_data = await code2session(item.code)
    except WechatServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not current_user.wx_openid or session_data.get("openid") != current_user.wx_openid:
        raise HTTPException(status_code=403, detail="微信账号与当前登录账号不一致")
    try:
        decoded = decrypt_wechat_data(
            session_data["session_key"],
            item.encryptedData,
            item.iv,
            expected_appid=settings.WECHAT_APPID,
        )
        if decoded.get("openId") and decoded["openId"] != current_user.wx_openid:
            raise ValueError("openId 不匹配")
    except (KeyError, ValueError):
        raise HTTPException(status_code=400, detail="步数数据解密或校验失败")
    step_list = decoded.get("stepInfoList", [])
    if not isinstance(step_list, list):
        raise HTTPException(status_code=400, detail="步数数据格式无效")
    synced = await sync_wechat_steps(current_user.username, step_list)
    today = datetime.now().astimezone().date().isoformat()
    today_steps = next((row["steps"] for row in synced if row["date"] == today), 0)
    week = await query_daily_steps(current_user.username, days=7)
    return {"today_steps": today_steps, "week_steps": week[-7:], "synced": synced}


@router.post("/sport/add")
async def add_sport_record(item: SportAdd, current_user: User = Depends(get_current_user)):
    """新增运动记录（POST /sport/add）。

    参数：
        item (SportAdd)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、id 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    record_id = await add_sport(
        current_user.username,
        item.sport_type,
        item.duration,
        item.intensity,
        item.remark,
        item.sport_time,
        current_user.weight,
    )
    return {"msg": "运动记录新增成功", "id": record_id}


@router.get("/sport/list")
async def list_sport_record(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出运动记录（GET /sport/list）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：分页结果，包含 items、data、total、page、page_size。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = optional_date_range(start, end)
    result = await query_sport(current_user.username, start_dt, end_dt, page, page_size)
    return list_payload(result, sport_payload)


@router.get("/sport/steps")
async def get_steps(current_user: User = Depends(get_current_user), days: int = Query(7, ge=1, le=90)):
    """获取步数（GET /sport/steps）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        dict：包含 data 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return {"data": await query_daily_steps(current_user.username, days)}


@router.get("/sport/stats")
async def sport_statistics(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    days: int = Query(7, ge=1, le=90),
):
    """运动统计（GET /sport/stats）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = parse_date_range(start, end, default_days=days, max_days=366)
    return await sport_stats(current_user.username, start_dt, end_dt)


@router.put("/sport/update/{record_id}")
async def update_sport_record(record_id: int, item: SportUpdate, current_user: User = Depends(get_current_user)):
    """更新运动记录（PUT /sport/update/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        item (SportUpdate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权更新。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    ok = await update_sport(
        current_user.username,
        record_id,
        sport_type=item.sport_type,
        duration=item.duration,
        intensity=item.intensity,
        remark=item.remark,
        sport_time=item.sport_time,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="记录不存在或无权更新")
    return {"msg": "运动记录更新成功"}


@router.delete("/sport/delete/{record_id}")
async def delete_sport_record(record_id: int, current_user: User = Depends(get_current_user)):
    """删除运动记录（DELETE /sport/delete/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await delete_sport(current_user.username, record_id):
        raise HTTPException(status_code=404, detail="记录不存在或无权删除")
    return {"msg": "删除成功"}


@router.post("/medicine/add")
async def add_medicine_record(item: MedicineAdd, current_user: User = Depends(get_current_user)):
    """新增药品记录（POST /medicine/add）。

    参数：
        item (MedicineAdd)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、id 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    record_id = await add_medicine(
        current_user.username,
        item.medicine_name,
        item.dosage,
        item.is_taken,
        item.remark,
        item.take_time,
    )
    return {"msg": "用药记录新增成功", "id": record_id}


@router.get("/medicine/list")
async def list_medicine_record(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出药品记录（GET /medicine/list）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：分页结果，包含 items、data、total、page、page_size。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = optional_date_range(start, end)
    result = await query_medicine(current_user.username, start_dt, end_dt, page, page_size)
    return list_payload(result, medicine_payload)


@router.put("/medicine/taken/{record_id}")
async def update_medicine_taken_record(record_id: int, item: MedicineTakenUpdate, current_user: User = Depends(get_current_user)):
    """更新药品已服用记录（PUT /medicine/taken/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        item (MedicineTakenUpdate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权更新。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await update_medicine_taken(current_user.username, record_id, item.is_taken):
        raise HTTPException(status_code=404, detail="记录不存在或无权更新")
    return {"msg": "状态更新成功"}


@router.put("/medicine/update/{record_id}")
async def update_medicine_record(record_id: int, item: MedicineUpdate, current_user: User = Depends(get_current_user)):
    """更新药品记录（PUT /medicine/update/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        item (MedicineUpdate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权更新。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    ok = await update_medicine(
        current_user.username,
        record_id,
        medicine_name=item.medicine_name,
        dosage=item.dosage,
        is_taken=item.is_taken,
        remark=item.remark,
        take_time=item.take_time,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="记录不存在或无权更新")
    return {"msg": "用药记录更新成功"}


@router.delete("/medicine/delete/{record_id}")
async def delete_medicine_record(record_id: int, current_user: User = Depends(get_current_user)):
    """删除药品记录（DELETE /medicine/delete/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：记录不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await delete_medicine(current_user.username, record_id):
        raise HTTPException(status_code=404, detail="记录不存在或无权删除")
    return {"msg": "删除成功"}


@router.get("/medicine/stats")
async def medicine_statistics(
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    days: int = Query(7, ge=1, le=90),
):
    """药品统计（GET /medicine/stats）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        start (Optional[date])：开始日期（含）。
        end (Optional[date])：结束日期（含）。
        days (int)：统计天数（决定默认查询区间长度）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    start_dt, end_dt = parse_date_range(start, end, default_days=days, max_days=366)
    return await medicine_stats(current_user.username, start_dt, end_dt)


@router.get("/report/summary")
async def report(
    current_user: User = Depends(get_current_user),
    type: Literal["day", "week", "month"] = Query("week"),
):
    """报告（GET /report/summary）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        type (Literal['day', 'week', 'month'])：类型。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    today = date.today()
    if type == "day":
        start_date = today
    elif type == "week":
        start_date = today - timedelta(days=6)
    else:
        start_date = today.replace(day=1)
    start_dt, end_dt = parse_date_range(start_date, today, max_days=31)
    return await report_summary(
        current_user.username,
        start_dt,
        end_dt,
        type,
        current_user.target_glucose_min,
        current_user.target_glucose_max,
    )
