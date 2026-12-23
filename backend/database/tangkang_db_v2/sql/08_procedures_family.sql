-- ============================================================================
-- 糖康智护（tangkang）· 08 亲友关系存储过程（核心版）
-- ----------------------------------------------------------------------------
-- 说明：支付、领券属于“积分/钱包/商城”可选业务模块，核心版不提供；
--       本文件仅保留与“连接亲友”页面直接相关的 sp_bind_family。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

DROP PROCEDURE IF EXISTS `sp_bind_family`;

DELIMITER $$

-- ----------------------------------------------------------------------------
-- 绑定亲友：按手机号查找对方，发起待确认关系（重复发起则重置为待确认）
-- ----------------------------------------------------------------------------
CREATE PROCEDURE `sp_bind_family`(
    IN  p_user_id        BIGINT UNSIGNED,
    IN  p_relative_phone VARCHAR(20),
    IN  p_relation       VARCHAR(20),
    OUT p_relation_id    BIGINT UNSIGNED
)
BEGIN
    DECLARE v_relative_id BIGINT UNSIGNED DEFAULT NULL;

    SELECT `id` INTO v_relative_id
      FROM `tk_user`
     WHERE `phone` = p_relative_phone
       AND `status` = 1
     LIMIT 1;

    IF v_relative_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '该手机号尚未注册糖康智护';
    END IF;
    IF v_relative_id = p_user_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '不能绑定自己为亲友';
    END IF;
    IF p_relation IS NULL OR TRIM(p_relation) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '亲友称谓不能为空';
    END IF;

    INSERT INTO `tk_family_relation`
        (`user_id`, `relative_user_id`, `relation`, `permission`, `status`, `invite_code`)
    VALUES
        (p_user_id, v_relative_id, p_relation, 7, 0,
         CONCAT('TK', SUBSTRING(REPLACE(UUID(), '-', ''), 1, 16)))
    ON DUPLICATE KEY UPDATE
        `relation` = VALUES(`relation`),
        `status` = 0,
        `id` = LAST_INSERT_ID(`id`);

    SET p_relation_id = LAST_INSERT_ID();
END$$

DELIMITER ;
