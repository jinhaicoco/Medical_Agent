-- ============================================================================
-- 糖康智护（tangkang）· 10 视图
-- ----------------------------------------------------------------------------
-- 视图面向“页面直出”设计，后端一次查询即可拿到首页/血糖曲线/亲友看板数据，
-- 同时把状态文案、分级规则收敛在数据库层。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ----------------------------------------------------------------------------
-- 1. 用户总览（首页问候卡：昵称、年龄、BMI、今日记录数、最新血糖）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_user_overview` AS
SELECT
    u.`id`                                   AS `user_id`,
    u.`nickname`,
    u.`phone`,
    u.`avatar_url`,
    u.`gender`,
    u.`birthday`,
    fn_age(u.`birthday`)                     AS `age`,
    u.`points`,
    u.`growth_value`,
    ml.`level_name`,
    ml.`discount_rate`,
    p.`height_cm`,
    p.`weight_kg`,
    p.`bmi`,
    fn_bmi_level(p.`bmi`)                    AS `bmi_level`,
    p.`diabetes_type`,
    CASE p.`diabetes_type`
        WHEN 1 THEN '1型糖尿病'
        WHEN 2 THEN '2型糖尿病'
        WHEN 3 THEN '妊娠糖尿病'
        WHEN 4 THEN '糖尿病前期'
        ELSE '其他类型'
    END                                      AS `diabetes_type_name`,
    p.`target_glucose_min`,
    p.`target_glucose_max`,
    s.`big_font_mode`,
    (SELECT COUNT(*)
       FROM `tk_glucose_record` g
      WHERE g.`user_id` = u.`id`
        AND g.`is_deleted` = 0
        AND g.`measure_at` >= CURDATE()
        AND g.`measure_at` < DATE_ADD(CURDATE(), INTERVAL 1 DAY)) AS `today_record_count`,
    (SELECT g.`measure_value`
       FROM `tk_glucose_record` g
      WHERE g.`user_id` = u.`id` AND g.`is_deleted` = 0
      ORDER BY g.`measure_at` DESC
      LIMIT 1)                               AS `latest_glucose`,
    (SELECT g.`measure_at`
       FROM `tk_glucose_record` g
      WHERE g.`user_id` = u.`id` AND g.`is_deleted` = 0
      ORDER BY g.`measure_at` DESC
      LIMIT 1)                               AS `latest_glucose_at`,
    (SELECT COUNT(*)
       FROM `tk_medication_log` l
      WHERE l.`user_id` = u.`id`
        AND l.`plan_date` = CURDATE()
        AND l.`status` = 0)                  AS `today_pending_medication`
FROM `tk_user` u
JOIN `tk_member_level` ml ON ml.`id` = u.`member_level_id`
LEFT JOIN `tk_user_profile` p ON p.`user_id` = u.`id`
LEFT JOIN `tk_user_setting` s ON s.`user_id` = u.`id`
WHERE u.`status` = 1;

-- ----------------------------------------------------------------------------
-- 2. 近 7 天血糖明细（血糖曲线点位）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_glucose_trend_7d` AS
WITH `recent` AS (
    SELECT g.*
      FROM `tk_glucose_record` g
     WHERE g.`is_deleted` = 0
       AND g.`measure_at` >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)
       AND g.`measure_at` < DATE_ADD(CURDATE(), INTERVAL 1 DAY)
)
SELECT
    r.`user_id`,
    DATE(r.`measure_at`)                     AS `stat_date`,
    DATE_FORMAT(r.`measure_at`, '%m-%d %H:%i') AS `measure_time_label`,
    r.`measure_value`,
    r.`measure_type`,
    CASE r.`measure_type`
        WHEN 1 THEN '空腹'
        WHEN 2 THEN '餐前'
        WHEN 3 THEN '餐后2小时'
        WHEN 4 THEN '睡前'
        WHEN 5 THEN '凌晨'
        ELSE '随机'
    END                                      AS `measure_type_name`,
    CASE r.`meal_type`
        WHEN 1 THEN '早餐'
        WHEN 2 THEN '午餐'
        WHEN 3 THEN '晚餐'
        WHEN 4 THEN '加餐'
        ELSE ''
    END                                      AS `meal_type_name`,
    r.`status`,
    CASE r.`status`
        WHEN 1 THEN '偏低'
        WHEN 2 THEN '正常'
        WHEN 3 THEN '偏高'
        WHEN 4 THEN '严重偏高'
        ELSE '未判定'
    END                                      AS `status_name`,
    r.`source`
