-- ============================================================================
-- 糖康智护（tangkang）· 13 健康演示数据（血糖、用药、饮食、运动、报告）
-- ----------------------------------------------------------------------------
-- 说明：血糖写入后由触发器自动判定状态、刷新日统计并生成异常预警，
--       报告由存储过程按真实数据实时计算，保证演示数据自洽。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ----------------------------------------------------------------------------
-- 1. 生成最近 7 天服药任务（幂等）
-- ----------------------------------------------------------------------------
CALL `sp_generate_medication_logs`(1, CURDATE());
CALL `sp_generate_medication_logs`(1, DATE_SUB(CURDATE(), INTERVAL 1 DAY));
CALL `sp_generate_medication_logs`(1, DATE_SUB(CURDATE(), INTERVAL 2 DAY));
CALL `sp_generate_medication_logs`(1, DATE_SUB(CURDATE(), INTERVAL 3 DAY));
CALL `sp_generate_medication_logs`(1, DATE_SUB(CURDATE(), INTERVAL 4 DAY));
CALL `sp_generate_medication_logs`(1, DATE_SUB(CURDATE(), INTERVAL 5 DAY));
CALL `sp_generate_medication_logs`(1, DATE_SUB(CURDATE(), INTERVAL 6 DAY));

-- 历史任务：先假设全部按时服用（比计划晚 2 分钟，触发器自动写入延迟分钟数）
UPDATE `tk_medication_log`
SET `status` = 1,
    `taken_at` = DATE_ADD(TIMESTAMP(`plan_date`, `plan_time`), INTERVAL 2 MINUTE)
WHERE `user_id` = 1
  AND `plan_date` < CURDATE();

-- 再精确制造 3 条漏服，避免依赖自增 ID 造成结果随机
UPDATE `tk_medication_log`
SET `status` = 2,
    `taken_at` = NULL,
    `delay_minutes` = NULL
WHERE `user_id` = 1
  AND (
        (`plan_date` = DATE_SUB(CURDATE(), INTERVAL 6 DAY) AND `plan_id` = 5)
     OR (`plan_date` = DATE_SUB(CURDATE(), INTERVAL 4 DAY) AND `plan_id` = 2)
     OR (`plan_date` = DATE_SUB(CURDATE(), INTERVAL 2 DAY) AND `plan_id` = 4)
      );

-- 今日：早间已服，晚间待服
UPDATE `tk_medication_log`
SET `status` = 1, `taken_at` = TIMESTAMP(CURDATE(), '08:03:00')
WHERE `plan_id` = 1 AND `plan_date` = CURDATE();

UPDATE `tk_medication_log`
SET `status` = 1, `taken_at` = TIMESTAMP(CURDATE(), '07:35:00')
WHERE `plan_id` = 3 AND `plan_date` = CURDATE();

UPDATE `tk_medication_log`
SET `status` = 1, `taken_at` = TIMESTAMP(CURDATE(), '12:41:00')
WHERE `plan_id` = 4 AND `plan_date` = CURDATE();

