# 糖康智护（tangkang）数据库 · 核心版 v2

> 按组长反馈调整：**积分/钱包/优惠券/订单/商城** 前端暂未使用，**签到/操作日志/意见反馈** 等部分内容当前用不上。
> 本版只保留与**已实现前端页面一一对应**的数据库对象，避免“表比页面多、答辩讲不清”。

---

## 一、核心版 vs 完整版

| 版本 | 目录 | 表数 | 说明 |
|---|---|---|---|
| **核心版 v2（推荐）** | `backend/database/tangkang_db_v2/` | **27** | 与首页、血糖、用药、饮食、运动、报告、老年关怀、知识中心、AI 糖宝、亲友、收藏、广告位、每日贴士一一对应 |
| 完整版（备用） | `tangkang-db/` | 37 | 额外包含积分/钱包/优惠券/订单（7 张）与签到/审计/反馈（3 张） |

> 如果雨琦确认“商城/积分”要保留，直接用完整版 `tangkang-db` 即可（已实测通过）；核心版不强行塞入未使用模块。

---

## 二、目录结构

```text
backend/database/tangkang_db_v2/
├─ tangkang_core_full.sql          # 核心版全量单文件（推荐直接导入）
├─ README.md                       # 本文件
├─ docs/
│  ├─ frontend-alignment.md        # 页面 ↔ 表/视图/过程 对照表（答辩用）
│  ├─ backend-handoff.md           # 给后端同学的对接说明
│  └─ design.md                    # 设计说明（索引/事务/一致性/答辩 Q&A）
├─ optional/
│  └─ 04_schema_mall.sql           # 原商城表结构（仅存档，不参与核心版）
└─ sql/
   ├─ 00_run_all.sql               # 分模块一键执行（核心版）
   ├─ 01_schema_user.sql           # 用户、会员、档案、设置、设备
   ├─ 02_schema_glucose_med.sql    # 血糖、日统计、健康目标、用药方案/计划/打卡
   ├─ 03_schema_diet_exercise_report.sql  # 食物库、饮食、运动、健康报告
   ├─ 05_schema_content_social.sql # 亲友、消息、文章、收藏、贴士、AI、广告、字典
   ├─ 06_functions.sql             # 5 个自定义函数
   ├─ 07_procedures_health.sql     # 血糖/用药/饮食/报告等 5 个过程
   ├─ 08_procedures_family.sql     # 亲友绑定过程
   ├─ 09_triggers.sql              # 7 个触发器
   ├─ 10_views.sql                 # 11 个页面直出视图
   ├─ 11_seed_base.sql             # 会员/用户/设备/字典
   ├─ 12_seed_food_exercise.sql    # 食物库/运动库
   ├─ 13_seed_health_records.sql   # 近 7 天血糖/用药/饮食/运动/报告
   ├─ 14_seed_social_ai.sql        # 亲友/消息/AI/收藏
   ├─ 15_demo_queries.sql          # 15 组演示与校验 SQL
   ├─ 90_optional_fulltext.sql     # 可选：ngram 中文全文检索
   ├─ 91_optional_events.sql       # 可选：服药任务、漏服、周报/月报事件
   └─ 92_optional_account.sql      # 可选：应用账号/只读账号
```

---

## 三、快速开始

```bash
# 方式一：导入核心版全量单文件（推荐）
mysql -u root -p --default-character-set=utf8mb4 < tangkang_core_full.sql

# 方式二：在 sql 目录下分模块执行
cd sql
mysql -u root -p --default-character-set=utf8mb4
SOURCE 00_run_all.sql;
```

> `01` 会 `DROP` 相关表后重建，仅用于开发/演示/比赛环境。
> 若创建函数报 `ERROR 1418`，先执行 `SET GLOBAL log_bin_trust_function_creators = 1;`。

---

## 四、核心版 27 张表（按页面分组）

### 1. 用户与设备（5 张）
| 表 | 对应页面/功能 |
|---|---|
| `tk_user` | 登录、个人资料、会员等级 |
| `tk_user_profile` | 健康档案（身高体重、糖尿病类型、目标血糖） |
| `tk_user_setting` | 偏好设置（大字模式、语音播报、预警开关） |
| `tk_member_level` | 会员等级（普通/银卡/金卡/钻石） |
| `tk_user_device` | 我的设备（血糖仪绑定、电量、同步） |

