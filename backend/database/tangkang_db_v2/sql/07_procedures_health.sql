-- ============================================================================
-- 糖康智护（tangkang）· 07 健康业务存储过程
-- ----------------------------------------------------------------------------
-- 说明：把“记录血糖 / 加积分 / 签到 / 生成服药计划 / 饮食明细 / 生成报告”
--       等跨表业务封装在数据库层，保证事务一致性与口径统一。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

DROP PROCEDURE IF EXISTS `sp_refresh_glucose_daily`;
DROP PROCEDURE IF EXISTS `sp_add_points`;
DROP PROCEDURE IF EXISTS `sp_record_glucose`;
DROP PROCEDURE IF EXISTS `sp_daily_checkin`;
DROP PROCEDURE IF EXISTS `sp_generate_medication_logs`;
DROP PROCEDURE IF EXISTS `sp_add_diet_item`;
DROP PROCEDURE IF EXISTS `sp_generate_health_report`;

DELIMITER $$

-- ----------------------------------------------------------------------------
-- 刷新某用户某天的血糖日统计（幂等，可由触发器/定时任务重复调用）
-- ----------------------------------------------------------------------------
CREATE PROCEDURE `sp_refresh_glucose_daily`(
    IN p_user_id BIGINT UNSIGNED,
    IN p_date    DATE
)
BEGIN
    DECLARE v_cnt INT DEFAULT 0;

    SELECT COUNT(*) INTO v_cnt
    FROM `tk_glucose_record`
    WHERE `user_id` = p_user_id
      AND `is_deleted` = 0
      AND `measure_at` >= p_date
      AND `measure_at` < DATE_ADD(p_date, INTERVAL 1 DAY);

    IF v_cnt = 0 THEN
        DELETE FROM `tk_glucose_daily_stat`
        WHERE `user_id` = p_user_id AND `stat_date` = p_date;
    ELSE
        INSERT INTO `tk_glucose_daily_stat`
            (`user_id`, `stat_date`, `record_count`, `avg_value`, `max_value`, `min_value`,
             `fasting_avg`, `postprandial_avg`, `high_count`, `low_count`, `normal_count`, `normal_rate`)
        SELECT
            `user_id`,
            p_date,
            COUNT(*),
            ROUND(AVG(`measure_value`), 1),
            MAX(`measure_value`),
            MIN(`measure_value`),
            ROUND(AVG(CASE WHEN `measure_type` = 1 THEN `measure_value` END), 1),
            ROUND(AVG(CASE WHEN `measure_type` = 3 THEN `measure_value` END), 1),
            SUM(`status` IN (3, 4)),
            SUM(`status` = 1),
            SUM(`status` = 2),
            ROUND(SUM(`status` = 2) / NULLIF(COUNT(*), 0) * 100, 2)
        FROM `tk_glucose_record`
        WHERE `user_id` = p_user_id
          AND `is_deleted` = 0
          AND `measure_at` >= p_date
          AND `measure_at` < DATE_ADD(p_date, INTERVAL 1 DAY)
        GROUP BY `user_id`
        ON DUPLICATE KEY UPDATE
            `record_count`     = VALUES(`record_count`),
            `avg_value`        = VALUES(`avg_value`),
            `max_value`        = VALUES(`max_value`),
            `min_value`        = VALUES(`min_value`),
            `fasting_avg`      = VALUES(`fasting_avg`),
            `postprandial_avg` = VALUES(`postprandial_avg`),
            `high_count`       = VALUES(`high_count`),
            `low_count`        = VALUES(`low_count`),
            `normal_count`     = VALUES(`normal_count`),
            `normal_rate`      = VALUES(`normal_rate`);
    END IF;
END$$

-- ----------------------------------------------------------------------------
-- 积分增减：属于可选业务模块（依赖 tk_points_log / tk_member_level 成长值），
--           前端当前未使用，核心版不提供。完整定义见 tangkang-db 完整版。
-- ----------------------------------------------------------------------------

