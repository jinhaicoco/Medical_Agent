"""糖康模式（tangkang schema）饮食与运动记录接口路由模块（FastAPI APIRouter）。

包含以下接口：
- GET /diet/foods：搜索糖康食物
- POST /diet/add：新增糖康饮食
- GET /diet/list：列出糖康饮食
- DELETE /diet/delete/{record_id}：删除糖康饮食
- PUT /diet/update/{record_id}：更新糖康饮食
- POST /diet/recognize：识别糖康饮食
- GET /diet/summary：糖康饮食摘要
- GET /sport/exercises：列出糖康运动
- POST /sport/add：新增糖康运动
- GET /sport/list：列出糖康运动
- DELETE /sport/delete/{record_id}：删除糖康运动
- PUT /sport/update/{record_id}：更新糖康运动
- POST /sport/werun：同步糖康微信运动
- GET /sport/summary：糖康运动摘要

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
import base64
import json
import re
from datetime import date, datetime, time as dt_time, timedelta
from typing import Optional

import httpx
from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, UploadFile

from app.api.common import like_contains
from app.api.schemas.tangkang import TkDietRecordCreate, TkDietRecordUpdate, TkExerciseCreate, TkExerciseUpdate
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.config.config import settings
from app.config.rate_limit import enforce_limit, vision_rate_limiter
from app.db import tangkang


router = APIRouter(tags=["TangKang 饮食与运动"])

MEAL_NAME = {1: "早餐", 2: "午餐", 3: "晚餐", 4: "加餐"}
INTENSITY_NAME = {1: "低", 2: "中", 3: "高"}
DEFAULT_WEIGHT_KG = 65.0


def _parse_legacy_food(food_content: str, amount: Optional[str], calories: Optional[float]) -> dict:
    """从旧版小程序的 food_content（如“白米饭 100克”）解析食物名与克重。"""
    content = (food_content or "").strip()
    name = content
    weight_g = 100.0
    parts = content.rsplit(" ", 1)
    if len(parts) == 2 and parts[1].strip():
        name = parts[0].strip() or content
        suffix = parts[1]
    else:
        suffix = amount or ""
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)", suffix or "")
    if match:
        try:
            value = float(match.group(1))
            if "克" in suffix or "g" in suffix.lower() or not suffix:
                weight_g = value if value > 0 else 100.0
            else:
                # 份/碗/毫升等没有统一克重换算，按默认 100g 估算
                weight_g = 100.0
        except ValueError:
            weight_g = 100.0
    return {"name": name[:100] or "饮食记录", "weight_g": max(1.0, min(weight_g, 5000.0)), "calories": calories}


async def _build_legacy_item(record: dict, kcal_hint: Optional[float]) -> dict:
    """构建旧版数据项。

    参数：
        record (dict)：记录。
        kcal_hint (Optional[float])：参数 kcal_hint。

    返回：
        dict：包含 food_id、food_name、weight_g、calorie、carbohydrate、protein、fat、gi 字段的字典。
    """
    parsed = _parse_legacy_food(record["food_content"], record.get("amount"), kcal_hint)
    food_name_key = parsed["name"]
    food_name_like = like_contains(food_name_key)
    food = await tangkang.fetch_one(
        """
        SELECT id, calorie, carbohydrate, protein, fat, gi
          FROM tk_food
         WHERE status=1 AND (food_name=%s OR food_name LIKE %s OR alias LIKE %s)
         ORDER BY (food_name=%s) DESC, is_common DESC, id
         LIMIT 1
        """,
        (food_name_key, food_name_like, food_name_like, food_name_key),
    )
    if food is not None:
        factor = parsed["weight_g"] / 100.0
        return {
            "food_id": int(food["id"]),
            "food_name": parsed["name"],
            "weight_g": parsed["weight_g"],
            "calorie": round(float(food["calorie"]) * factor, 1),
            "carbohydrate": round(float(food["carbohydrate"]) * factor, 1),
            "protein": round(float(food["protein"]) * factor, 1),
            "fat": round(float(food["fat"]) * factor, 1),
            "gi": food["gi"],
        }
    return {
        "food_id": None,
        "food_name": parsed["name"],
        "weight_g": parsed["weight_g"],
        "calorie": round(float(kcal_hint or 0), 1),
        "carbohydrate": 0.0,
        "protein": 0.0,
        "fat": 0.0,
        "gi": None,
    }


async def _insert_diet_item(record_id: int, item: dict) -> None:
    """插入饮食数据项。

    参数：
        record_id (int)：记录 ID。
        item (dict)：已通过 Pydantic 校验的请求体。

    返回：
        无返回值。
    """
    await tangkang.execute(
        """
        INSERT INTO tk_diet_record_item
            (record_id, food_id, food_name, weight_g, calorie, carbohydrate, protein, fat, gi)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            record_id,
            item["food_id"],
            item["food_name"],
            item["weight_g"],
            item["calorie"],
            item["carbohydrate"],
            item["protein"],
            item["fat"],
            item["gi"],
        ),
    )


