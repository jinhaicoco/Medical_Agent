-- ============================================================================
-- 糖康智护（tangkang）· 00 一键执行脚本（核心版 / 与前端页面一一对应）
-- ----------------------------------------------------------------------------
-- 用法（在 sql 目录下执行）：
--   mysql -u root -p --default-character-set=utf8mb4
--   SOURCE 00_run_all.sql;
--
-- 核心版包含 27 张表：
--   用户 5 + 血糖/用药 6 + 饮食/运动/报告 6 + 社交/内容/AI 10
-- 不包含（已移至完整版 tangkang-db）：
--   积分/钱包/优惠券/订单（7 张）、签到/操作日志/意见反馈（3 张）
-- ============================================================================

SOURCE 01_schema_user.sql;
SOURCE 02_schema_glucose_med.sql;
SOURCE 03_schema_diet_exercise_report.sql;
SOURCE 05_schema_content_social.sql;
SOURCE 06_functions.sql;
SOURCE 07_procedures_health.sql;
SOURCE 08_procedures_family.sql;
SOURCE 09_triggers.sql;
SOURCE 10_views.sql;
SOURCE 11_seed_base.sql;
SOURCE 12_seed_food_exercise.sql;
SOURCE 13_seed_health_records.sql;
SOURCE 14_seed_social_ai.sql;
SOURCE 15_demo_queries.sql;

-- 可选增强：
-- SOURCE 90_optional_fulltext.sql;          -- 中文全文检索（只需执行一次）
-- SET GLOBAL event_scheduler = ON;          -- 开启事件调度器后再执行 91
-- SOURCE 91_optional_events.sql;            -- 服药任务、漏服、周报/月报
-- SOURCE 92_optional_account.sql;           -- 应用账号 / 只读账号