FROM `recent` r;

-- ----------------------------------------------------------------------------
-- 3. 近 7 天血糖日汇总（曲线图下方的平均/最高/最低/达标率卡片）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_glucose_week_summary` AS
SELECT
    d.`user_id`,
    d.`stat_date`,
    d.`record_count`,
    d.`avg_value`,
    d.`max_value`,
    d.`min_value`,
    d.`fasting_avg`,
    d.`postprandial_avg`,
    d.`normal_rate`,
    d.`high_count`,
    d.`low_count`
FROM `tk_glucose_daily_stat` d
WHERE d.`stat_date` >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)
  AND d.`stat_date` <= CURDATE();

-- ----------------------------------------------------------------------------
-- 4. 今日用药任务（首页/数据记录页）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_today_medication` AS
SELECT
    l.`id`             AS `log_id`,
    l.`user_id`,
    l.`plan_id`,
    m.`drug_name`,
    m.`specification`,
    m.`dosage_unit`,
    COALESCE(pl.`dosage`, m.`dosage`) AS `dosage`,
    pl.`remind_time`,
    l.`status`,
    CASE l.`status`
        WHEN 0 THEN '待服用'
        WHEN 1 THEN '已服用'
        WHEN 2 THEN '已漏服'
        ELSE '已跳过'
    END                AS `status_name`,
    l.`taken_at`,
    l.`delay_minutes`
FROM `tk_medication_log` l
JOIN `tk_medication` m ON m.`id` = l.`medication_id`
JOIN `tk_medication_plan` pl ON pl.`id` = l.`plan_id`
WHERE l.`plan_date` = CURDATE();

-- ----------------------------------------------------------------------------
-- 5. 近 30 天用药依从性
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_medication_adherence_30d` AS
SELECT
    l.`user_id`,
    COUNT(*)                                             AS `total_count`,
    SUM(l.`status` = 1)                                  AS `taken_count`,
    SUM(l.`status` = 2)                                  AS `missed_count`,
    SUM(l.`status` = 3)                                  AS `skipped_count`,
    ROUND(SUM(l.`status` = 1) / NULLIF(SUM(l.`status` IN (1, 2, 3)), 0) * 100, 2) AS `adherence_rate`
FROM `tk_medication_log` l
WHERE l.`plan_date` >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)
  AND l.`plan_date` <= CURDATE()
GROUP BY l.`user_id`;

-- ----------------------------------------------------------------------------
-- 6. 饮食日汇总（饮食分析页）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_diet_daily_summary` AS
SELECT
    d.`user_id`,
    DATE(d.`eat_at`)          AS `stat_date`,
    COUNT(*)                  AS `meal_count`,
    ROUND(SUM(d.`total_calorie`), 1) AS `total_calorie`,
    ROUND(SUM(d.`total_carb`), 1)    AS `total_carb`,
    ROUND(SUM(d.`total_protein`), 1) AS `total_protein`,
    ROUND(SUM(d.`total_fat`), 1)     AS `total_fat`
FROM `tk_diet_record` d
WHERE d.`eat_at` >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)
  AND d.`eat_at` < DATE_ADD(CURDATE(), INTERVAL 1 DAY)
GROUP BY d.`user_id`, DATE(d.`eat_at`);