async def _refresh_diet_totals(record_id: int, user_id: int) -> None:
    """刷新饮食总数。

    参数：
        record_id (int)：记录 ID。
        user_id (int)：用户 ID。

    返回：
        无返回值。
    """
    await tangkang.execute(
        """
        UPDATE tk_diet_record r
           SET total_calorie = (SELECT COALESCE(SUM(calorie),0) FROM tk_diet_record_item WHERE record_id=r.id),
               total_carb = (SELECT COALESCE(SUM(carbohydrate),0) FROM tk_diet_record_item WHERE record_id=r.id),
               total_protein = (SELECT COALESCE(SUM(protein),0) FROM tk_diet_record_item WHERE record_id=r.id),
               total_fat = (SELECT COALESCE(SUM(fat),0) FROM tk_diet_record_item WHERE record_id=r.id)
         WHERE r.id=%s AND r.user_id=%s
        """,
        (record_id, user_id),
    )


FOOD_RECOGNITION_PROMPT = (
    "你是临床营养与糖尿病饮食管理助手。请仔细识别图片中的食物（主食、菜肴、汤饮、水果等），"
    "结合烹饪方式（如油炸、加糖、勾芡）和常见餐具/手掌参照估算份量。"
    "food 只填这道菜/这餐的简短名称（2~10字，如“红油米粉”“番茄炒蛋”“白米饭”），"
    "不要把配料逐个写进 food；如果图片里是几种相互独立的食物拼成一餐，"
    "food 用中文顿号“、”连接各食物名称（最多3种，如“米饭、番茄炒蛋”）。"
    "ingredients 填这道菜的主要配料/食材明细，用中文顿号“、”连接"
    "（如“米粉、红油汤、小葱、香菜、肉酱”），按主次排列，最多10项；单一食材或无法分辨配料时填 null。"
    "grams、calories、carbohydrate、protein、fat、fiber、sugar 均为图片中全部食物的合计估算，"
    "单位分别为 g 和 kcal。看不清或无法判断时数值填 null，不要编造；"
    "完全无法识别食物时 food 填“未知食物”，ingredients 填 null。"
    "严格只返回JSON："
    "{\"food\":\"菜品名称\",\"ingredients\":\"配料明细或null\",\"grams\":数字或null,"
    "\"calories\":数字或null,\"carbohydrate\":数字或null,\"protein\":数字或null,"
    "\"fat\":数字或null,\"fiber\":数字或null,\"sugar\":数字或null}"
)
NUTRITION_KEYS = ("carbohydrate", "protein", "fat", "fiber", "sugar")
UNKNOWN_FOOD = "未知食物"


def _is_supported_image(content: bytes) -> bool:
    """通过文件头魔数判断是否为 JPEG / PNG / WebP 图片。"""
    return (
        content.startswith(b"\xff\xd8\xff")
        or content.startswith(b"\x89PNG\r\n\x1a\n")
        or (content.startswith(b"RIFF") and content[8:12] == b"WEBP")
    )


def _extract_model_text(response_data: dict) -> str:
    """从模型响应中取出正文文本（忽略 reasoning 内容）。"""
    choice = response_data["choices"][0]
    return (choice["message"].get("content") or "").strip()


def _load_json_object(result_text: str) -> dict:
    """解析模型返回的 JSON，兼容 ```json 代码块和 JSON 前后的说明文字。"""
    if result_text.startswith("```"):
        result_text = result_text.strip("`").removeprefix("json").strip()
    else:
        match = re.search(r"\{[\s\S]*\}", result_text)
        if match:
            result_text = match.group(0)
    return json.loads(result_text)


