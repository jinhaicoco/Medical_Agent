# 糖康智护（tangkang）· 后端对接说明（核心版）

> 给后端同学：数据库已按前端页面裁剪为**核心版 27 张表**，并在 MySQL 8.0.46 上从零执行验证通过。
> 按本文配置连接、按约定调用即可，**不需要再改表结构**。
>
> 一句话原则：**查用视图、写用表、关键动作调存储过程。**

---

## 0. 先看这 5 条

1. **查询优先查视图**（11 个），多表 JOIN 和状态文案已在视图里算好。
2. **普通写入直接写表**；血糖记录、饮食明细、健康报告、亲友绑定等调存储过程。
3. **不要手写 `status` 字段、不要手写日统计表**：血糖状态、`tk_glucose_daily_stat` 由触发器自动维护。
4. 字符集统一 `utf8mb4`，时间统一本地时间 `+08:00`。
5. 业务报错统一是 `SQLSTATE '45000'` + 中文提示，后端捕获后把 message 返回前端即可（HTTP 400）。

---

## 1. 连接信息

| 项 | 值 |
|---|---|
| 主机 | `127.0.0.1`（本机）/ 部署时改成服务器 IP |
| 端口 | `3306` |
| 数据库名 | `tangkang` |
| 字符集 | `utf8mb4`（`utf8mb4_0900_ai_ci`） |
| 时区 | `Asia/Shanghai` / `+08:00` |
| 开发账号 | `root` / 本机密码 |
| **应用账号（推荐）** | `tk_app` / `ChangeMe_App_2026!` |
| 只读报表账号 | `tk_readonly` / `ChangeMe_Read_2026!` |

```text
# JDBC
jdbc:mysql://127.0.0.1:3306/tangkang?useUnicode=true&characterEncoding=utf8&serverTimezone=Asia/Shanghai&useSSL=false&allowPublicKeyRetrieval=true

# Python
mysql+pymysql://tk_app:ChangeMe_App_2026!@127.0.0.1:3306/tangkang?charset=utf8mb4

# Node.js（mysql2）
{ host: '127.0.0.1', port: 3306, user: 'tk_app',
  password: 'ChangeMe_App_2026!', database: 'tangkang', charset: 'utf8mb4' }
```

---

## 2. 初始化数据库

```bash
mysql -u root -p --default-character-set=utf8mb4 < tangkang_core_full.sql
```

> `01` 会 `DROP` 相关表后重建，仅用于开发/演示环境。
> 若创建函数报 `ERROR 1418`，先执行 `SET GLOBAL log_bin_trust_function_creators = 1;`。

导入后自检（应分别为 27 / 11 / 5 / 6 / 7）：

```sql
SELECT
  (SELECT COUNT(*) FROM information_schema.TABLES    WHERE TABLE_SCHEMA='tangkang' AND TABLE_TYPE='BASE TABLE') AS tables,
  (SELECT COUNT(*) FROM information_schema.VIEWS     WHERE TABLE_SCHEMA='tangkang') AS views,
  (SELECT COUNT(*) FROM information_schema.ROUTINES  WHERE ROUTINE_SCHEMA='tangkang' AND ROUTINE_TYPE='FUNCTION') AS funcs,
  (SELECT COUNT(*) FROM information_schema.ROUTINES  WHERE ROUTINE_SCHEMA='tangkang' AND ROUTINE_TYPE='PROCEDURE') AS procs,
  (SELECT COUNT(*) FROM information_schema.TRIGGERS  WHERE TRIGGER_SCHEMA='tangkang') AS trigs;
```

---

## 3. 页面 → 数据对象映射

| 页面/功能 | 读（视图或表） | 写（表或存储过程） |
|---|---|---|
| 首页问候卡 | `v_user_overview` | — |
| 血糖曲线/列表 | `v_glucose_trend_7d`、`tk_glucose_record` | `sp_record_glucose` |
| 血糖日汇总/日历 | `tk_glucose_daily_stat`、`v_glucose_week_summary` | 触发器自动维护，**不要写** |
| 今日用药提醒 | `v_today_medication` | `UPDATE tk_medication_log`；`sp_generate_medication_logs` |
| 用药依从率(30天) | `v_medication_adherence_30d` | — |
| 用药方案/提醒计划 | `tk_medication`、`tk_medication_plan` | 直接 INSERT/UPDATE |
| 饮食分析 | `v_diet_daily_summary`、`tk_diet_record` | 先 INSERT `tk_diet_record`，再 `sp_add_diet_item` |
| 运动记录 | `v_exercise_daily_summary`、`tk_exercise_record` | 直接 INSERT（`calorie` 是生成列） |
| 健康报告 | `v_latest_health_report`、`tk_health_report` | `sp_generate_health_report` |
| 老年关怀/亲友看板 | `v_family_glucose_latest` | `sp_bind_family`、`UPDATE tk_family_relation` |
| 知识中心 | `v_article_published`、`tk_article` | 管理端 INSERT/UPDATE |
| 每日健康贴士 | `v_today_tip` | 管理端 INSERT/UPDATE |
| 消息中心 | `tk_notification` | `UPDATE ... SET is_read=1` |
| AI 糖宝 | `tk_ai_faq`、`tk_ai_session`、`tk_ai_message` | 直接 INSERT/UPDATE |
| 我的设备 | `tk_user_device` | 直接 INSERT/UPDATE |
| 我的收藏 | `tk_article_favorite` | 直接 INSERT/DELETE |
| 广告位 | `tk_banner` | 管理端维护 |