### 2. 血糖与用药（6 张）
| 表 | 对应页面/功能 |
|---|---|
| `tk_glucose_record` | 记录血糖、血糖列表 |
| `tk_glucose_daily_stat` | 血糖日汇总/日历/本周统计（触发器维护） |
| `tk_health_goal` | 健康目标（空腹/餐后/运动/体重） |
| `tk_medication` | 用药方案（药名、剂量、频次） |
| `tk_medication_plan` | 用药提醒计划（每天几点、重复星期） |
| `tk_medication_log` | 服药打卡（待服/已服/漏服/跳过） |

### 3. 饮食、运动与报告（6 张）
| 表 | 对应页面/功能 |
|---|---|
| `tk_food` | 食物库（热量/碳水/升糖指数） |
| `tk_diet_record` | 饮食记录（早/午/晚/加餐） |
| `tk_diet_record_item` | 饮食明细（食物快照，历史不失真） |
| `tk_exercise` | 运动库（MET、分类） |
| `tk_exercise_record` | 运动记录（时长、步数、热量生成列） |
| `tk_health_report` | 健康周报/月报（存储过程生成） |

### 4. 社交、内容与 AI（10 张）
| 表 | 对应页面/功能 |
|---|---|
| `tk_family_relation` | 连接亲友、老年关怀、亲友看板 |
| `tk_notification` | 消息中心（血糖预警、报告、系统） |
| `tk_article` | 知识中心科普文章 |
| `tk_article_favorite` | 我的收藏 |
| `tk_health_tip` | 每日健康贴士 |
| `tk_ai_faq` | 糖宝推荐问法 |
| `tk_ai_session` | 糖宝会话 |
| `tk_ai_message` | 糖宝消息 |
| `tk_banner` | 广告位 / 首页 Banner |
| `tk_sys_dict` | 前端下拉框/状态文案字典 |

> 已移除（移至完整版）：`tk_points_log`、`tk_wallet`、`tk_wallet_transaction`、`tk_coupon_template`、`tk_user_coupon`、`tk_order`、`tk_order_item`、`tk_checkin_log`、`tk_operation_log`、`tk_feedback`。

---

## 五、对象统计（已实测）

| 对象 | 数量 |
|---|---|
| 表 | 27 |
| 视图 | 11 |
| 自定义函数 | 5 |
| 存储过程 | 6 |
| 触发器 | 7 |
| 可选事件 | 4 |
| 可选全文索引 | 1 |

在 **MySQL 8.0.46** 上从零执行 `tangkang_core_full.sql`，结果 `EXIT=0`、无错误；种子数据：血糖 27、用药任务 35、饮食 25、报告 2、消息 4、AI 消息 4、亲友 1。

---

## 六、常用演示查询

```sql
-- 首页卡片
SELECT * FROM v_user_overview WHERE user_id = 1;

-- 今日用药
SELECT * FROM v_today_medication WHERE user_id = 1 ORDER BY remind_time;

-- 近 7 天血糖曲线
SELECT * FROM v_glucose_trend_7d WHERE user_id = 1 ORDER BY stat_date, measure_time_label;

-- 近 30 天用药依从率
SELECT * FROM v_medication_adherence_30d WHERE user_id = 1;

-- 亲友看板
SELECT * FROM v_family_glucose_latest WHERE relative_user_id = 2;
```

完整 15 组演示见 `sql/15_demo_queries.sql`。

---

## 七、部署注意

1. **版本**：MySQL 8.0.16+（本项目在 8.0.46 实测）。
2. **字符集**：导入时加 `--default-character-set=utf8mb4`。
3. **时区**：业务用 `DATETIME` 存本地时间，建议数据库与服务器统一 `+08:00`。
4. **binlog**：报 `1418` 时执行 `SET GLOBAL log_bin_trust_function_creators = 1;`。
5. **事件**：用 `91` 前先 `SET GLOBAL event_scheduler = ON;`。
6. **账号**：应用账号 `tk_app`、只读账号 `tk_readonly` 见 `92_optional_account.sql`。
7. **密码**：种子账号 `password_hash` 为示例 BCrypt 值，正式环境请后端重新生成。

---

## 八、如果后续要恢复商城/积分

两种做法：

1. **直接使用完整版** `../tangkang-db`（37 张表，已实测通过），适合确定要做商城时；
2. 以核心版为基础，参考 `optional/04_schema_mall.sql` 与完整版的 `07`/`08`/`10`/`14` 增量补回积分、钱包、优惠券、订单相关对象。

> 建议先和雨琦确认“商城/积分”是否进入本期范围，再决定是否需要第 2 步。