async def _request_vision_estimate(content: bytes, mime: str) -> dict:
    """调用视觉模型识别食物图片，返回解析后的 JSON 字典。"""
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
    async with httpx.AsyncClient(timeout=settings.VISION_REQUEST_TIMEOUT_SECONDS) as client:
        response = await client.post(
            settings.MIMO_BASE_URL.rstrip("/") + "/chat/completions",
            headers={"Authorization": "Bearer " + settings.MIMO_API_KEY},
            json=payload,
        )
    response.raise_for_status()
    result_text = _extract_model_text(response.json())
    if not result_text:
        # 推理模型 max_tokens 过小时可能把额度全用于 reasoning_content，导致正文为空
        raise HTTPException(status_code=502, detail="视觉识别结果为空，请重试或手动录入")
    return _load_json_object(result_text)


def _optional_estimate(info: dict, name: str, maximum: float) -> Optional[float]:
    """读取可选数值估算；缺失或超出合理范围时返回 None。"""
    value = info.get(name)
    if value is None:
        return None
    number = float(value)
    if not 0 <= number <= maximum:
        return None
    return round(number, 1)


def _normalize_recognition(info: dict) -> dict:
    """将模型返回的字段整理为接口输出：校验名称、拆分误写在 food 里的配料、限制数值范围。"""
    food = str(info.get("food") or UNKNOWN_FOOD).strip()[:100] or UNKNOWN_FOOD
    ingredients = str(info.get("ingredients") or "").strip()[:200] or None
    if ingredients is None and food != UNKNOWN_FOOD:
        # 模型偶尔仍把配料列表写进 food（如“米粉、红油汤、小葱、香菜、肉酱”）：
        # 出现 3 项及以上时把首项当作菜名，其余保留为配料明细。
        parts = [part.strip() for part in food.split("、") if part.strip()]
        if len(parts) >= 3:
            food = parts[0][:100]
            ingredients = "、".join(parts)[:200]

    grams = _optional_estimate(info, "grams", 10000)
    calories_value = _optional_estimate(info, "calories", 10000)
    calories = int(round(calories_value)) if calories_value is not None else None
    nutrition = {key: _optional_estimate(info, key, 1000) for key in NUTRITION_KEYS}
    return {
        "food": food,
        "ingredients": ingredients,
        "grams": grams,
        "calories": calories,
        **nutrition,
    }


def _page(total: int, items: list, page: int, page_size: int) -> dict:
    # data 别名兼容现有小程序；新前端使用 items。
    """页面。

    参数：
        total (int)：总数。
        items (list)：数据对象列表。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：包含 items、data、total、page、page_size 字段的字典。
    """
    return {"items": items, "data": items, "total": total, "page": page, "page_size": page_size}