---

## 4. 存储过程 API（核心版 6 个）

> `OUT` 参数用会话变量接收：`CALL xxx(..., @o1); SELECT @o1;`
> 失败会 `SIGNAL SQLSTATE '45000'`，把 message 原样返回前端。

### 4.1 记录血糖 `sp_record_glucose`

```sql
CALL sp_record_glucose(
  p_user_id, p_value, p_measure_type, p_meal_type, p_measure_at,
  p_source, p_remark, @record_id, @status
);
SELECT @record_id, @status;
```

| 参数 | 说明 |
|---|---|
| p_value | 0.5~40.0 mmol/L |
| p_measure_type | 1空腹 2餐前 3餐后2h 4睡前 5凌晨 6随机 |
| p_meal_type | 0无 1早餐 2午餐 3晚餐 4加餐 |
| p_measure_at | 传 `NULL` 用 `NOW()` |
| p_source | 1手动 2设备 3医院导入 |
| OUT p_status | 0未判定 1偏低 2正常 3偏高 4严重偏高 |

> 写入后触发器自动判定状态、刷新日统计；异常值自动发消息。

### 4.2 刷新血糖日统计 `sp_refresh_glucose_daily`

```sql
CALL sp_refresh_glucose_daily(p_user_id, p_date);
```

一般由触发器调用，后端通常不用管；数据修复时可用。

### 4.3 生成当天服药任务 `sp_generate_medication_logs`

```sql
CALL sp_generate_medication_logs(p_user_id, CURDATE());
```

幂等，可每天定时或登录时调用。

### 4.4 新增饮食明细 `sp_add_diet_item`

```sql
INSERT INTO tk_diet_record (user_id, meal_type, eat_at, remark)
VALUES (?, ?, NOW(), ?);
SET @record_id = LAST_INSERT_ID();

CALL sp_add_diet_item(@record_id, p_food_id, p_weight_g, @item_id);
SELECT @item_id;
```

`p_weight_g` 1~5000；过程会换算营养并回写主表合计。

### 4.5 生成健康报告 `sp_generate_health_report`

```sql
CALL sp_generate_health_report(p_user_id, p_report_type, p_start, p_end, @report_id);
SELECT @report_id;
```

`p_report_type`：1周报 2月报；同一周期重复调用会覆盖更新。

### 4.6 绑定亲友 `sp_bind_family`

```sql
CALL sp_bind_family(p_user_id, p_relative_phone, p_relation, @relation_id);
SELECT @relation_id;
```

对方未注册、绑自己、称谓为空都会报错；重复发起会重置为“待确认”。

---

## 5. 自定义函数

| 函数 | 作用 | 返回 |
|---|---|---|
| `fn_glucose_status(value, measure_type, fasting_max, post_max)` | 血糖判定 | 0~4 |
| `fn_bmi_level(bmi)` | BMI 分级 | 偏瘦/正常/超重/肥胖 |
| `fn_age(birthday)` | 周岁 | TINYINT |
| `fn_health_score(normal_rate, adherence, exercise_min)` | 健康评分 | 0~100 |
| `fn_calorie_burn(met, weight_kg, minutes)` | 运动热量 | kcal |

---

## 6. 枚举字典

### 血糖 `tk_glucose_record`
- `measure_type`：1 空腹 / 2 餐前 / 3 餐后2h / 4 睡前 / 5 凌晨 / 6 随机
- `meal_type`：0 无 / 1 早餐 / 2 午餐 / 3 晚餐 / 4 加餐
- `status`：0 未判定 / 1 偏低 / 2 正常 / 3 偏高 / 4 严重偏高
- `source`：1 手动 / 2 设备 / 3 医院导入

### 服药 `tk_medication_log`
- `status`：0 待服 / 1 已服 / 2 漏服 / 3 跳过
- `delay_minutes`：触发器自动计算，负数表示提前

### 用户 `tk_user`
- `status`：0 禁用 / 1 正常 / 2 注销
- `gender`：0 未知 / 1 男 / 2 女
- `register_source`：1 手机号 / 2 微信 / 3 Apple

### 亲友 `tk_family_relation`
- `status`：0 待确认 / 1 已绑定 / 2 已解除
- `permission`：位掩码 1 血糖 / 2 用药 / 4 报告（可组合，7=全部）

