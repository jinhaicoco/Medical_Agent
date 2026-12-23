-- ============================================================================
-- 糖康智护（tangkang）· 91 可选：定时任务（Event Scheduler）
-- ----------------------------------------------------------------------------
-- 用途：
--   1. 每天 00:05 为所有在用用户生成服药任务；
--   2. 每天 00:20 将昨日未打卡任务标记为漏服；
--   3. 每周一 01:00 生成周报；每月 1 日 02:00 生成月报。
--
-- 启用事件调度器（需要 DBA 权限）：
--   SET GLOBAL event_scheduler = ON;
-- 查看事件：
--   SHOW EVENTS FROM tangkang;
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- 先删除同名事件，保证脚本可重复执行并更新定义
DROP EVENT IF EXISTS `ev_medication_log_daily`;
DROP EVENT IF EXISTS `ev_mark_missed_medication`;
DROP EVENT IF EXISTS `ev_weekly_report`;
DROP EVENT IF EXISTS `ev_monthly_report`;

DELIMITER $$

-- ----------------------------------------------------------------------------
-- 1. 每日生成服药任务
-- ----------------------------------------------------------------------------
CREATE EVENT IF NOT EXISTS `ev_medication_log_daily`
ON SCHEDULE EVERY 1 DAY
STARTS (TIMESTAMP(CURDATE() + INTERVAL 1 DAY, '00:05:00'))
ON COMPLETION PRESERVE
ENABLE
COMMENT '每日生成服药打卡任务'
DO
BEGIN
    DECLARE v_done INT DEFAULT 0;
    DECLARE v_uid  BIGINT UNSIGNED;
    DECLARE cur CURSOR FOR SELECT `id` FROM `tk_user` WHERE `status` = 1;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = 1;

    OPEN cur;
    read_loop: LOOP
        FETCH cur INTO v_uid;
        IF v_done = 1 THEN
            LEAVE read_loop;
        END IF;
        CALL `sp_generate_medication_logs`(v_uid, CURDATE());
    END LOOP;
    CLOSE cur;
END$$

-- ----------------------------------------------------------------------------
-- 2. 昨日未打卡自动记漏服
-- ----------------------------------------------------------------------------
CREATE EVENT IF NOT EXISTS `ev_mark_missed_medication`
ON SCHEDULE EVERY 1 DAY
STARTS (TIMESTAMP(CURDATE() + INTERVAL 1 DAY, '00:20:00'))
ON COMPLETION PRESERVE
ENABLE
COMMENT '将历史待服任务标记为漏服'
DO
    UPDATE `tk_medication_log`
       SET `status` = 2
     WHERE `status` = 0
       AND `plan_date` < CURDATE()$$

-- ----------------------------------------------------------------------------
-- 3. 每周一生成周报
-- ----------------------------------------------------------------------------
CREATE EVENT IF NOT EXISTS `ev_weekly_report`
ON SCHEDULE EVERY 1 WEEK
STARTS (TIMESTAMP(DATE_ADD(CURDATE(), INTERVAL (7 - WEEKDAY(CURDATE())) DAY), '01:00:00'))
ON COMPLETION PRESERVE
ENABLE
COMMENT '每周一生成上周健康周报'
DO
BEGIN
    DECLARE v_done INT DEFAULT 0;
    DECLARE v_uid  BIGINT UNSIGNED;
    DECLARE v_rid  BIGINT UNSIGNED;
    DECLARE cur CURSOR FOR SELECT `id` FROM `tk_user` WHERE `status` = 1;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = 1;

    OPEN cur;
    read_loop: LOOP
        FETCH cur INTO v_uid;
        IF v_done = 1 THEN
            LEAVE read_loop;
        END IF;
        CALL `sp_generate_health_report`(
            v_uid, 1, DATE_SUB(CURDATE(), INTERVAL 7 DAY), DATE_SUB(CURDATE(), INTERVAL 1 DAY), v_rid
        );
    END LOOP;
    CLOSE cur;
END$$

-- ----------------------------------------------------------------------------
-- 4. 每月 1 日生成上月月报
-- ----------------------------------------------------------------------------
CREATE EVENT IF NOT EXISTS `ev_monthly_report`
ON SCHEDULE EVERY 1 MONTH
STARTS (TIMESTAMP(DATE_ADD(LAST_DAY(CURDATE()), INTERVAL 1 DAY), '02:00:00'))
ON COMPLETION PRESERVE
ENABLE
COMMENT '每月1日生成上月健康月报'
DO
BEGIN
    DECLARE v_done  INT DEFAULT 0;
    DECLARE v_uid   BIGINT UNSIGNED;
    DECLARE v_rid   BIGINT UNSIGNED;
    DECLARE v_start DATE;
    DECLARE v_end   DATE;
    DECLARE cur CURSOR FOR SELECT `id` FROM `tk_user` WHERE `status` = 1;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = 1;

    SET v_end   = LAST_DAY(DATE_SUB(CURDATE(), INTERVAL 1 MONTH));
    SET v_start = DATE_FORMAT(v_end, '%Y-%m-01');

    OPEN cur;
    read_loop: LOOP
        FETCH cur INTO v_uid;
        IF v_done = 1 THEN
            LEAVE read_loop;
        END IF;
        CALL `sp_generate_health_report`(v_uid, 2, v_start, v_end, v_rid);
    END LOOP;
    CLOSE cur;
END$$

DELIMITER ;