@router.get("/diet/foods")
async def search_tangkang_foods(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    search: Optional[str] = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """搜索糖康食物（GET /diet/foods）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        search (Optional[str])：搜索。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        结果：`_page` 的处理结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    conditions = ["status=1"]
    params: list = []
    if search and search.strip():
        conditions.append("(food_name LIKE %s OR alias LIKE %s)")
        pattern = like_contains(search)
        params.extend([pattern, pattern])
    where = " AND ".join(conditions)
    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM tk_food WHERE {where}", tuple(params)
    )
    rows = await tangkang.fetch_all(
        f"""
        SELECT id, food_name, alias, category, gi, gl, calorie, carbohydrate,
               protein, fat, fiber, default_weight
          FROM tk_food WHERE {where}
         ORDER BY is_common DESC, food_name
         LIMIT %s OFFSET %s
        """,
        tuple(params) + (page_size, (page - 1) * page_size),
    )
    return _page(int(total_row["total"]) if total_row else 0, rows, page, page_size)


async def _create_legacy_diet_record(item: TkDietRecordCreate, user_id: int) -> int:
    """兼容旧版小程序：只传 ``food_content + calories``，先建记录再写入单条明细。"""
    legacy = {
        "food_content": item.food_content or "",
        "amount": item.amount,
    }
    built = await _build_legacy_item(legacy, item.calories)
    async with tangkang.connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO tk_diet_record
                    (user_id, meal_type, eat_at, total_calorie, total_carb,
                     total_protein, total_fat, photo_url, remark)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    item.meal_type,
                    item.eat_at or datetime.now(),
                    built["calorie"],
                    built["carbohydrate"],
                    built["protein"],
                    built["fat"],
                    item.photo_url,
                    item.remark,
                ),
            )
            record_id = int(cursor.lastrowid)
    await _insert_diet_item(record_id, built)
    return record_id


async def _create_structured_diet_record(item: TkDietRecordCreate, user_id: int) -> int:
    """新版点选食物：校验食物上架状态，建记录后逐条调用存储过程写入明细。

    异常：
        HTTPException(400)：存在不存在或已下架的食物 ID。
    """
    food_ids = sorted({entry.food_id for entry in item.items})
    placeholders = ", ".join(["%s"] * len(food_ids))
    available = {
        int(row["id"])
        for row in await tangkang.fetch_all(
            f"SELECT id FROM tk_food WHERE status=1 AND id IN ({placeholders})",
            tuple(food_ids),
        )
    }
    missing = [food_id for food_id in food_ids if food_id not in available]
    if missing:
        raise HTTPException(status_code=400, detail=f"食物不存在或已下架：{missing}")

    async with tangkang.connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO tk_diet_record
                    (user_id, meal_type, eat_at, photo_url, remark)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    item.meal_type,
                    item.eat_at or datetime.now(),
                    item.photo_url,
                    item.remark,
                ),
            )
            record_id = int(cursor.lastrowid)
    try:
        for entry in item.items:
            await tangkang.call_procedure(
                "sp_add_diet_item",
                (record_id, entry.food_id, entry.weight_g),
                ("@out_item_id",),
            )
    except Exception:
        # 存储过程已自行提交、无法回滚；失败时补偿删除本次饮食记录及其明细。
        await tangkang.execute(
            "DELETE FROM tk_diet_record WHERE id=%s AND user_id=%s",
            (record_id, user_id),
        )
        raise
    return record_id


async def _load_diet_payload(record_id: int, user_id: int) -> dict:
    """读取刚写入的饮食记录与全部明细，并组装为接口返回结构。"""
    record = await tangkang.fetch_one(
        "SELECT * FROM tk_diet_record WHERE id=%s AND user_id=%s",
        (record_id, user_id),
    )
    items = await tangkang.fetch_all(
        "SELECT * FROM tk_diet_record_item WHERE record_id=%s ORDER BY id",
        (record_id,),
    )
    return _diet_payload(record, items)


@router.post("/diet/add", status_code=201)
async def add_tangkang_diet(
    item: TkDietRecordCreate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """新增糖康饮食记录（POST /diet/add），成功后返回完整记录与明细。

    两条写入路径：
    - 旧版小程序（未传 ``items``）：按 ``food_content`` 自动匹配食物并写一条明细；
    - 新版点选食物：逐个调用 ``sp_add_diet_item`` 计算营养并写明细，失败时补偿删除。

    异常：
        HTTPException(400)：点选的食物不存在或已下架。
        HTTPException(401)：未登录、令牌无效/过期或账号失效。
    """
    if not item.items:
        record_id = await _create_legacy_diet_record(item, current_user.id)
    else:
        record_id = await _create_structured_diet_record(item, current_user.id)
    return await _load_diet_payload(record_id, current_user.id)


def _diet_payload(record: dict, items: list[dict]) -> dict:
    """饮食数据。

    参数：
        record (dict)：记录。
        items (list[dict])：数据对象列表。

    返回：
        dict：包含 id、meal_type、meal_type_name、eat_at、total_calorie、total_carb、total_protein、total_fat、photo_url、remark 等 字段的字典。
    """
    return {
        "id": int(record["id"]),
        "meal_type": int(record["meal_type"]),
        "meal_type_name": MEAL_NAME.get(int(record["meal_type"]), "未知"),
        "eat_at": record["eat_at"],
        "total_calorie": float(record["total_calorie"]),
        "total_carb": float(record["total_carb"]),
        "total_protein": float(record["total_protein"]),
        "total_fat": float(record["total_fat"]),
        "photo_url": record["photo_url"],
        "remark": record["remark"],
        # 旧小程序字段别名，避免列表页显示空白。
        "meal_time": record["eat_at"],
        "food_content": "、".join(str(row["food_name"]) for row in items)
        or record["remark"]
        or "饮食记录",
        "calories": float(record["total_calorie"]),
        "carbohydrate": float(record["total_carb"]),
        "protein": float(record["total_protein"]),
        "fat": float(record["total_fat"]),
        "items": [
            {
                "id": int(row["id"]),
                "food_id": row["food_id"],
                "food_name": row["food_name"],
                "weight_g": float(row["weight_g"]),
                "calorie": float(row["calorie"]),
                "carbohydrate": float(row["carbohydrate"]),
                "protein": float(row["protein"]),
                "fat": float(row["fat"]),
                "gi": row["gi"],
            }
            for row in items
        ],
    }


@router.get("/diet/list")
async def list_tangkang_diet(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出糖康饮食（GET /diet/list）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        结果：`_page` 的处理结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    total_row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS total FROM tk_diet_record WHERE user_id=%s",
        (current_user.id,),
    )
    records = await tangkang.fetch_all(
        """
        SELECT * FROM tk_diet_record WHERE user_id=%s
         ORDER BY eat_at DESC, id DESC LIMIT %s OFFSET %s
        """,
        (current_user.id, page_size, (page - 1) * page_size),
    )
    items_by_record: dict[int, list[dict]] = {int(row["id"]): [] for row in records}
    if items_by_record:
        placeholders = ", ".join(["%s"] * len(items_by_record))
        detail_rows = await tangkang.fetch_all(
            f"SELECT * FROM tk_diet_record_item WHERE record_id IN ({placeholders}) ORDER BY id",
            tuple(items_by_record),
        )
        for row in detail_rows:
            items_by_record[int(row["record_id"])].append(row)
    return _page(
        int(total_row["total"]) if total_row else 0,
        [_diet_payload(record, items_by_record[int(record["id"])]) for record in records],
        page,
        page_size,
    )


@router.delete("/diet/delete/{record_id}")
async def delete_tangkang_diet(
    record_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """删除糖康饮食（DELETE /diet/delete/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：饮食记录不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        "DELETE FROM tk_diet_record WHERE id=%s AND user_id=%s",
        (record_id, current_user.id),
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="饮食记录不存在或无权删除")
    return {"msg": "饮食记录已删除"}