-- ----------------------------------------------------------------------------
-- 7. 运动日汇总（运动记录页）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_exercise_daily_summary` AS
SELECT
    e.`user_id`,
    DATE(e.`start_at`)          AS `stat_date`,
    COUNT(*)                    AS `record_count`,
    SUM(e.`duration_min`)       AS `total_min`,
    ROUND(SUM(e.`calorie`), 1)  AS `total_calorie`
FROM `tk_exercise_record` e
WHERE e.`start_at` >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)
  AND e.`start_at` < DATE_ADD(CURDATE(), INTERVAL 1 DAY)
GROUP BY e.`user_id`, DATE(e.`start_at`);

-- ----------------------------------------------------------------------------
-- 8. 每个用户每类报告的最新一期
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_latest_health_report` AS
SELECT *
FROM (
    SELECT
        r.*,
        ROW_NUMBER() OVER (
            PARTITION BY r.`user_id`, r.`report_type`
            ORDER BY r.`period_end` DESC
        ) AS `rn`
    FROM `tk_health_report` r
) t
WHERE t.`rn` = 1;

-- ----------------------------------------------------------------------------
-- 9. 亲友看板：已绑定亲友可看到长辈最新血糖
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_family_glucose_latest` AS
SELECT
    fr.`id`               AS `relation_id`,
    fr.`user_id`          AS `elder_id`,
    fr.`relative_user_id`,
    fr.`relation`,
    u.`nickname`          AS `elder_name`,
    lg.`measure_value`,
    lg.`measure_at`,
    lg.`status`,
    lg.`status_name`
FROM `tk_family_relation` fr
JOIN `tk_user` u ON u.`id` = fr.`user_id`
LEFT JOIN (
    SELECT
        g.`user_id`,
        g.`measure_value`,
        g.`measure_at`,
        g.`status`,
        CASE g.`status`
            WHEN 1 THEN '偏低'
            WHEN 2 THEN '正常'
            WHEN 3 THEN '偏高'
            WHEN 4 THEN '严重偏高'
            ELSE '未判定'
        END AS `status_name`,
        ROW_NUMBER() OVER (
            PARTITION BY g.`user_id`
            ORDER BY g.`measure_at` DESC
        ) AS `rn`
    FROM `tk_glucose_record` g
    WHERE g.`is_deleted` = 0
) lg ON lg.`user_id` = fr.`user_id` AND lg.`rn` = 1
WHERE fr.`status` = 1;

-- 说明：积分排行榜 v_user_points_rank、可用优惠券 v_available_coupon
--       属于“积分/钱包/商城”可选业务模块，核心版不提供。

-- ----------------------------------------------------------------------------
-- 12. 已发布文章
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_article_published` AS
SELECT
    a.`id`,
    a.`title`,
    a.`category`,
    a.`cover_url`,
    a.`summary`,
    a.`author`,
    a.`tags`,
    a.`view_count`,
    a.`like_count`,
    a.`favorite_count`,
    a.`published_at`
FROM `tk_article` a
WHERE a.`status` = 1
  AND (a.`published_at` IS NULL OR a.`published_at` <= NOW());

-- ----------------------------------------------------------------------------
-- 13. 今日健康贴士（优先取指定日期，其次按日期加权轮换）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_today_tip` AS
SELECT
    t.`id`,
    t.`tip_content`,
    t.`category`
FROM `tk_health_tip` t
WHERE t.`status` = 1
  AND (t.`tip_date` IS NULL OR t.`tip_date` = CURDATE())
ORDER BY (t.`tip_date` IS NULL) ASC,
         -LN((CONV(SUBSTR(MD5(CONCAT(t.`id`, '-', CURDATE())), 1, 8), 16, 10) + 1) / 4294967297)
             / GREATEST(t.`weight`, 1) DESC,
         t.`id`;

-- 说明：订单详情 v_order_detail 属于“商城/订单”可选业务模块，核心版不提供。
