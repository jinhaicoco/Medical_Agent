-- ============================================================================
-- 糖康智护（tangkang）· 15 演示查询（核心版，答辩/联调直接可用）
-- ----------------------------------------------------------------------------
-- 覆盖：首页卡片、血糖曲线、周报、用药依从、饮食热量、亲友看板、
--       异常预警、索引、自定义函数、数据一致性校验。
-- 说明：积分排行、优惠券、订单等查询属于可选业务模块，不在核心版演示。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ----------------------------------------------------------------------------
-- 1. 首页问候卡
-- ----------------------------------------------------------------------------
SELECT `user_id`, `nickname`, `age`, `level_name`, `bmi`, `bmi_level`,
       `diabetes_type_name`, `today_record_count`, `latest_glucose`,
       `latest_glucose_at`, `today_pending_medication`
FROM `v_user_overview`
WHERE `user_id` = 1;

-- ----------------------------------------------------------------------------
-- 2. 今日用药任务（待服 / 已服）
-- ----------------------------------------------------------------------------
SELECT `log_id`, `drug_name`, `dosage`, `dosage_unit`, `remind_time`,
       `status`, `status_name`, `taken_at`
FROM `v_today_medication`
WHERE `user_id` = 1
ORDER BY `remind_time`;

-- ----------------------------------------------------------------------------
-- 3. 近 7 天血糖曲线点位
-- ----------------------------------------------------------------------------
SELECT `stat_date`, `measure_time_label`, `measure_value`,
       `measure_type_name`, `status`, `status_name`
FROM `v_glucose_trend_7d`
WHERE `user_id` = 1
ORDER BY `stat_date`, `measure_time_label`;

-- ----------------------------------------------------------------------------
-- 4. 近 7 天每天的平均/最高/最低/达标率（血糖曲线下方统计卡）
-- ----------------------------------------------------------------------------
SELECT `stat_date`, `record_count`, `avg_value`, `max_value`, `min_value`,
       `fasting_avg`, `postprandial_avg`, `normal_rate`
FROM `v_glucose_week_summary`
WHERE `user_id` = 1
ORDER BY `stat_date`;

-- ----------------------------------------------------------------------------
-- 5. 递归 CTE：补齐没有记录的日期（前端图表 X 轴不断档）
-- ----------------------------------------------------------------------------
WITH RECURSIVE `date_series` AS (
    SELECT DATE_SUB(CURDATE(), INTERVAL 6 DAY) AS `stat_date`
    UNION ALL
    SELECT DATE_ADD(`stat_date`, INTERVAL 1 DAY)
      FROM `date_series`
     WHERE `stat_date` < CURDATE()
)
SELECT
    ds.`stat_date`,
    COALESCE(s.`record_count`, 0) AS `record_count`,
    s.`avg_value`,
    s.`max_value`,
    s.`min_value`,
    s.`normal_rate`
FROM `date_series` ds
LEFT JOIN `tk_glucose_daily_stat` s
       ON s.`user_id` = 1 AND s.`stat_date` = ds.`stat_date`
ORDER BY ds.`stat_date`;

-- ----------------------------------------------------------------------------
-- 6. 窗口函数：每天血糖排名与当日均值（识别当日峰值）
-- ----------------------------------------------------------------------------
SELECT
    `stat_date`,
    `measure_time_label`,
    `measure_value`,
    RANK() OVER (PARTITION BY `stat_date` ORDER BY `measure_value` DESC) AS `rank_in_day`,
    ROUND(AVG(`measure_value`) OVER (PARTITION BY `stat_date`), 1)      AS `day_avg`
FROM `v_glucose_trend_7d`
WHERE `user_id` = 1
ORDER BY `stat_date`, `measure_value` DESC;

-- ----------------------------------------------------------------------------
-- 7. 近 30 天用药依从性
-- ----------------------------------------------------------------------------
SELECT `user_id`, `total_count`, `taken_count`, `missed_count`,
       `skipped_count`, `adherence_rate`
FROM `v_medication_adherence_30d`
WHERE `user_id` = 1;

-- ----------------------------------------------------------------------------
-- 8. 今日饮食明细与营养合计
-- ----------------------------------------------------------------------------
SELECT
    r.`id` AS `record_id`,
    r.`meal_type`,
    r.`eat_at`,
    r.`total_calorie`,
    r.`total_carb`,
    r.`total_protein`,
    r.`total_fat`,
    i.`food_name`,
    i.`weight_g`,
    i.`calorie`
FROM `tk_diet_record` r
LEFT JOIN `tk_diet_record_item` i ON i.`record_id` = r.`id`
WHERE r.`user_id` = 1
  AND r.`eat_at` >= CURDATE()
  AND r.`eat_at` < DATE_ADD(CURDATE(), INTERVAL 1 DAY)