@router.put("/diet/update/{record_id}")
async def update_tangkang_diet(
    record_id: int,
    item: TkDietRecordUpdate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康饮食（PUT /diet/update/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        item (TkDietRecordUpdate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_diet_payload` 的处理结果。

    异常：
        HTTPException(404)：饮食记录不存在或无权更新。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    record = await tangkang.fetch_one(
        "SELECT * FROM tk_diet_record WHERE id=%s AND user_id=%s",
        (record_id, current_user.id),
    )
    if record is None:
        raise HTTPException(status_code=404, detail="饮食记录不存在或无权更新")

    fields: list[str] = []
    params: list = []
    if item.meal_type is not None:
        fields.append("meal_type=%s")
        params.append(item.meal_type)
    if item.eat_at is not None:
        fields.append("eat_at=%s")
        params.append(item.eat_at)
    if item.remark is not None:
        fields.append("remark=%s")
        params.append(item.remark.strip() or None)
    if item.photo_url is not None:
        fields.append("photo_url=%s")
        params.append(item.photo_url)
    if fields:
        params.extend([record_id, current_user.id])
        await tangkang.execute(
            f"UPDATE tk_diet_record SET {', '.join(fields)} WHERE id=%s AND user_id=%s",
            tuple(params),
        )

    if item.items:
        await tangkang.execute("DELETE FROM tk_diet_record_item WHERE record_id=%s", (record_id,))
        for entry in item.items:
            await tangkang.call_procedure(
                "sp_add_diet_item",
                (record_id, entry.food_id, entry.weight_g),
                ("@out_item_id",),
            )
        await _refresh_diet_totals(record_id, current_user.id)
    elif item.food_content:
        built = await _build_legacy_item(
            {"food_content": item.food_content, "amount": item.amount},
            item.calories,
        )
        await tangkang.execute("DELETE FROM tk_diet_record_item WHERE record_id=%s", (record_id,))
        await _insert_diet_item(record_id, built)
        await _refresh_diet_totals(record_id, current_user.id)

    updated = await tangkang.fetch_one(
        "SELECT * FROM tk_diet_record WHERE id=%s AND user_id=%s",
        (record_id, current_user.id),
    )
    items = await tangkang.fetch_all(
        "SELECT * FROM tk_diet_record_item WHERE record_id=%s ORDER BY id",
        (record_id,),
    )
    return _diet_payload(updated, items)


@router.post("/diet/recognize")
async def recognize_tangkang_diet(
    file: UploadFile = File(...),
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """拍照识别食物（调用视觉模型估算，失败时前端会提示手动输入）。"""
    await enforce_limit(vision_rate_limiter, f"user:{current_user.id}")
    content = await file.read(settings.MAX_IMAGE_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="图片内容为空")
    if len(content) > settings.MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="图片大小不能超过5MB")
    if not _is_supported_image(content) or not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=415, detail="仅支持 JPEG、PNG、WebP 图片")
    if not settings.MIMO_API_KEY or not settings.MIMO_BASE_URL:
        raise HTTPException(status_code=503, detail="视觉识别服务未配置")

    try:
        info = await _request_vision_estimate(content, file.content_type or "image/jpeg")
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, json.JSONDecodeError):
        raise HTTPException(status_code=502, detail="视觉识别服务调用或结果解析失败")
    return {
        **_normalize_recognition(info),
        "is_estimate": True,
        "disclaimer": "营养值为图片模型估算，仅供参考，建议按实际份量核对。",
    }


@router.get("/diet/summary")
async def tangkang_diet_summary(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康饮食摘要（GET /diet/summary）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 source、items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    rows = await tangkang.fetch_all(
        """
        SELECT * FROM v_diet_daily_summary
         WHERE user_id=%s ORDER BY stat_date
        """,
        (current_user.id,),
    )
    return {"source": "v_diet_daily_summary", "items": rows}


@router.get("/sport/exercises")
async def list_tangkang_exercises(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    search: Optional[str] = Query(None, max_length=50),
):
    """列出糖康运动（GET /sport/exercises）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        search (Optional[str])：搜索。

    返回：
        dict：包含 items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    conditions = ["status=1"]
    params: list = []
    if search and search.strip():
        conditions.append("exercise_name LIKE %s")
        params.append(like_contains(search))
    where = " AND ".join(conditions)
    rows = await tangkang.fetch_all(
        f"""
        SELECT id, exercise_name, category, met, description
          FROM tk_exercise
         WHERE {where}
         ORDER BY category, exercise_name
         LIMIT 200
        """,
        tuple(params),
    )
    return {"items": rows}


@router.post("/sport/add", status_code=201)
async def add_tangkang_exercise(
    item: TkExerciseCreate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """新增糖康运动（POST /sport/add）。

    参数：
        item (TkExerciseCreate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_exercise_payload` 的处理结果。

    异常：
        HTTPException(400)：运动项目不存在或已下架。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    weight_kg = current_user.weight_kg or DEFAULT_WEIGHT_KG
    exercise_name = item.exercise_name
    met = item.met
    if item.exercise_id is not None:
        exercise = await tangkang.fetch_one(
            "SELECT exercise_name, met FROM tk_exercise WHERE id=%s AND status=1",
            (item.exercise_id,),
        )
        if exercise is None:
            raise HTTPException(status_code=400, detail="运动项目不存在或已下架")
        exercise_name = exercise["exercise_name"]
        met = float(exercise["met"])
    async with tangkang.connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO tk_exercise_record
                    (user_id, exercise_id, exercise_name, start_at, duration_min,
                     intensity, met, weight_kg, steps, distance_km, remark)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    current_user.id,
                    item.exercise_id,
                    exercise_name,
                    item.start_at or datetime.now(),
                    item.duration_min,
                    item.intensity,
                    met,
                    weight_kg,
                    item.steps,
                    item.distance_km,
                    item.remark,
                ),
            )
            record_id = int(cursor.lastrowid)
    row = await tangkang.fetch_one(
        "SELECT * FROM tk_exercise_record WHERE id=%s AND user_id=%s",
        (record_id, current_user.id),
    )
    return _exercise_payload(row)


