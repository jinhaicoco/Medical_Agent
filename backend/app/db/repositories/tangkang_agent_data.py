"""TangKang-backed summaries for the LangGraph health-record tools."""

from app.db import tangkang


async def glucose_summary(user_id: int, limit: int = 20) -> str:
    """血糖摘要。

    参数：
        user_id (int)：用户 ID。
        limit (int)：数量上限。

    返回：
        str：`join` 的返回结果。
    """
    rows = await tangkang.fetch_all(
        """
        SELECT measure_value, measure_type, measure_at, status, remark
          FROM tk_glucose_record
         WHERE user_id=%s AND is_deleted=0
         ORDER BY measure_at DESC, id DESC LIMIT %s
        """,
        (user_id, limit),
    )
    if not rows:
        return "暂无血糖记录"
    type_name = {1: "空腹", 2: "餐前", 3: "餐后2h", 4: "睡前", 5: "凌晨", 6: "随机"}
    status_name = {0: "未判定", 1: "偏低", 2: "正常", 3: "偏高", 4: "严重偏高"}
    return "".join(
        f"记录时间:{row['measure_at']}, 血糖值:{row['measure_value']} mmol/L, "
        f"测量时段:{type_name.get(int(row['measure_type']), '未知')}, "
        f"结果:{status_name.get(int(row['status']), '未知')}, 备注:{row['remark'] or ''}\n"
        for row in rows
    )


async def medicine_summary(user_id: int, limit: int = 20) -> str:
    """药品摘要。

    参数：
        user_id (int)：用户 ID。
        limit (int)：数量上限。

    返回：
        str：`join` 的返回结果。
    """
    rows = await tangkang.fetch_all(
        """
        SELECT drug_name, dosage, dosage_unit, before_meal, start_date, end_date,
               stock_qty, status, remark
          FROM tk_medication
         WHERE user_id=%s
         ORDER BY status ASC, id DESC LIMIT %s
        """,
        (user_id, limit),
    )
    if not rows:
        return "暂无用药记录"
    meal_relation = {0: "不限", 1: "餐前", 2: "餐后", 3: "随餐"}
    return "".join(
        f"药品:{row['drug_name']}, 单次剂量:{row['dosage']}{row['dosage_unit']}, "
        f"与进餐:{meal_relation.get(int(row['before_meal']), '未知')}, "
        f"开始:{row['start_date']}, 结束:{row['end_date'] or '长期'}, "
        f"剩余库存:{row['stock_qty'] if row['stock_qty'] is not None else '未记录'}, "
        f"状态:{'进行中' if int(row['status']) == 1 else '已停药'}, "
        f"备注:{row['remark'] or ''}\n"
        for row in rows
    )


async def diet_summary(user_id: int, limit: int = 20) -> str:
    """饮食摘要。

    参数：
        user_id (int)：用户 ID。
        limit (int)：数量上限。

    返回：
        str：`join` 的返回结果。
    """
    rows = await tangkang.fetch_all(
        """
        SELECT meal_type, eat_at, total_calorie, total_carb, total_protein,
               total_fat, remark
          FROM tk_diet_record
         WHERE user_id=%s
         ORDER BY eat_at DESC, id DESC LIMIT %s
        """,
        (user_id, limit),
    )
    if not rows:
        return "暂无饮食记录"
    meal_name = {1: "早餐", 2: "午餐", 3: "晚餐", 4: "加餐"}
    return "".join(
        f"记录时间:{row['eat_at']}, 餐次:{meal_name.get(int(row['meal_type']), '未知')}, "
        f"热量:{row['total_calorie']} kcal, 碳水:{row['total_carb']}g, "
        f"蛋白质:{row['total_protein']}g, 脂肪:{row['total_fat']}g, "
        f"备注:{row['remark'] or ''}\n"
        for row in rows
    )


async def sport_summary(user_id: int, limit: int = 20) -> str:
    """运动摘要。

    参数：
        user_id (int)：用户 ID。
        limit (int)：数量上限。

    返回：
        str：`join` 的返回结果。
    """
    rows = await tangkang.fetch_all(
        """
        SELECT exercise_name, start_at, duration_min, intensity, calorie,
               steps, distance_km, remark
          FROM tk_exercise_record
         WHERE user_id=%s
         ORDER BY start_at DESC, id DESC LIMIT %s
        """,
        (user_id, limit),
    )
    if not rows:
        return "暂无运动记录"
    intensity_name = {1: "低", 2: "中", 3: "高"}
    return "".join(
        f"记录时间:{row['start_at']}, 运动项目:{row['exercise_name']}, "
        f"运动时长:{row['duration_min']}分钟, "
        f"强度:{intensity_name.get(int(row['intensity']), '未知')}, "
        f"消耗:{row['calorie']} kcal, 步数:{row['steps'] if row['steps'] is not None else '未记录'}, "
        f"距离:{row['distance_km'] if row['distance_km'] is not None else '未记录'}km, "
        f"备注:{row['remark'] or ''}\n"
        for row in rows
    )