-- ----------------------------------------------------------------------------
-- 记录血糖：校验 → 入库（触发器判定状态）→ 每日前 3 条奖励 2 积分
-- ----------------------------------------------------------------------------
CREATE PROCEDURE `sp_record_glucose`(
    IN  p_user_id      BIGINT UNSIGNED,
    IN  p_value        DECIMAL(4,1),
    IN  p_measure_type TINYINT UNSIGNED,
    IN  p_meal_type    TINYINT UNSIGNED,
    IN  p_measure_at   DATETIME,
    IN  p_source       TINYINT UNSIGNED,
    IN  p_remark       VARCHAR(255),
    OUT p_record_id    BIGINT UNSIGNED,
    OUT p_status       TINYINT UNSIGNED
)
BEGIN
    DECLARE v_measure_at DATETIME;

    IF p_value IS NULL OR p_value < 0.5 OR p_value > 40.0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '血糖值必须在 0.5~40.0 mmol/L 之间';
    END IF;

    IF p_measure_type IS NULL OR p_measure_type NOT BETWEEN 1 AND 6 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '测量类型必须是 1~6';
    END IF;

    IF p_meal_type IS NOT NULL AND p_meal_type NOT BETWEEN 0 AND 4 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '餐次类型必须是 0~4';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM `tk_user` WHERE `id` = p_user_id AND `status` = 1) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '用户不存在或已被禁用';
    END IF;

    SET v_measure_at = COALESCE(p_measure_at, NOW());

    INSERT INTO `tk_glucose_record`
        (`user_id`, `measure_value`, `measure_type`, `meal_type`, `measure_at`, `source`, `remark`)
    VALUES
        (p_user_id, p_value, p_measure_type, COALESCE(p_meal_type, 0),
         v_measure_at, COALESCE(p_source, 1), p_remark);

    SET p_record_id = LAST_INSERT_ID();

    SELECT `status` INTO p_status
      FROM `tk_glucose_record`
     WHERE `id` = p_record_id;

    -- 核心版不依赖积分表：记录血糖的积分奖励属于可选业务模块，
    -- 如启用积分功能，可在完整版中使用带奖励的 sp_record_glucose。
END$$

-- ----------------------------------------------------------------------------
-- 每日签到：属于可选业务模块（依赖 tk_checkin_log / 积分），核心版不提供。
--           如前端后续增加“签到”页面，可从完整版 tangkang-db 引入。
-- ----------------------------------------------------------------------------

-- ----------------------------------------------------------------------------
-- 生成某用户某天的服药打卡任务（幂等，定时任务每天调用）
-- ----------------------------------------------------------------------------
CREATE PROCEDURE `sp_generate_medication_logs`(
    IN p_user_id BIGINT UNSIGNED,
    IN p_date    DATE
)
BEGIN
    INSERT INTO `tk_medication_log`
        (`user_id`, `plan_id`, `medication_id`, `plan_date`, `plan_time`, `status`)
    SELECT
        m.`user_id`, pl.`id`, pl.`medication_id`, p_date, pl.`remind_time`, 0
    FROM `tk_medication_plan` pl
    JOIN `tk_medication` m ON m.`id` = pl.`medication_id`
    WHERE pl.`user_id` = p_user_id
      AND pl.`status` = 1
      AND m.`status` = 1
      AND p_date BETWEEN m.`start_date` AND COALESCE(m.`end_date`, '9999-12-31')
      AND FIND_IN_SET(WEEKDAY(p_date) + 1, pl.`repeat_days`) > 0
    ON DUPLICATE KEY UPDATE
        `plan_time` = VALUES(`plan_time`);
END$$