def _exercise_payload(row: dict) -> dict:
    """运动数据。

    参数：
        row (dict)：行。

    返回：
        dict：包含 id、exercise_id、exercise_name、start_at、duration_min、intensity、intensity_name、met、weight_kg、calorie 等 字段的字典。
    """
    return {
        "id": int(row["id"]),
        "exercise_id": row["exercise_id"],
        "exercise_name": row["exercise_name"],
        "start_at": row["start_at"],
        "duration_min": int(row["duration_min"]),
        "intensity": int(row["intensity"]),
        "intensity_name": INTENSITY_NAME.get(int(row["intensity"]), "未知"),
        "met": float(row["met"]),
        "weight_kg": float(row["weight_kg"]),
        "calorie": float(row["calorie"]) if row["calorie"] is not None else None,
        "steps": row["steps"],
        "distance_km": float(row["distance_km"]) if row["distance_km"] is not None else None,
        "remark": row["remark"],
        # 旧小程序字段别名。
        "sport_time": row["start_at"],
        "sport_type": row["exercise_name"],
        "duration": int(row["duration_min"]),
        "intensity_label": INTENSITY_NAME.get(int(row["intensity"]), "未知"),
        "calories": float(row["calorie"]) if row["calorie"] is not None else None,
        "note": "calorie 为数据库生成列，后端不写入。",
    }