-- ----------------------------------------------------------------------------
-- 2. 最近 7 天血糖记录（含 1 次低血糖、1 次严重高血糖，用于演示预警）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_glucose_record`
    (`user_id`, `measure_value`, `measure_type`, `meal_type`, `measure_at`, `source`, `device_id`, `remark`)
VALUES
    -- 6 天前
    (1, 6.8,  1, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 6 DAY), '07:10:00'), 1, 1, NULL),
    (1, 9.2,  3, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 6 DAY), '14:10:00'), 1, 1, '午餐后'),
    (1, 8.5,  3, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 6 DAY), '20:10:00'), 1, NULL, '晚餐后'),
    (1, 7.0,  4, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 6 DAY), '22:30:00'), 1, NULL, NULL),
    -- 5 天前
    (1, 6.2,  1, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 5 DAY), '07:05:00'), 1, 1, NULL),
    (1, 8.8,  3, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 5 DAY), '14:05:00'), 1, 1, NULL),
    (1, 7.9,  3, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 5 DAY), '20:05:00'), 1, NULL, NULL),
    (1, 6.7,  4, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 5 DAY), '22:20:00'), 1, NULL, NULL),
    -- 4 天前
    (1, 5.9,  1, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 4 DAY), '07:00:00'), 1, 1, NULL),
    (1, 15.2, 3, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 4 DAY), '14:00:00'), 1, 1, '聚餐后明显升高'),
    (1, 7.2,  3, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 4 DAY), '20:00:00'), 1, NULL, NULL),
    (1, 6.4,  4, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 4 DAY), '22:30:00'), 1, NULL, NULL),
    -- 3 天前
    (1, 3.6,  1, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 3 DAY), '06:50:00'), 1, 1, '晨起心慌出汗'),
    (1, 7.1,  3, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 3 DAY), '13:50:00'), 1, 1, NULL),
    (1, 6.8,  3, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 3 DAY), '19:50:00'), 1, NULL, NULL),
    (1, 6.2,  4, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 3 DAY), '22:10:00'), 1, NULL, NULL),
    -- 2 天前
    (1, 6.1,  1, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 2 DAY), '07:10:00'), 1, 1, NULL),
    (1, 8.2,  3, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 2 DAY), '14:10:00'), 1, 1, NULL),
    (1, 7.6,  3, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 2 DAY), '20:10:00'), 1, NULL, NULL),
    (1, 6.6,  4, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 2 DAY), '22:30:00'), 1, NULL, NULL),
    -- 昨天
    (1, 5.8,  1, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '07:00:00'), 1, 1, NULL),
    (1, 7.4,  3, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '14:00:00'), 1, 1, NULL),
    (1, 6.9,  3, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '20:00:00'), 1, NULL, NULL),
    (1, 6.3,  4, 0, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '22:20:00'), 1, NULL, NULL),
    -- 今天
    (1, 6.0,  1, 0, TIMESTAMP(CURDATE(), '07:10:00'), 1, 1, NULL),
    (1, 9.6,  3, 2, TIMESTAMP(CURDATE(), '14:20:00'), 1, 1, '午餐后偏高'),
    (1, 7.1,  6, 0, TIMESTAMP(CURDATE(), '15:30:00'), 1, NULL, '下午随机复测');

-- ----------------------------------------------------------------------------
-- 3. 饮食记录（通过存储过程换算营养并回写合计）
--    近 7 天每天 3 餐 + 加餐，保证饮食分析页与周报有完整数据
-- ----------------------------------------------------------------------------
-- 今天早餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 1, TIMESTAMP(CURDATE(), '07:30:00'), '燕麦牛奶配鸡蛋');
SET @d1 = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d1, 3, 200, @i);
CALL `sp_add_diet_item`(@d1, 5, 50, @i);
CALL `sp_add_diet_item`(@d1, 6, 250, @i);

-- 今天午餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 2, TIMESTAMP(CURDATE(), '12:10:00'), '米饭配西兰花鸡胸肉');
SET @d2 = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d2, 1, 150, @i);
CALL `sp_add_diet_item`(@d2, 8, 200, @i);
CALL `sp_add_diet_item`(@d2, 17, 100, @i);

-- 昨天早餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 1, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '07:20:00'), '全麦面包豆浆');
SET @d1b = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d1b, 4, 60, @i);
CALL `sp_add_diet_item`(@d1b, 7, 250, @i);
CALL `sp_add_diet_item`(@d1b, 12, 150, @i);

-- 昨天午餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '12:20:00'), '米饭鸡胸西兰花');
SET @d1l = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d1l, 1, 150, @i);
CALL `sp_add_diet_item`(@d1l, 17, 100, @i);
CALL `sp_add_diet_item`(@d1l, 8, 200, @i);

-- 昨天晚上
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '18:40:00'), '荞麦面配菠菜豆腐');
SET @d1d = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d1d, 22, 100, @i);
CALL `sp_add_diet_item`(@d1d, 9, 150, @i);
CALL `sp_add_diet_item`(@d1d, 19, 100, @i);

-- 昨天加餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 4, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '15:30:00'), '坚果与香蕉');
SET @d1s = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d1s, 24, 25, @i);
CALL `sp_add_diet_item`(@d1s, 13, 100, @i);

-- 前天早餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 1, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 2 DAY), '07:10:00'), '燕麦牛奶鸡蛋');
SET @d2b = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d2b, 3, 250, @i);
CALL `sp_add_diet_item`(@d2b, 5, 50, @i);
CALL `sp_add_diet_item`(@d2b, 6, 250, @i);

-- 前天午餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 2 DAY), '12:00:00'), '米饭瘦肉黄瓜');
SET @d2l = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d2l, 1, 150, @i);
CALL `sp_add_diet_item`(@d2l, 16, 80, @i);
CALL `sp_add_diet_item`(@d2l, 10, 150, @i);

-- 前天晚餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 2 DAY), '18:30:00'), '玉米菠菜豆腐');
SET @d2d = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d2d, 21, 200, @i);
CALL `sp_add_diet_item`(@d2d, 9, 150, @i);
CALL `sp_add_diet_item`(@d2d, 19, 100, @i);

-- 3 天前：早餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 1, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 3 DAY), '07:20:00'), '白粥鸡蛋豆浆');
SET @d3b = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d3b, 27, 250, @i);
CALL `sp_add_diet_item`(@d3b, 5, 50, @i);
CALL `sp_add_diet_item`(@d3b, 7, 250, @i);

-- 3 天前：午餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 3 DAY), '12:15:00'), '米饭瘦肉黄瓜');
SET @d3l = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d3l, 1, 200, @i);
CALL `sp_add_diet_item`(@d3l, 16, 100, @i);
CALL `sp_add_diet_item`(@d3l, 10, 150, @i);

-- 3 天前：晚餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 3 DAY), '18:50:00'), '荞麦面番茄豆腐');
SET @d3d = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d3d, 22, 100, @i);
CALL `sp_add_diet_item`(@d3d, 11, 200, @i);
CALL `sp_add_diet_item`(@d3d, 19, 150, @i);

-- 3 天前：加餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 4, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 3 DAY), '15:40:00'), '酸奶苹果');
SET @d3s = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d3s, 23, 150, @i);
CALL `sp_add_diet_item`(@d3s, 12, 150, @i);

-- 4 天前：早餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 1, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 4 DAY), '07:30:00'), '包子牛奶');
SET @d4b = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d4b, 28, 150, @i);
CALL `sp_add_diet_item`(@d4b, 6, 250, @i);

-- 4 天前：午餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 4 DAY), '12:10:00'), '米饭三文鱼西兰花');
SET @d4l = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d4l, 1, 200, @i);
CALL `sp_add_diet_item`(@d4l, 18, 100, @i);
CALL `sp_add_diet_item`(@d4l, 8, 200, @i);

-- 4 天前：晚餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 4 DAY), '18:20:00'), '玉米豆腐菠菜');
SET @d4d = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d4d, 21, 200, @i);
CALL `sp_add_diet_item`(@d4d, 19, 150, @i);
CALL `sp_add_diet_item`(@d4d, 9, 150, @i);

-- 4 天前：加餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 4, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 4 DAY), '16:00:00'), '坚果蓝莓');
SET @d4s = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d4s, 24, 25, @i);
CALL `sp_add_diet_item`(@d4s, 15, 80, @i);

-- 5 天前：早餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 1, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 5 DAY), '07:15:00'), '全麦面包豆浆鸡蛋');
SET @d5b = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d5b, 4, 80, @i);
CALL `sp_add_diet_item`(@d5b, 7, 250, @i);
CALL `sp_add_diet_item`(@d5b, 5, 50, @i);

-- 5 天前：午餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 5 DAY), '12:20:00'), '米饭鸡胸黄瓜');
SET @d5l = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d5l, 1, 200, @i);
CALL `sp_add_diet_item`(@d5l, 17, 120, @i);
CALL `sp_add_diet_item`(@d5l, 10, 150, @i);

-- 5 天前：晚餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 5 DAY), '18:40:00'), '荞麦面番茄三文鱼');
SET @d5d = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d5d, 22, 100, @i);
CALL `sp_add_diet_item`(@d5d, 11, 200, @i);
CALL `sp_add_diet_item`(@d5d, 18, 100, @i);

-- 5 天前：加餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 4, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 5 DAY), '15:20:00'), '酸奶香蕉');
SET @d5s = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d5s, 23, 150, @i);
CALL `sp_add_diet_item`(@d5s, 13, 100, @i);

-- 6 天前：早餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 1, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 6 DAY), '07:20:00'), '燕麦牛奶鸡蛋');
SET @d6b = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d6b, 3, 250, @i);
CALL `sp_add_diet_item`(@d6b, 5, 50, @i);
CALL `sp_add_diet_item`(@d6b, 6, 250, @i);

-- 6 天前：午餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 2, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 6 DAY), '12:00:00'), '米饭瘦肉西兰花');
SET @d6l = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d6l, 1, 200, @i);
CALL `sp_add_diet_item`(@d6l, 16, 100, @i);
CALL `sp_add_diet_item`(@d6l, 8, 200, @i);

-- 6 天前：晚餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 3, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 6 DAY), '18:10:00'), '水饺配菠菜');
SET @d6d = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d6d, 29, 200, @i);
CALL `sp_add_diet_item`(@d6d, 9, 150, @i);

-- 6 天前：加餐
INSERT INTO `tk_diet_record` (`user_id`, `meal_type`, `eat_at`, `remark`)
VALUES (1, 4, TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 6 DAY), '15:50:00'), '坚果苹果');
SET @d6s = LAST_INSERT_ID();
CALL `sp_add_diet_item`(@d6s, 24, 25, @i);
CALL `sp_add_diet_item`(@d6s, 12, 150, @i);

-- ----------------------------------------------------------------------------
-- 4. 运动记录（热量由生成列自动计算）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_exercise_record`
    (`user_id`, `exercise_id`, `exercise_name`, `start_at`, `duration_min`, `intensity`,
     `met`, `weight_kg`, `steps`, `distance_km`, `remark`)