-- ----------------------------------------------------------------------------
-- 添加饮食明细：按食物库换算营养快照，并回写主表合计
-- ----------------------------------------------------------------------------
CREATE PROCEDURE `sp_add_diet_item`(
    IN  p_record_id BIGINT UNSIGNED,
    IN  p_food_id   BIGINT UNSIGNED,
    IN  p_weight_g  DECIMAL(7,1),
    OUT p_item_id   BIGINT UNSIGNED
)
BEGIN
    DECLARE v_food_name VARCHAR(100);
    DECLARE v_calorie   DECIMAL(6,1);
    DECLARE v_carb      DECIMAL(6,1);
    DECLARE v_protein   DECIMAL(6,1);
    DECLARE v_fat       DECIMAL(6,1);
    DECLARE v_gi        TINYINT UNSIGNED;
    DECLARE v_sum_cal   DECIMAL(8,1);
    DECLARE v_sum_carb  DECIMAL(8,1);
    DECLARE v_sum_pro   DECIMAL(8,1);
    DECLARE v_sum_fat   DECIMAL(8,1);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    IF p_weight_g IS NULL OR p_weight_g <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '食用重量必须大于 0';
    END IF;

    IF p_weight_g > 5000 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '单次食用重量不能超过 5000 克';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM `tk_diet_record` WHERE `id` = p_record_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '饮食记录不存在';
    END IF;

    SELECT `food_name`, `calorie`, `carbohydrate`, `protein`, `fat`, `gi`
      INTO v_food_name, v_calorie, v_carb, v_protein, v_fat, v_gi
      FROM `tk_food`
     WHERE `id` = p_food_id AND `status` = 1;

    IF v_food_name IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '食物不存在或已下架';
    END IF;

    START TRANSACTION;

    INSERT INTO `tk_diet_record_item`
        (`record_id`, `food_id`, `food_name`, `weight_g`, `calorie`, `carbohydrate`, `protein`, `fat`, `gi`)
    VALUES
        (p_record_id, p_food_id, v_food_name, p_weight_g,
         ROUND(v_calorie * p_weight_g / 100, 1),
         ROUND(v_carb * p_weight_g / 100, 1),
         ROUND(v_protein * p_weight_g / 100, 1),
         ROUND(v_fat * p_weight_g / 100, 1),
         v_gi);

    SET p_item_id = LAST_INSERT_ID();

    SELECT COALESCE(SUM(`calorie`), 0),
           COALESCE(SUM(`carbohydrate`), 0),
           COALESCE(SUM(`protein`), 0),
           COALESCE(SUM(`fat`), 0)
      INTO v_sum_cal, v_sum_carb, v_sum_pro, v_sum_fat
      FROM `tk_diet_record_item`
     WHERE `record_id` = p_record_id;

    UPDATE `tk_diet_record`
       SET `total_calorie` = v_sum_cal,
           `total_carb` = v_sum_carb,
           `total_protein` = v_sum_pro,
           `total_fat` = v_sum_fat
     WHERE `id` = p_record_id;

    COMMIT;
END$$

