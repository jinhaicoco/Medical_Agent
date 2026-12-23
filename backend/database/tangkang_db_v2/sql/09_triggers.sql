-- ============================================================================
-- 糖康智护（tangkang）· 09 触发器
-- ----------------------------------------------------------------------------
-- 设计原则：
--   1. 血糖状态由数据库统一判定，前端/后端不再各写一套阈值；
--   2. 血糖写入后自动刷新日统计，图表查询直接命中统计表；
--   3. 低血糖/严重高血糖自动生成预警消息；
--   4. 新用户自动初始化档案、设置、钱包，避免“半初始化”脏数据。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

DROP TRIGGER IF EXISTS `trg_user_after_insert`;
DROP TRIGGER IF EXISTS `trg_glucose_before_insert`;
DROP TRIGGER IF EXISTS `trg_glucose_before_update`;
DROP TRIGGER IF EXISTS `trg_glucose_after_insert`;
DROP TRIGGER IF EXISTS `trg_glucose_after_update`;
DROP TRIGGER IF EXISTS `trg_glucose_after_delete`;
DROP TRIGGER IF EXISTS `trg_medlog_before_update`;

DELIMITER $$

-- ----------------------------------------------------------------------------
-- 新用户注册：自动创建健康档案、偏好设置
-- （钱包属于可选业务模块，核心版不创建）
-- ----------------------------------------------------------------------------
CREATE TRIGGER `trg_user_after_insert`
AFTER INSERT ON `tk_user`
FOR EACH ROW
BEGIN
    INSERT IGNORE INTO `tk_user_profile` (`user_id`) VALUES (NEW.`id`);
    INSERT IGNORE INTO `tk_user_setting` (`user_id`) VALUES (NEW.`id`);
END$$

-- ----------------------------------------------------------------------------
-- 新增血糖记录：按用户个性化目标判定状态
-- ----------------------------------------------------------------------------
CREATE TRIGGER `trg_glucose_before_insert`
BEFORE INSERT ON `tk_glucose_record`
FOR EACH ROW
BEGIN
    DECLARE v_fasting DECIMAL(4,1) DEFAULT 6.1;
    DECLARE v_post    DECIMAL(4,1) DEFAULT 7.8;

    SELECT `fasting_target_max`, `postprandial_target_max`
      INTO v_fasting, v_post
      FROM `tk_user_profile`
     WHERE `user_id` = NEW.`user_id`;

    SET NEW.`status` = fn_glucose_status(
        NEW.`measure_value`, NEW.`measure_type`, v_fasting, v_post
    );
END$$

-- ----------------------------------------------------------------------------
-- 修改血糖记录：重新判定状态
-- ----------------------------------------------------------------------------
CREATE TRIGGER `trg_glucose_before_update`
BEFORE UPDATE ON `tk_glucose_record`
FOR EACH ROW
BEGIN
    DECLARE v_fasting DECIMAL(4,1) DEFAULT 6.1;
    DECLARE v_post    DECIMAL(4,1) DEFAULT 7.8;

    SELECT `fasting_target_max`, `postprandial_target_max`
      INTO v_fasting, v_post
      FROM `tk_user_profile`
     WHERE `user_id` = NEW.`user_id`;

    SET NEW.`status` = fn_glucose_status(
        NEW.`measure_value`, NEW.`measure_type`, v_fasting, v_post
    );
END$$

-- ----------------------------------------------------------------------------
-- 新增血糖记录后：刷新日统计 + 异常预警
-- ----------------------------------------------------------------------------
CREATE TRIGGER `trg_glucose_after_insert`
AFTER INSERT ON `tk_glucose_record`
FOR EACH ROW
BEGIN
    IF EXISTS (SELECT 1 FROM `tk_user` WHERE `id` = NEW.`user_id`) THEN
        CALL `sp_refresh_glucose_daily`(NEW.`user_id`, DATE(NEW.`measure_at`));
    END IF;

    IF NEW.`is_deleted` = 0
       AND NEW.`status` IN (1, 4)
       AND COALESCE((SELECT `notify_glucose` FROM `tk_user_setting` WHERE `user_id` = NEW.`user_id`), 1) = 1
    THEN
        INSERT INTO `tk_notification`
            (`user_id`, `notify_type`, `title`, `content`, `level`, `biz_type`, `biz_id`)
        VALUES (
            NEW.`user_id`,
            1,
            CASE NEW.`status` WHEN 1 THEN '低血糖预警' ELSE '血糖严重偏高预警' END,
            CONCAT(
                '您于 ', DATE_FORMAT(NEW.`measure_at`, '%m-%d %H:%i'),
                ' 测得血糖 ', NEW.`measure_value`, ' mmol/L，',
                CASE NEW.`status`
                    WHEN 1 THEN '低于 3.9 mmol/L，请立即补充含糖食物并复测。'
                    ELSE '已超过 13.9 mmol/L，请及时复测并联系医生。'
                END
            ),
            CASE NEW.`status` WHEN 1 THEN 3 ELSE 2 END,
            1,
            NEW.`id`
        );
    END IF;
END$$

-- ----------------------------------------------------------------------------
-- 修改血糖记录后：刷新受影响日期的统计（改时间时刷新两天）
-- ----------------------------------------------------------------------------
CREATE TRIGGER `trg_glucose_after_update`
AFTER UPDATE ON `tk_glucose_record`
FOR EACH ROW
BEGIN
    IF EXISTS (SELECT 1 FROM `tk_user` WHERE `id` = NEW.`user_id`) THEN
        CALL `sp_refresh_glucose_daily`(NEW.`user_id`, DATE(NEW.`measure_at`));
        IF DATE(OLD.`measure_at`) <> DATE(NEW.`measure_at`) THEN
            CALL `sp_refresh_glucose_daily`(NEW.`user_id`, DATE(OLD.`measure_at`));
        END IF;
    END IF;
END$$

-- ----------------------------------------------------------------------------
-- 删除血糖记录后：刷新日统计
-- ----------------------------------------------------------------------------
CREATE TRIGGER `trg_glucose_after_delete`
AFTER DELETE ON `tk_glucose_record`
FOR EACH ROW
BEGIN
    IF EXISTS (SELECT 1 FROM `tk_user` WHERE `id` = OLD.`user_id`) THEN
        CALL `sp_refresh_glucose_daily`(OLD.`user_id`, DATE(OLD.`measure_at`));
    END IF;
END$$

-- ----------------------------------------------------------------------------
-- 服药打卡：自动计算提前/延迟分钟数
-- ----------------------------------------------------------------------------
CREATE TRIGGER `trg_medlog_before_update`
BEFORE UPDATE ON `tk_medication_log`
FOR EACH ROW
BEGIN
    IF NEW.`status` = 1 AND NEW.`taken_at` IS NOT NULL THEN
        SET NEW.`delay_minutes` = TIMESTAMPDIFF(
            MINUTE,
            TIMESTAMP(NEW.`plan_date`, NEW.`plan_time`),
            NEW.`taken_at`
        );
    ELSE
        SET NEW.`delay_minutes` = NULL;
    END IF;
END$$

DELIMITER ;