### 消息/报告/饮食
- `tk_notification.notify_type`：1 血糖预警 / 2 用药提醒 / 3 报告 / 4 系统 / 5 亲友 / 6 订单 / 7 积分
- `tk_notification.level`：1 普通 / 2 重要 / 3 紧急；`is_read`：0 否 / 1 是
- `tk_health_report.report_type`：1 周报 / 2 月报
- `tk_diet_record.meal_type`：1 早餐 / 2 午餐 / 3 晚餐 / 4 加餐

---

## 7. 后端常用 SQL

```sql
-- 7.1 血糖分页（走索引 idx_glucose_user_time）
SELECT id, measure_value, measure_type, meal_type, measure_at, status, remark
FROM tk_glucose_record
WHERE user_id = ? AND is_deleted = 0
ORDER BY measure_at DESC
LIMIT ? OFFSET ?;

-- 7.2 修改血糖（状态会被触发器重算，日统计自动刷新）
UPDATE tk_glucose_record
SET measure_value = ?, measure_type = ?, meal_type = ?, measure_at = ?, remark = ?
WHERE id = ? AND user_id = ? AND is_deleted = 0;

-- 7.3 软删除血糖（触发器会刷新日统计）
UPDATE tk_glucose_record SET is_deleted = 1
WHERE id = ? AND user_id = ?;

-- 7.4 服药打卡（delay_minutes 由触发器算）
UPDATE tk_medication_log
SET status = 1, taken_at = NOW()
WHERE id = ? AND user_id = ? AND status = 0;

-- 7.5 标记漏服（也可由 91 号事件每天自动做）
UPDATE tk_medication_log
SET status = 2
WHERE user_id = ? AND plan_date < CURDATE() AND status = 0;

-- 7.6 消息已读
UPDATE tk_notification
SET is_read = 1, read_at = NOW()
WHERE id = ? AND user_id = ?;

-- 7.7 新增运动（calorie 是 STORED 生成列，禁止写入）
INSERT INTO tk_exercise_record
  (user_id, exercise_id, exercise_name, start_at, duration_min, intensity, met, weight_kg, steps, distance_km, remark)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);

-- 7.8 新增用药方案 + 提醒计划
INSERT INTO tk_medication
  (user_id, drug_name, dosage, dosage_unit, frequency, before_meal, start_date, status)
VALUES (?, ?, ?, ?, ?, ?, ?, 1);
SET @med_id = LAST_INSERT_ID();

INSERT INTO tk_medication_plan
  (medication_id, user_id, remind_time, repeat_days, status)
VALUES (@med_id, ?, '08:00:00', '1,2,3,4,5,6,7', 1);

-- 7.9 收藏/取消收藏（target_type：1文章 2视频 3食谱）
INSERT IGNORE INTO tk_article_favorite (user_id, target_type, target_id) VALUES (?, 1, ?);
DELETE FROM tk_article_favorite WHERE user_id = ? AND target_type = 1 AND target_id = ?;

-- 7.10 亲友确认绑定 / 解除
UPDATE tk_family_relation SET status = 1 WHERE id = ? AND relative_user_id = ?;
UPDATE tk_family_relation SET status = 2 WHERE id = ? AND user_id = ?;
```

---

## 8. 注意事项

1. **不要写 `tk_glucose_record.status` 和 `tk_glucose_daily_stat`**：触发器负责；手写会被覆盖或造成不一致。
2. **`measure_value` 是 `DECIMAL(4,1)`**，只保留 1 位小数。
3. **查询血糖一定带 `is_deleted = 0`**。
4. **时间传本地时间**，驱动时区设 `Asia/Shanghai`，否则出现 8 小时偏移。
5. **字符集必须 `utf8mb4`**，否则 emoji/生僻字报错。
6. **唯一约束要捕获并转成友好提示**：`uk_user_phone`、`uk_user_username`、`uk_log_plan_date`、`uk_report_period`。
7. **金额用 `BigDecimal`**（Java）/ `Decimal`（Python）。
8. **应用账号用 `tk_app`**，别用 root 连生产；报表走 `tk_readonly`。
9. **SQL 全部参数化**。
10. 演示账号密码是 BCrypt 示例值，正式登录前请后端重新生成或替换。

### ORM 只读列（MyBatis-Plus/JPA 必看）

| 表 | 列 | 原因 |
|---|---|---|
| `tk_glucose_record` | `status` | 触发器自动判定 |
| `tk_medication_log` | `delay_minutes` | 触发器自动计算 |
| `tk_exercise_record` | `calorie` | STORED 生成列，禁止写入 |
| 各表 | `created_at` / `updated_at` | 数据库默认值/自动更新 |
| `tk_glucose_daily_stat` | 全部 | 不建实体，只读 |

---

## 9. 联调自检清单

- [ ] 能连上 `tangkang`，`SELECT 1` 正常
- [ ] 对象数量 27/11/5/6/7
- [ ] `SELECT * FROM v_user_overview WHERE user_id = 1;` 有数据
- [ ] 调 `sp_record_glucose` 后，当天 `record_count` +1
- [ ] 传非法血糖值（如 50）返回中文参数错误
- [ ] `sp_generate_health_report` 同周期重复调用仍只有 1 条
- [ ] 中文、emoji 写入读出正常
