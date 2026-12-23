-- ============================================================================
-- 糖康智护（tangkang）· 01 用户与会员
-- ----------------------------------------------------------------------------
-- 环境：MySQL 8.0.16+ / InnoDB / utf8mb4
-- 说明：本文件创建数据库，并删除全部旧表（脚本可重复执行）
-- 警告：DROP 会清空数据，生产环境请改用增量迁移脚本
-- ============================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

CREATE DATABASE IF NOT EXISTS `tangkang`
    DEFAULT CHARACTER SET utf8mb4
    COLLATE utf8mb4_0900_ai_ci;

USE `tangkang`;

-- ----------------------------------------------------------------------------
-- 按依赖关系倒序清理（37 张表）
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `tk_feedback`;
DROP TABLE IF EXISTS `tk_operation_log`;
DROP TABLE IF EXISTS `tk_sys_dict`;
DROP TABLE IF EXISTS `tk_banner`;
DROP TABLE IF EXISTS `tk_checkin_log`;
DROP TABLE IF EXISTS `tk_ai_message`;
DROP TABLE IF EXISTS `tk_ai_session`;
DROP TABLE IF EXISTS `tk_ai_faq`;
DROP TABLE IF EXISTS `tk_health_tip`;
DROP TABLE IF EXISTS `tk_article_favorite`;
DROP TABLE IF EXISTS `tk_article`;
DROP TABLE IF EXISTS `tk_notification`;
DROP TABLE IF EXISTS `tk_family_relation`;
DROP TABLE IF EXISTS `tk_order_item`;
DROP TABLE IF EXISTS `tk_order`;
DROP TABLE IF EXISTS `tk_user_coupon`;
DROP TABLE IF EXISTS `tk_coupon_template`;
DROP TABLE IF EXISTS `tk_wallet_transaction`;
DROP TABLE IF EXISTS `tk_wallet`;
DROP TABLE IF EXISTS `tk_points_log`;
DROP TABLE IF EXISTS `tk_health_report`;
DROP TABLE IF EXISTS `tk_exercise_record`;
DROP TABLE IF EXISTS `tk_exercise`;
DROP TABLE IF EXISTS `tk_diet_record_item`;
DROP TABLE IF EXISTS `tk_diet_record`;
DROP TABLE IF EXISTS `tk_food`;
DROP TABLE IF EXISTS `tk_medication_log`;
DROP TABLE IF EXISTS `tk_medication_plan`;
DROP TABLE IF EXISTS `tk_medication`;
DROP TABLE IF EXISTS `tk_health_goal`;
DROP TABLE IF EXISTS `tk_glucose_daily_stat`;
DROP TABLE IF EXISTS `tk_glucose_record`;
DROP TABLE IF EXISTS `tk_user_device`;
DROP TABLE IF EXISTS `tk_user_setting`;
DROP TABLE IF EXISTS `tk_user_profile`;
DROP TABLE IF EXISTS `tk_user`;
DROP TABLE IF EXISTS `tk_member_level`;