VALUES
    (1, 1, '快走', TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '19:00:00'),
     30, 2, 4.3, 65.0, 4200, 2.80, '晚餐后散步'),
    (1, 5, '太极拳', TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 3 DAY), '07:00:00'),
     40, 1, 3.0, 65.0, NULL, NULL, '社区晨练'),
    (1, 6, '广场舞', TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 5 DAY), '19:30:00'),
     45, 2, 4.5, 65.0, NULL, NULL, '晚饭后广场舞');

-- ----------------------------------------------------------------------------
-- 5. 健康目标
-- ----------------------------------------------------------------------------
INSERT INTO `tk_health_goal`
    (`user_id`, `goal_type`, `target_value`, `unit`, `start_date`, `end_date`, `status`, `remark`)
VALUES
    (1, 1, 7.0,  'mmol/L', DATE_SUB(CURDATE(), INTERVAL 30 DAY), NULL, 1, '餐后2小时血糖目标'),
    (1, 3, 6000, '步',     DATE_SUB(CURDATE(), INTERVAL 30 DAY), NULL, 1, '每日步数目标'),
    (1, 2, 62.0, 'kg',     DATE_SUB(CURDATE(), INTERVAL 30 DAY), NULL, 1, '三个月减重目标');

-- ----------------------------------------------------------------------------
-- 6. 生成周报与月报（同一周期重复执行会覆盖）
-- ----------------------------------------------------------------------------
CALL `sp_generate_health_report`(1, 1, DATE_SUB(CURDATE(), INTERVAL 6 DAY), CURDATE(), @report_week);
CALL `sp_generate_health_report`(1, 2, DATE_SUB(CURDATE(), INTERVAL 29 DAY), CURDATE(), @report_month);