@router.get("/sport/list")
async def list_tangkang_exercise(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出糖康运动（GET /sport/list）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        结果：`_page` 的处理结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    total_row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS total FROM tk_exercise_record WHERE user_id=%s",
        (current_user.id,),
    )
    rows = await tangkang.fetch_all(
        """
        SELECT * FROM tk_exercise_record WHERE user_id=%s
         ORDER BY start_at DESC, id DESC LIMIT %s OFFSET %s
        """,
        (current_user.id, page_size, (page - 1) * page_size),
    )
    return _page(
        int(total_row["total"]) if total_row else 0,
        [_exercise_payload(row) for row in rows],
        page,
        page_size,
    )


@router.delete("/sport/delete/{record_id}")
async def delete_tangkang_exercise(
    record_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """删除糖康运动（DELETE /sport/delete/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：运动记录不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    affected = await tangkang.execute(
        "DELETE FROM tk_exercise_record WHERE id=%s AND user_id=%s",
        (record_id, current_user.id),
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="运动记录不存在或无权删除")
    return {"msg": "运动记录已删除"}


@router.put("/sport/update/{record_id}")
async def update_tangkang_exercise(
    record_id: int,
    item: TkExerciseUpdate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """更新糖康运动（PUT /sport/update/{record_id}）。

    参数：
        record_id (int)：记录 ID。
        item (TkExerciseUpdate)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        结果：`_exercise_payload` 的处理结果。

    异常：
        HTTPException(422)：没有需要更新的字段。
        HTTPException(404)：运动记录不存在或无权更新。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    values = item.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=422, detail="没有需要更新的字段")
    assignments = ", ".join(f"`{key}`=%s" for key in values)
    params = list(values.values()) + [record_id, current_user.id]
    affected = await tangkang.execute(
        f"UPDATE tk_exercise_record SET {assignments} WHERE id=%s AND user_id=%s",
        tuple(params),
    )
    if affected == 0:
        exists = await tangkang.fetch_one(
            "SELECT id FROM tk_exercise_record WHERE id=%s AND user_id=%s",
            (record_id, current_user.id),
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="运动记录不存在或无权更新")
    row = await tangkang.fetch_one(
        "SELECT * FROM tk_exercise_record WHERE id=%s AND user_id=%s",
        (record_id, current_user.id),
    )
    return _exercise_payload(row)


@router.post("/sport/werun")
async def sync_tangkang_werun(
    payload: dict = Body(default={}),
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """微信运动步数同步（旧版小程序调用）：汇总已记录的步数记录。

    开发者工具/未授权环境下拿不到真实步数时返回 0，前端会回退到本地缓存。
    """
    today = date.today()
    start = today - timedelta(days=6)
    rows = await tangkang.fetch_all(
        """
        SELECT DATE(start_at) AS stat_date, COALESCE(SUM(steps), 0) AS steps
          FROM tk_exercise_record
         WHERE user_id=%s AND start_at >= %s
         GROUP BY DATE(start_at)
        """,
        (current_user.id, datetime.combine(start, dt_time.min)),
    )
    by_date = {row["stat_date"]: int(row["steps"] or 0) for row in rows}
    week_steps = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        timestamp = int(datetime.combine(day, dt_time.min).timestamp())
        week_steps.append({"timestamp": timestamp, "steps": by_date.get(day, 0)})
    return {
        "today_steps": by_date.get(today, 0),
        "week_steps": week_steps,
        "synced": [],
        "source": "tk_exercise_record",
    }


@router.get("/sport/summary")
async def tangkang_exercise_summary(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康运动摘要（GET /sport/summary）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 source、items 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    rows = await tangkang.fetch_all(
        "SELECT * FROM v_exercise_daily_summary WHERE user_id=%s ORDER BY stat_date",
        (current_user.id,),
    )
    return {"source": "v_exercise_daily_summary", "items": rows}