-- ============================================================================
-- 1. 会员等级字典
-- ============================================================================
CREATE TABLE `tk_member_level` (
    `id`            TINYINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '等级ID',
    `level_code`    VARCHAR(20)      NOT NULL                COMMENT '等级编码：NORMAL/SILVER/GOLD/DIAMOND',
    `level_name`    VARCHAR(20)      NOT NULL                COMMENT '等级名称，如：普通会员',
    `min_growth`    INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '升级所需成长值',
    `discount_rate` DECIMAL(3,2)     NOT NULL DEFAULT 1.00   COMMENT '会员折扣率（1.00 表示无折扣）',
    `benefits`      VARCHAR(500)              DEFAULT NULL   COMMENT '会员权益说明',
    `icon_url`      VARCHAR(255)              DEFAULT NULL   COMMENT '等级图标',
    `sort_no`       TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '排序号',
    `created_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_level_code` (`level_code`),
    UNIQUE KEY `uk_min_growth` (`min_growth`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '会员等级字典';

-- ============================================================================
-- 2. 用户主表（糖友账号）
-- ============================================================================
CREATE TABLE `tk_user` (
    `id`              BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '用户ID',
    `username`        VARCHAR(50)      NOT NULL                COMMENT '登录名',
    `phone`           VARCHAR(20)      NOT NULL                COMMENT '手机号',
    `password_hash`   VARCHAR(100)     NOT NULL                COMMENT 'BCrypt 密码哈希',
    `nickname`        VARCHAR(50)      NOT NULL DEFAULT ''     COMMENT '昵称，如：糖友_8912',
    `avatar_url`      VARCHAR(255)              DEFAULT NULL   COMMENT '头像地址',
    `gender`          TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '性别：0未知 1男 2女',
    `birthday`        DATE                      DEFAULT NULL   COMMENT '出生日期',
    `member_level_id` TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '会员等级ID',
    `points`          INT              NOT NULL DEFAULT 0      COMMENT '可用积分',
    `growth_value`    INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '成长值',
    `status`          TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0禁用 1正常 2注销',
    `register_source` TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '注册来源：1手机号 2微信 3Apple',
    `last_login_at`   DATETIME                  DEFAULT NULL   COMMENT '最后登录时间',
    `last_login_ip`   VARCHAR(45)               DEFAULT NULL   COMMENT '最后登录IP（兼容IPv6）',
    `created_at`      DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '注册时间',
    `updated_at`      DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_user_username` (`username`),
    UNIQUE KEY `uk_user_phone` (`phone`),
    KEY `idx_user_member` (`member_level_id`),
    KEY `idx_user_status_created` (`status`, `created_at`),
    CONSTRAINT `fk_user_member` FOREIGN KEY (`member_level_id`)
        REFERENCES `tk_member_level` (`id`) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `ck_user_gender` CHECK (`gender` BETWEEN 0 AND 2),
    CONSTRAINT `ck_user_points` CHECK (`points` >= 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '用户（糖友）主表';

-- ============================================================================
-- 3. 用户健康档案（与账号 1:1）
-- ============================================================================
CREATE TABLE `tk_user_profile` (
    `user_id`                  BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `real_name`                VARCHAR(50)               DEFAULT NULL   COMMENT '真实姓名',
    `height_cm`                DECIMAL(5,1)              DEFAULT NULL   COMMENT '身高（cm）',
    `weight_kg`                DECIMAL(5,1)              DEFAULT NULL   COMMENT '体重（kg）',
    `bmi`                      DECIMAL(4,1) GENERATED ALWAYS AS (
                                   ROUND(`weight_kg` / NULLIF(POW(`height_cm` / 100, 2), 0), 1)
                               ) STORED                               COMMENT 'BMI（根据身高体重自动计算）',
    `diabetes_type`            TINYINT UNSIGNED NOT NULL DEFAULT 2      COMMENT '糖尿病类型：1型 2型 3妊娠 4前期 5其他',
    `diagnosed_at`             DATE                       DEFAULT NULL  COMMENT '确诊日期',
    `target_glucose_min`       DECIMAL(4,1)      NOT NULL DEFAULT 3.9  COMMENT '血糖控制下限（mmol/L）',
    `target_glucose_max`       DECIMAL(4,1)      NOT NULL DEFAULT 10.0 COMMENT '血糖控制上限（mmol/L）',
    `fasting_target_max`       DECIMAL(4,1)      NOT NULL DEFAULT 6.1  COMMENT '空腹目标上限（mmol/L）',
    `postprandial_target_max`  DECIMAL(4,1)      NOT NULL DEFAULT 7.8  COMMENT '餐后2小时目标上限（mmol/L）',
    `hospital`                 VARCHAR(100)              DEFAULT NULL   COMMENT '就诊医院',
    `doctor_name`              VARCHAR(50)               DEFAULT NULL   COMMENT '主治医生',
    `allergy_history`          VARCHAR(255)              DEFAULT NULL   COMMENT '过敏史',
    `medical_history`          VARCHAR(500)              DEFAULT NULL   COMMENT '既往病史',
    `created_at`               DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`               DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`user_id`),
    CONSTRAINT `fk_profile_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_profile_height` CHECK (`height_cm` IS NULL OR `height_cm` BETWEEN 50 AND 250),
    CONSTRAINT `ck_profile_weight` CHECK (`weight_kg` IS NULL OR `weight_kg` BETWEEN 10 AND 300),
    CONSTRAINT `ck_profile_target` CHECK (`target_glucose_min` < `target_glucose_max`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '用户健康档案';

-- ============================================================================
-- 4. 用户偏好设置（含“老年关怀”大字/极简模式）
-- ============================================================================
CREATE TABLE `tk_user_setting` (
    `user_id`            BIGINT UNSIGNED  NOT NULL COMMENT '用户ID',
    `big_font_mode`      TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '老年大字模式：0关 1开',
    `simple_mode`        TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '极简模式：0关 1开',
    `voice_broadcast`    TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '语音播报：0关 1开',
    `glucose_unit`       TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '血糖单位：1 mmol/L 2 mg/dL',
    `notify_glucose`     TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '血糖异常提醒：0关 1开',
    `notify_medication`  TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '用药提醒：0关 1开',
    `notify_report`      TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '报告生成提醒：0关 1开',
    `privacy_share`      TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '是否允许亲友查看：0否 1是',
    `theme_color`        VARCHAR(20)      NOT NULL DEFAULT '#38BDF8' COMMENT '主题色',
    `created_at`         DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`         DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`user_id`),
    CONSTRAINT `fk_setting_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '用户偏好设置';

-- ============================================================================
-- 5. 用户设备（我的设备：血糖仪、动态血糖仪、体脂秤等）
-- ============================================================================
CREATE TABLE `tk_user_device` (
    `id`           BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '设备绑定ID',
    `user_id`      BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `device_sn`    VARCHAR(64)      NOT NULL                COMMENT '设备序列号',
    `device_name`  VARCHAR(50)      NOT NULL                COMMENT '设备名称，如：三诺安稳+',
    `device_type`  TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '类型：1血糖仪 2动态血糖仪 3体脂秤 4血压计 5手环',
    `brand`        VARCHAR(50)               DEFAULT NULL   COMMENT '品牌',
    `model`        VARCHAR(50)               DEFAULT NULL   COMMENT '型号',
    `battery`      TINYINT UNSIGNED          DEFAULT NULL   COMMENT '电量百分比',
    `status`       TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：1正常 2离线 3已解绑',
    `bind_at`      DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '绑定时间',
    `unbind_at`    DATETIME                  DEFAULT NULL   COMMENT '解绑时间',
    `last_sync_at` DATETIME                  DEFAULT NULL   COMMENT '最后同步时间',
    `created_at`   DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`   DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_device_sn` (`device_sn`),
    KEY `idx_device_user_status` (`user_id`, `status`),
    CONSTRAINT `fk_device_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_device_type` CHECK (`device_type` BETWEEN 1 AND 5),
    CONSTRAINT `ck_device_status` CHECK (`status` BETWEEN 1 AND 3)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '用户绑定设备';

SET FOREIGN_KEY_CHECKS = 1;