-- ----------------------------------------------------------------------------
-- 生成健康周报/月报（同一周期重复调用会覆盖更新）
-- ----------------------------------------------------------------------------
CREATE PROCEDURE `sp_generate_health_report`(
    IN  p_user_id     BIGINT UNSIGNED,
    IN  p_report_type TINYINT UNSIGNED,
    IN  p_start       DATE,
    IN  p_end         DATE,
    OUT p_report_id   BIGINT UNSIGNED
)
BEGIN
    DECLARE v_avg          DECIMAL(4,1) DEFAULT NULL;
    DECLARE v_max          DECIMAL(4,1) DEFAULT NULL;
    DECLARE v_min          DECIMAL(4,1) DEFAULT NULL;
    DECLARE v_fasting      DECIMAL(4,1) DEFAULT NULL;
    DECLARE v_post         DECIMAL(4,1) DEFAULT NULL;
    DECLARE v_count        INT UNSIGNED DEFAULT 0;
    DECLARE v_days         INT UNSIGNED DEFAULT 0;
    DECLARE v_normal_rate  DECIMAL(5,2) DEFAULT 0;
    DECLARE v_high         INT UNSIGNED DEFAULT 0;
    DECLARE v_low          INT UNSIGNED DEFAULT 0;
    DECLARE v_adherence    DECIMAL(5,2) DEFAULT 0;
    DECLARE v_diet_avg     DECIMAL(8,1) DEFAULT 0;
    DECLARE v_exercise_min INT UNSIGNED DEFAULT 0;
    DECLARE v_exercise_cal DECIMAL(8,1) DEFAULT 0;
    DECLARE v_score        TINYINT UNSIGNED DEFAULT 0;
    DECLARE v_suggestion   TEXT;
    DECLARE v_detail       JSON;
    DECLARE v_period_days  INT;

    IF p_report_type IS NULL OR p_report_type NOT IN (1, 2) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '报告类型只能是 1（周报）或 2（月报）';
    END IF;
    IF p_start IS NULL OR p_end IS NULL OR p_end < p_start THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '报告统计周期不合法';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM `tk_user` WHERE `id` = p_user_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '用户不存在';
    END IF;

    SET v_period_days = DATEDIFF(p_end, p_start) + 1;

    -- 1) 血糖指标
    SELECT
        ROUND(AVG(`measure_value`), 1),
        MAX(`measure_value`),
        MIN(`measure_value`),
        ROUND(AVG(CASE WHEN `measure_type` = 1 THEN `measure_value` END), 1),
        ROUND(AVG(CASE WHEN `measure_type` = 3 THEN `measure_value` END), 1),
        COUNT(*),
        COUNT(DISTINCT DATE(`measure_at`)),
        ROUND(SUM(`status` = 2) / NULLIF(COUNT(*), 0) * 100, 2),
        COALESCE(SUM(`status` IN (3, 4)), 0),
        COALESCE(SUM(`status` = 1), 0)
      INTO
        v_avg, v_max, v_min, v_fasting, v_post,
        v_count, v_days, v_normal_rate, v_high, v_low
      FROM `tk_glucose_record`
     WHERE `user_id` = p_user_id
       AND `is_deleted` = 0
       AND `measure_at` >= p_start
       AND `measure_at` < DATE_ADD(p_end, INTERVAL 1 DAY);

    -- 2) 饮食：日均摄入热量
    SELECT ROUND(SUM(`total_calorie`) / v_period_days, 0)
      INTO v_diet_avg
      FROM `tk_diet_record`
     WHERE `user_id` = p_user_id
       AND `eat_at` >= p_start
       AND `eat_at` < DATE_ADD(p_end, INTERVAL 1 DAY);

    -- 3) 运动：总时长、总消耗
    SELECT COALESCE(SUM(`duration_min`), 0), COALESCE(SUM(`calorie`), 0)
      INTO v_exercise_min, v_exercise_cal
      FROM `tk_exercise_record`
     WHERE `user_id` = p_user_id
       AND `start_at` >= p_start
       AND `start_at` < DATE_ADD(p_end, INTERVAL 1 DAY);

    -- 4) 用药依从率（已服 / 应服，跳过不计入分母）
    SELECT ROUND(SUM(`status` = 1) / NULLIF(SUM(`status` IN (1, 2, 3)), 0) * 100, 2)
      INTO v_adherence
      FROM `tk_medication_log`
     WHERE `user_id` = p_user_id
       AND `plan_date` BETWEEN p_start AND p_end;

    SET v_normal_rate = COALESCE(v_normal_rate, 0);
    SET v_adherence   = COALESCE(v_adherence, 0);
    SET v_diet_avg    = COALESCE(v_diet_avg, 0);
    SET v_score       = fn_health_score(v_normal_rate, v_adherence, v_exercise_min);

    -- 5) 生成可读建议
    SET v_suggestion = CONCAT(
        '统计周期：', DATE_FORMAT(p_start, '%Y-%m-%d'), ' 至 ', DATE_FORMAT(p_end, '%Y-%m-%d'), '。',
        '共记录血糖', v_count, '次，达标率', v_normal_rate, '%，',
        '用药依从率', v_adherence, '%，运动', v_exercise_min, '分钟。',
        CASE
            WHEN v_count = 0 THEN '本周期暂无血糖记录，建议每天至少监测空腹和餐后2小时血糖各1次。'
            WHEN v_normal_rate >= 90 THEN '血糖控制良好，请继续保持规律监测和健康生活方式。'
            WHEN v_normal_rate >= 70 THEN '血糖总体平稳，请关注餐后血糖波动，减少高GI食物摄入。'
            ELSE '血糖达标率偏低，建议尽快复诊，由医生评估并调整治疗方案。'
        END,
        CASE WHEN v_adherence < 80 THEN '用药依从性不足，请设置用药提醒并按时服药。' ELSE '' END,
        CASE WHEN v_exercise_min < 150 THEN '本周运动不足150分钟，建议每周至少5次、每次30分钟中等强度运动。'
             ELSE '运动量达标，继续保持。' END
    );

    SET v_detail = JSON_OBJECT(
        'glucose', JSON_OBJECT(
            'avg', v_avg, 'max', v_max, 'min', v_min,
            'fastingAvg', v_fasting, 'postprandialAvg', v_post,
            'normalRate', v_normal_rate, 'highCount', v_high,
            'lowCount', v_low, 'recordCount', v_count, 'recordDays', v_days
        ),
        'diet', JSON_OBJECT('avgCalorie', v_diet_avg),
        'exercise', JSON_OBJECT('totalMin', v_exercise_min, 'totalCalorie', v_exercise_cal),
        'medication', JSON_OBJECT('adherence', v_adherence),
        'score', v_score
    );

    INSERT INTO `tk_health_report`
        (`user_id`, `report_type`, `period_start`, `period_end`,
         `glucose_avg`, `glucose_max`, `glucose_min`, `fasting_avg`, `postprandial_avg`,
         `normal_rate`, `high_count`, `low_count`, `record_count`, `record_days`,
         `medication_adherence`, `diet_avg_calorie`, `exercise_total_min`,
         `exercise_total_calorie`, `health_score`, `suggestion`, `detail`, `status`)
    VALUES
        (p_user_id, p_report_type, p_start, p_end,
         v_avg, v_max, v_min, v_fasting, v_post,
         v_normal_rate, v_high, v_low, v_count, v_days,
         v_adherence, v_diet_avg, v_exercise_min,
         v_exercise_cal, v_score, v_suggestion, v_detail, 1)
    ON DUPLICATE KEY UPDATE
        `id` = LAST_INSERT_ID(`id`),
        `period_end` = VALUES(`period_end`),
        `glucose_avg` = VALUES(`glucose_avg`),
        `glucose_max` = VALUES(`glucose_max`),
        `glucose_min` = VALUES(`glucose_min`),
        `fasting_avg` = VALUES(`fasting_avg`),
        `postprandial_avg` = VALUES(`postprandial_avg`),
        `normal_rate` = VALUES(`normal_rate`),
        `high_count` = VALUES(`high_count`),
        `low_count` = VALUES(`low_count`),
        `record_count` = VALUES(`record_count`),
        `record_days` = VALUES(`record_days`),
        `medication_adherence` = VALUES(`medication_adherence`),
        `diet_avg_calorie` = VALUES(`diet_avg_calorie`),
        `exercise_total_min` = VALUES(`exercise_total_min`),
        `exercise_total_calorie` = VALUES(`exercise_total_calorie`),
        `health_score` = VALUES(`health_score`),
        `suggestion` = VALUES(`suggestion`),
        `detail` = VALUES(`detail`),
        `generated_at` = CURRENT_TIMESTAMP,
        `status` = 1;

    SET p_report_id = LAST_INSERT_ID();
END$$

DELIMITER ;