ORDER BY r.`id`, i.`id`;

-- ----------------------------------------------------------------------------
-- 9. 最新周报
-- ----------------------------------------------------------------------------
SELECT `id`, `report_type`, `period_start`, `period_end`, `glucose_avg`,
       `normal_rate`, `medication_adherence`, `exercise_total_min`,
       `health_score`, `suggestion`, `detail`
FROM `v_latest_health_report`
WHERE `user_id` = 1 AND `report_type` = 1;

-- ----------------------------------------------------------------------------
-- 10. 亲友看板：女儿查看母亲最新血糖
-- ----------------------------------------------------------------------------
SELECT `elder_name`, `relation`, `measure_value`, `measure_at`,
       `status`, `status_name`
FROM `v_family_glucose_latest`
WHERE `relative_user_id` = 2;

-- ----------------------------------------------------------------------------
-- 11. 血糖异常预警（低血糖 / 严重高血糖）
-- ----------------------------------------------------------------------------
SELECT `id`, `measure_value`, `measure_type`, `measure_at`,
       CASE `status` WHEN 1 THEN '低血糖' WHEN 4 THEN '严重偏高' END AS `alert_type`,
       `remark`
FROM `tk_glucose_record`
WHERE `user_id` = 1
  AND `is_deleted` = 0
  AND `status` IN (1, 4)
ORDER BY `measure_at` DESC;

-- ----------------------------------------------------------------------------
-- 12. 数据一致性校验：日统计表与明细分表是否对得上
--     正常结果应为 0 行
-- ----------------------------------------------------------------------------
SELECT
    g.`user_id`,
    DATE(g.`measure_at`) AS `stat_date`,
    COUNT(*) AS `raw_count`,
    s.`record_count` AS `stat_count`,
    ROUND(AVG(g.`measure_value`), 1) AS `raw_avg`,
    s.`avg_value` AS `stat_avg`
FROM `tk_glucose_record` g
LEFT JOIN `tk_glucose_daily_stat` s
       ON s.`user_id` = g.`user_id` AND s.`stat_date` = DATE(g.`measure_at`)
WHERE g.`is_deleted` = 0
GROUP BY g.`user_id`, DATE(g.`measure_at`), s.`record_count`, s.`avg_value`
HAVING `raw_count` <> COALESCE(s.`record_count`, 0)
    OR `raw_avg` <> COALESCE(s.`avg_value`, 0);

-- ----------------------------------------------------------------------------
-- 13. 索引命中验证（重点看 key、rows、Extra）
--     说明：演示库仅 27 条血糖记录，优化器可能直接全表扫描，这是正常的成本选择；
--           数据量增大后会命中 idx_glucose_user_time。可用 FORCE INDEX 验证索引结构。
-- ----------------------------------------------------------------------------
EXPLAIN
SELECT `id`, `measure_value`, `measure_at`
FROM `tk_glucose_record`
WHERE `user_id` = 1
  AND `measure_at` >= DATE_SUB(NOW(), INTERVAL 7 DAY)
ORDER BY `measure_at` DESC
LIMIT 10;

EXPLAIN
SELECT `id`, `measure_value`, `measure_at`
FROM `tk_glucose_record` FORCE INDEX (`idx_glucose_user_time`)
WHERE `user_id` = 1
  AND `measure_at` >= DATE_SUB(NOW(), INTERVAL 7 DAY)
ORDER BY `measure_at` DESC
LIMIT 10;

-- ----------------------------------------------------------------------------
-- 14. 自定义函数演示（答辩时可现场执行）
-- ----------------------------------------------------------------------------
SELECT fn_age('1968-05-12')                       AS `age`,
       fn_bmi_level(24.8)                         AS `bmi_level`,
       fn_glucose_status(9.6, 3, 6.1, 7.8)        AS `glucose_status`,
       fn_calorie_burn(4.3, 65.0, 30)             AS `walk_30min_kcal`,
       fn_health_score(85.5, 92.0, 160)           AS `health_score`;

-- ----------------------------------------------------------------------------
-- 15. 存储过程调用示例（按需执行，注意会修改演示数据）
-- ----------------------------------------------------------------------------
-- 记录一次血糖，并查看返回的记录ID与判定状态
-- CALL `sp_record_glucose`(1, 6.4, 1, 0, NOW(), 1, '演示记录', @rid, @status);
-- SELECT @rid AS record_id, @status AS status_code;

-- 生成服药任务（幂等，可重复执行）
-- CALL `sp_generate_medication_logs`(1, CURDATE());

-- 绑定亲友（会把已存在的关系重置为待确认）
-- CALL `sp_bind_family`(1, '13900001024', '女儿', @relation_id);
-- SELECT @relation_id;
