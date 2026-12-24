-- ############################################################################
-- # 糖康智护（tangkang）数据库 · 核心版全量单文件（与前端页面一一对应）
-- # 生成日期：2026-12-10
-- # 适用版本：MySQL 8.0.16+ / InnoDB / utf8mb4 / utf8mb4_0900_ai_ci
-- #
-- # 用法：
-- #   mysql -u root -p --default-character-set=utf8mb4 < tangkang_core_full.sql
-- # 或在 mysql 客户端中： SOURCE tangkang_core_full.sql;
-- #
-- # 核心版范围（27 张表）：
-- #   用户 5 + 血糖/用药 6 + 饮食/运动/报告 6 + 社交/内容/AI 10
-- # 不包含（见完整版 tangkang-db）：
-- #   积分/钱包/优惠券/订单 7 张、签到/操作日志/意见反馈 3 张
-- #
-- # 重要提示：
-- #   1. 第 01 部分会 DROP 全部相关表，仅用于开发/演示/比赛环境；
-- #   2. 若开启 binlog 且创建函数报 ERROR 1418，请先执行：
-- #        SET GLOBAL log_bin_trust_function_creators = 1;
-- #   3. 91 中的事件需 SET GLOBAL event_scheduler = ON; 才会真正调度；
-- #   4. 92 账号脚本需要 CREATE USER / GRANT 权限，已默认注释。
-- ############################################################################

-- ============================================================================
-- >>> 模块：01_schema_user.sql
-- ============================================================================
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

-- ============================================================================
-- >>> 模块：02_schema_glucose_med.sql
-- ============================================================================
-- ============================================================================
-- 糖康智护（tangkang）· 02 血糖与用药
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ============================================================================
-- 6. 血糖记录（首页“记录血糖”、血糖曲线、知识中心）
-- ============================================================================
CREATE TABLE `tk_glucose_record` (
    `id`            BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '记录ID',
    `user_id`       BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `measure_value` DECIMAL(4,1)     NOT NULL                COMMENT '血糖值（mmol/L）',
    `measure_type`  TINYINT UNSIGNED NOT NULL                COMMENT '测量类型：1空腹 2餐前 3餐后2h 4睡前 5凌晨 6随机',
    `meal_type`     TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '关联餐次：0无 1早餐 2午餐 3晚餐 4加餐',
    `measure_at`    DATETIME         NOT NULL                COMMENT '测量时间',
    `status`        TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '结果：0未判定 1偏低 2正常 3偏高 4严重偏高',
    `source`        TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '来源：1手动 2设备 3医院导入',
    `device_id`     BIGINT UNSIGNED           DEFAULT NULL   COMMENT '采集设备ID',
    `tags`          JSON                      DEFAULT NULL   COMMENT '标签数组，如 ["空腹","运动后"]',
    `remark`        VARCHAR(255)              DEFAULT NULL   COMMENT '备注',
    `is_deleted`    TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '软删除：0否 1是',
    `created_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    KEY `idx_glucose_user_time` (`user_id`, `measure_at`),
    KEY `idx_glucose_user_type_time` (`user_id`, `measure_type`, `measure_at`),
    KEY `idx_glucose_device` (`device_id`),
    CONSTRAINT `fk_glucose_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_glucose_device` FOREIGN KEY (`device_id`)
        REFERENCES `tk_user_device` (`id`) ON DELETE SET NULL,
    CONSTRAINT `ck_glucose_value` CHECK (`measure_value` BETWEEN 0.5 AND 40.0),
    CONSTRAINT `ck_glucose_type` CHECK (`measure_type` BETWEEN 1 AND 6),
    CONSTRAINT `ck_glucose_meal` CHECK (`meal_type` BETWEEN 0 AND 4),
    CONSTRAINT `ck_glucose_status` CHECK (`status` BETWEEN 0 AND 4),
    CONSTRAINT `ck_glucose_source` CHECK (`source` BETWEEN 1 AND 3)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '血糖测量记录';

-- ============================================================================
-- 7. 血糖日统计（由触发器自动维护，支撑“本周/本月/日历”图表）
-- ============================================================================
CREATE TABLE `tk_glucose_daily_stat` (
    `user_id`          BIGINT UNSIGNED NOT NULL                COMMENT '用户ID',
    `stat_date`        DATE            NOT NULL                COMMENT '统计日期',
    `record_count`     INT UNSIGNED    NOT NULL DEFAULT 0      COMMENT '记录次数',
    `avg_value`        DECIMAL(4,1)             DEFAULT NULL   COMMENT '平均血糖',
    `max_value`        DECIMAL(4,1)             DEFAULT NULL   COMMENT '最高血糖',
    `min_value`        DECIMAL(4,1)             DEFAULT NULL   COMMENT '最低血糖',
    `fasting_avg`      DECIMAL(4,1)             DEFAULT NULL   COMMENT '空腹平均血糖',
    `postprandial_avg` DECIMAL(4,1)             DEFAULT NULL   COMMENT '餐后平均血糖',
    `high_count`       INT UNSIGNED    NOT NULL DEFAULT 0      COMMENT '偏高/严重偏高次数',
    `low_count`        INT UNSIGNED    NOT NULL DEFAULT 0      COMMENT '偏低次数',
    `normal_count`     INT UNSIGNED    NOT NULL DEFAULT 0      COMMENT '正常次数',
    `normal_rate`      DECIMAL(5,2)             DEFAULT NULL   COMMENT '达标率（%）',
    `updated_at`       DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`user_id`, `stat_date`),
    KEY `idx_daily_date` (`stat_date`),
    CONSTRAINT `fk_daily_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '血糖日统计';

-- ============================================================================
-- 8. 健康目标（血糖、体重、步数、饮食热量、用药依从）
-- ============================================================================
CREATE TABLE `tk_health_goal` (
    `id`           BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '目标ID',
    `user_id`      BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `goal_type`    TINYINT UNSIGNED NOT NULL                COMMENT '类型：1血糖 2体重 3步数 4饮食热量 5用药依从',
    `target_value` DECIMAL(10,2)    NOT NULL                COMMENT '目标值',
    `unit`         VARCHAR(20)      NOT NULL DEFAULT ''     COMMENT '单位',
    `start_date`   DATE             NOT NULL                COMMENT '开始日期',
    `end_date`     DATE                      DEFAULT NULL   COMMENT '结束日期（NULL 表示长期）',
    `status`       TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0停用 1进行中 2已完成',
    `remark`       VARCHAR(255)              DEFAULT NULL   COMMENT '备注',
    `created_at`   DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`   DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    KEY `idx_goal_user_status` (`user_id`, `status`),
    CONSTRAINT `fk_goal_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_goal_type` CHECK (`goal_type` BETWEEN 1 AND 5),
    CONSTRAINT `ck_goal_date` CHECK (`end_date` IS NULL OR `end_date` >= `start_date`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '健康目标';

-- ============================================================================
-- 9. 用户用药（用药提醒）
-- ============================================================================
CREATE TABLE `tk_medication` (
    `id`             BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '用药ID',
    `user_id`        BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `drug_name`      VARCHAR(100)     NOT NULL                COMMENT '药品名称',
    `specification`  VARCHAR(50)               DEFAULT NULL   COMMENT '规格，如：0.5g×30片',
    `dosage`         DECIMAL(8,2)     NOT NULL                COMMENT '单次剂量',
    `dosage_unit`    VARCHAR(10)      NOT NULL DEFAULT 'mg'   COMMENT '剂量单位',
    `frequency`      TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '每日服药次数',
    `take_route`     TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '途径：1口服 2注射 3外用',
    `before_meal`    TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '与进餐关系：0不限 1餐前 2餐后 3随餐',
    `start_date`     DATE             NOT NULL                COMMENT '开始日期',
    `end_date`       DATE                      DEFAULT NULL   COMMENT '结束日期（NULL 表示长期）',
    `stock_qty`      INT                       DEFAULT NULL   COMMENT '剩余数量（片/支）',
    `remark`         VARCHAR(255)              DEFAULT NULL   COMMENT '备注',
    `status`         TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：1进行中 2已停药',
    `created_at`     DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`     DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    KEY `idx_med_user_status` (`user_id`, `status`),
    CONSTRAINT `fk_med_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_med_dosage` CHECK (`dosage` > 0),
    CONSTRAINT `ck_med_date` CHECK (`end_date` IS NULL OR `end_date` >= `start_date`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '用户用药方案';

-- ============================================================================
-- 10. 用药提醒计划（每天几点提醒）
-- ============================================================================
CREATE TABLE `tk_medication_plan` (
    `id`            BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '计划ID',
    `medication_id` BIGINT UNSIGNED  NOT NULL                COMMENT '用药ID',
    `user_id`       BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID（冗余，便于按用户查询）',
    `remind_time`   TIME             NOT NULL                COMMENT '提醒时间',
    `dosage`        DECIMAL(8,2)              DEFAULT NULL   COMMENT '本次剂量（NULL 表示沿用用药方案）',
    `repeat_days`   VARCHAR(20)      NOT NULL DEFAULT '1,2,3,4,5,6,7' COMMENT '重复星期，1=周一 … 7=周日',
    `status`        TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0停用 1启用',
    `created_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_plan_med_time` (`medication_id`, `remind_time`),
    KEY `idx_plan_user_status` (`user_id`, `status`),
    CONSTRAINT `fk_plan_med` FOREIGN KEY (`medication_id`)
        REFERENCES `tk_medication` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_plan_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_plan_status` CHECK (`status` IN (0, 1))
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '用药提醒计划';

-- ============================================================================
-- 11. 服药打卡记录
-- ============================================================================
CREATE TABLE `tk_medication_log` (
    `id`            BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '打卡ID',
    `user_id`       BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `plan_id`       BIGINT UNSIGNED  NOT NULL                COMMENT '提醒计划ID',
    `medication_id` BIGINT UNSIGNED  NOT NULL                COMMENT '用药ID（冗余，便于统计）',
    `plan_date`     DATE             NOT NULL                COMMENT '计划日期',
    `plan_time`     TIME             NOT NULL                COMMENT '计划时间',
    `status`        TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '状态：0待服 1已服 2漏服 3跳过',
    `taken_at`      DATETIME                  DEFAULT NULL   COMMENT '实际服药时间',
    `delay_minutes` SMALLINT                  DEFAULT NULL   COMMENT '延迟分钟数（负数表示提前）',
    `remark`        VARCHAR(255)              DEFAULT NULL   COMMENT '备注',
    `created_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_log_plan_date` (`plan_id`, `plan_date`),
    KEY `idx_log_user_date` (`user_id`, `plan_date`, `status`),
    KEY `idx_log_medication` (`medication_id`),
    CONSTRAINT `fk_log_plan` FOREIGN KEY (`plan_id`)
        REFERENCES `tk_medication_plan` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_log_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_log_status` CHECK (`status` BETWEEN 0 AND 3)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '服药打卡记录';

-- ============================================================================
-- >>> 模块：03_schema_diet_exercise_report.sql
-- ============================================================================
-- ============================================================================
-- 糖康智护（tangkang）· 03 饮食、运动与健康报告
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ============================================================================
-- 12. 食物营养库（饮食分析的换算基础）
-- ============================================================================
CREATE TABLE `tk_food` (
    `id`             BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '食物ID',
    `food_name`      VARCHAR(100)     NOT NULL                COMMENT '食物名称',
    `alias`          VARCHAR(100)              DEFAULT NULL   COMMENT '别名/俗称',
    `category`       VARCHAR(30)      NOT NULL                COMMENT '分类：主食/蔬菜/水果/肉蛋/奶豆/坚果/饮品/零食',
    `gi`             TINYINT UNSIGNED          DEFAULT NULL   COMMENT '血糖生成指数 GI（葡萄糖=100）',
    `gl`             DECIMAL(5,1)              DEFAULT NULL   COMMENT '血糖负荷 GL（每100g）',
    `calorie`        DECIMAL(6,1)     NOT NULL DEFAULT 0      COMMENT '热量（kcal/100g）',
    `carbohydrate`   DECIMAL(6,1)     NOT NULL DEFAULT 0      COMMENT '碳水化合物（g/100g）',
    `protein`        DECIMAL(6,1)     NOT NULL DEFAULT 0      COMMENT '蛋白质（g/100g）',
    `fat`            DECIMAL(6,1)     NOT NULL DEFAULT 0      COMMENT '脂肪（g/100g）',
    `fiber`          DECIMAL(6,1)     NOT NULL DEFAULT 0      COMMENT '膳食纤维（g/100g）',
    `sodium`         DECIMAL(8,1)     NOT NULL DEFAULT 0      COMMENT '钠（mg/100g）',
    `default_weight` DECIMAL(7,1)     NOT NULL DEFAULT 100    COMMENT '默认份量（g）',
    `image_url`      VARCHAR(255)              DEFAULT NULL   COMMENT '图片地址',
    `is_common`      TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '是否常用：0否 1是',
    `status`         TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0下架 1上架',
    `created_at`     DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`     DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    KEY `idx_food_category` (`category`),
    KEY `idx_food_name` (`food_name`),
    KEY `idx_food_gi` (`gi`),
    CONSTRAINT `ck_food_calorie` CHECK (`calorie` >= 0),
    CONSTRAINT `ck_food_weight` CHECK (`default_weight` > 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '食物营养库';

-- ============================================================================
-- 13. 饮食记录（一次早餐/午餐/晚餐/加餐）
-- ============================================================================
CREATE TABLE `tk_diet_record` (
    `id`             BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '饮食记录ID',
    `user_id`        BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `meal_type`      TINYINT UNSIGNED NOT NULL                COMMENT '餐次：1早餐 2午餐 3晚餐 4加餐',
    `eat_at`         DATETIME         NOT NULL                COMMENT '进餐时间',
    `total_calorie`  DECIMAL(8,1)     NOT NULL DEFAULT 0      COMMENT '总热量（kcal，明细汇总）',
    `total_carb`     DECIMAL(8,1)     NOT NULL DEFAULT 0      COMMENT '总碳水（g）',
    `total_protein`  DECIMAL(8,1)     NOT NULL DEFAULT 0      COMMENT '总蛋白质（g）',
    `total_fat`      DECIMAL(8,1)     NOT NULL DEFAULT 0      COMMENT '总脂肪（g）',
    `photo_url`      VARCHAR(255)              DEFAULT NULL   COMMENT '餐食照片',
    `remark`         VARCHAR(255)              DEFAULT NULL   COMMENT '备注',
    `created_at`     DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`     DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    KEY `idx_diet_user_time` (`user_id`, `eat_at`),
    KEY `idx_diet_user_meal` (`user_id`, `meal_type`, `eat_at`),
    CONSTRAINT `fk_diet_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_diet_meal` CHECK (`meal_type` BETWEEN 1 AND 4)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '饮食记录主表';

-- ============================================================================
-- 14. 饮食明细（食物快照，避免食物库调价/改营养后历史失真）
-- ============================================================================
CREATE TABLE `tk_diet_record_item` (
    `id`           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '明细ID',
    `record_id`    BIGINT UNSIGNED NOT NULL                COMMENT '饮食记录ID',
    `food_id`      BIGINT UNSIGNED          DEFAULT NULL   COMMENT '食物ID',
    `food_name`    VARCHAR(100)    NOT NULL                COMMENT '食物名称快照',
    `weight_g`     DECIMAL(7,1)    NOT NULL                COMMENT '食用重量（g）',
    `calorie`      DECIMAL(7,1)    NOT NULL DEFAULT 0      COMMENT '热量快照（kcal）',
    `carbohydrate` DECIMAL(7,1)    NOT NULL DEFAULT 0      COMMENT '碳水快照（g）',
    `protein`      DECIMAL(7,1)    NOT NULL DEFAULT 0      COMMENT '蛋白质快照（g）',
    `fat`          DECIMAL(7,1)    NOT NULL DEFAULT 0      COMMENT '脂肪快照（g）',
    `gi`           TINYINT UNSIGNED         DEFAULT NULL   COMMENT 'GI 快照',
    `created_at`   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_item_record` (`record_id`),
    KEY `idx_item_food` (`food_id`),
    CONSTRAINT `fk_item_record` FOREIGN KEY (`record_id`)
        REFERENCES `tk_diet_record` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_item_food` FOREIGN KEY (`food_id`)
        REFERENCES `tk_food` (`id`) ON DELETE SET NULL,
    CONSTRAINT `ck_item_weight` CHECK (`weight_g` > 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '饮食记录明细';

-- ============================================================================
-- 15. 运动项目库（MET 代谢当量）
-- ============================================================================
CREATE TABLE `tk_exercise` (
    `id`            BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '运动ID',
    `exercise_name` VARCHAR(50)      NOT NULL                COMMENT '运动名称',
    `category`      VARCHAR(30)      NOT NULL                COMMENT '分类：有氧/力量/柔韧/日常',
    `met`           DECIMAL(4,1)     NOT NULL                COMMENT '代谢当量 MET',
    `icon_url`      VARCHAR(255)              DEFAULT NULL   COMMENT '图标',
    `description`   VARCHAR(255)              DEFAULT NULL   COMMENT '动作要点/说明',
    `status`        TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0下架 1上架',
    `created_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    KEY `idx_exercise_category` (`category`),
    CONSTRAINT `ck_exercise_met` CHECK (`met` > 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '运动项目库';

-- ============================================================================
-- 16. 运动记录（消耗热量由 MET×体重×时长 自动计算）
-- ============================================================================
CREATE TABLE `tk_exercise_record` (
    `id`            BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '运动记录ID',
    `user_id`       BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `exercise_id`   BIGINT UNSIGNED           DEFAULT NULL   COMMENT '运动项目ID',
    `exercise_name` VARCHAR(50)      NOT NULL                COMMENT '运动名称快照',
    `start_at`      DATETIME         NOT NULL                COMMENT '开始时间',
    `duration_min`  SMALLINT UNSIGNED NOT NULL               COMMENT '时长（分钟）',
    `intensity`     TINYINT UNSIGNED NOT NULL DEFAULT 2      COMMENT '强度：1低 2中 3高',
    `met`           DECIMAL(4,1)     NOT NULL                COMMENT 'MET 快照',
    `weight_kg`     DECIMAL(5,1)     NOT NULL                COMMENT '体重快照（kg）',
    `calorie`       DECIMAL(8,1) GENERATED ALWAYS AS (
                        ROUND(`met` * `weight_kg` * `duration_min` / 60, 1)
                    ) STORED                               COMMENT '消耗热量（kcal，自动计算）',
    `steps`         INT UNSIGNED              DEFAULT NULL   COMMENT '步数',
    `distance_km`   DECIMAL(6,2)              DEFAULT NULL   COMMENT '距离（km）',
    `remark`        VARCHAR(255)              DEFAULT NULL   COMMENT '备注',
    `created_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    KEY `idx_exrecord_user_time` (`user_id`, `start_at`),
    KEY `idx_exrecord_exercise` (`exercise_id`),
    CONSTRAINT `fk_exrecord_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_exrecord_exercise` FOREIGN KEY (`exercise_id`)
        REFERENCES `tk_exercise` (`id`) ON DELETE SET NULL,
    CONSTRAINT `ck_exrecord_duration` CHECK (`duration_min` BETWEEN 1 AND 1440),
    CONSTRAINT `ck_exrecord_intensity` CHECK (`intensity` BETWEEN 1 AND 3)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '运动记录';

-- ============================================================================
-- 17. 健康报告（周报/月报，由存储过程生成）
-- ============================================================================
CREATE TABLE `tk_health_report` (
    `id`                     BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '报告ID',
    `user_id`                BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `report_type`            TINYINT UNSIGNED NOT NULL                COMMENT '类型：1周报 2月报',
    `period_start`           DATE             NOT NULL                COMMENT '统计开始日期',
    `period_end`             DATE             NOT NULL                COMMENT '统计结束日期',
    `glucose_avg`            DECIMAL(4,1)              DEFAULT NULL   COMMENT '平均血糖',
    `glucose_max`            DECIMAL(4,1)              DEFAULT NULL   COMMENT '最高血糖',
    `glucose_min`            DECIMAL(4,1)              DEFAULT NULL   COMMENT '最低血糖',
    `fasting_avg`            DECIMAL(4,1)              DEFAULT NULL   COMMENT '空腹平均',
    `postprandial_avg`       DECIMAL(4,1)              DEFAULT NULL   COMMENT '餐后平均',
    `normal_rate`            DECIMAL(5,2)              DEFAULT NULL   COMMENT '血糖达标率（%）',
    `high_count`             INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '偏高次数',
    `low_count`              INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '偏低次数',
    `record_count`           INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '血糖记录总次数',
    `record_days`            INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '有记录的天数',
    `medication_adherence`   DECIMAL(5,2)              DEFAULT NULL   COMMENT '用药依从率（%）',
    `diet_avg_calorie`       DECIMAL(8,1)              DEFAULT NULL   COMMENT '日均摄入热量（kcal）',
    `exercise_total_min`     INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '运动总时长（分钟）',
    `exercise_total_calorie` DECIMAL(8,1)              DEFAULT NULL   COMMENT '运动总消耗（kcal）',
    `health_score`           TINYINT UNSIGNED          DEFAULT NULL   COMMENT '健康评分（0-100）',
    `suggestion`             TEXT                      DEFAULT NULL   COMMENT '健康建议',
    `detail`                 JSON                      DEFAULT NULL   COMMENT '明细指标（便于前端图表）',
    `generated_at`           DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '生成时间',
    `status`                 TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：1已生成 2已读',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_report_period` (`user_id`, `report_type`, `period_start`),
    KEY `idx_report_user_time` (`user_id`, `period_end`),
    CONSTRAINT `fk_report_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_report_type` CHECK (`report_type` IN (1, 2)),
    CONSTRAINT `ck_report_period` CHECK (`period_end` >= `period_start`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '健康报告';

-- ============================================================================
-- >>> 模块：05_schema_content_social.sql
-- ============================================================================
-- ============================================================================
-- 糖康智护（tangkang）· 05 亲友、消息、内容与 AI 助手
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ============================================================================
-- 25. 亲友关系（“我的-连接亲友”、老年关怀）
-- ============================================================================
CREATE TABLE `tk_family_relation` (
    `id`               BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '关系ID',
    `user_id`          BIGINT UNSIGNED  NOT NULL                COMMENT '被关注人（长辈）ID',
    `relative_user_id` BIGINT UNSIGNED  NOT NULL                COMMENT '亲友（子女）ID',
    `relation`         VARCHAR(20)      NOT NULL                COMMENT '称谓：女儿/儿子/配偶/其他',
    `permission`       TINYINT UNSIGNED NOT NULL DEFAULT 7      COMMENT '权限位：1血糖 2用药 4报告（可组合）',
    `status`           TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '状态：0待确认 1已绑定 2已解除',
    `invite_code`      VARCHAR(20)               DEFAULT NULL   COMMENT '邀请码',
    `created_at`       DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '发起时间',
    `accepted_at`      DATETIME                  DEFAULT NULL   COMMENT '确认时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_family_pair` (`user_id`, `relative_user_id`),
    UNIQUE KEY `uk_family_invite` (`invite_code`),
    KEY `idx_family_relative` (`relative_user_id`, `status`),
    CONSTRAINT `fk_family_elder` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_family_relative` FOREIGN KEY (`relative_user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_family_self` CHECK (`user_id` <> `relative_user_id`),
    CONSTRAINT `ck_family_status` CHECK (`status` BETWEEN 0 AND 2)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '亲友关注关系';

-- ============================================================================
-- 26. 消息中心（血糖预警、用药提醒、报告通知等）
-- ============================================================================
CREATE TABLE `tk_notification` (
    `id`          BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '消息ID',
    `user_id`     BIGINT UNSIGNED  NOT NULL                COMMENT '接收用户ID',
    `notify_type` TINYINT UNSIGNED NOT NULL                COMMENT '类型：1血糖预警 2用药提醒 3报告 4系统 5亲友 6订单 7积分',
    `title`       VARCHAR(100)     NOT NULL                COMMENT '标题',
    `content`     VARCHAR(500)     NOT NULL                COMMENT '内容',
    `level`       TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '级别：1普通 2重要 3紧急',
    `biz_type`    TINYINT UNSIGNED          DEFAULT NULL   COMMENT '关联业务类型',
    `biz_id`      BIGINT UNSIGNED           DEFAULT NULL   COMMENT '关联业务ID',
    `is_read`     TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '是否已读：0否 1是',
    `read_at`     DATETIME                  DEFAULT NULL   COMMENT '阅读时间',
    `created_at`  DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_notify_user_read` (`user_id`, `is_read`, `created_at`),
    KEY `idx_notify_biz` (`biz_type`, `biz_id`),
    CONSTRAINT `fk_notify_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_notify_level` CHECK (`level` BETWEEN 1 AND 3)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '消息中心';

-- ============================================================================
-- 27. 科普文章 / 知识中心
-- ============================================================================
CREATE TABLE `tk_article` (
    `id`             BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '文章ID',
    `title`          VARCHAR(150)     NOT NULL                COMMENT '标题',
    `category`       VARCHAR(30)      NOT NULL                COMMENT '分类：血糖监测/饮食/运动/用药/急救/老年关怀',
    `cover_url`      VARCHAR(255)              DEFAULT NULL   COMMENT '封面图',
    `summary`        VARCHAR(500)              DEFAULT NULL   COMMENT '摘要',
    `content`        MEDIUMTEXT                DEFAULT NULL   COMMENT '正文（支持 Markdown/HTML）',
    `author`         VARCHAR(50)               DEFAULT NULL   COMMENT '作者',
    `tags`           VARCHAR(255)              DEFAULT NULL   COMMENT '标签，逗号分隔',
    `view_count`     INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '阅读量',
    `like_count`     INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '点赞量',
    `favorite_count` INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '收藏量',
    `status`         TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0草稿 1已发布 2下架',
    `published_at`   DATETIME                  DEFAULT NULL   COMMENT '发布时间',
    `created_at`     DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`     DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    KEY `idx_article_category` (`category`, `status`),
    KEY `idx_article_published` (`status`, `published_at`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '科普文章';

-- ============================================================================
-- 28. 收藏（“我的-我的收藏”，支持文章/视频/食谱）
-- ============================================================================
CREATE TABLE `tk_article_favorite` (
    `id`          BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '收藏ID',
    `user_id`     BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `target_type` TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '目标类型：1文章 2视频 3食谱',
    `target_id`   BIGINT UNSIGNED  NOT NULL                COMMENT '目标ID',
    `created_at`  DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '收藏时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_favorite` (`user_id`, `target_type`, `target_id`),
    KEY `idx_favorite_target` (`target_type`, `target_id`),
    CONSTRAINT `fk_fav_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_fav_type` CHECK (`target_type` BETWEEN 1 AND 3)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '收藏记录';

-- ============================================================================
-- 29. 每日健康贴士（首页“今日健康贴士”）
-- ============================================================================
CREATE TABLE `tk_health_tip` (
    `id`          BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '贴士ID',
    `tip_content` VARCHAR(500)     NOT NULL                COMMENT '贴士内容',
    `category`    VARCHAR(30)      NOT NULL DEFAULT '日常' COMMENT '分类',
    `tip_date`    DATE                      DEFAULT NULL   COMMENT '指定日期（NULL 表示随机轮播）',
    `weight`      INT UNSIGNED     NOT NULL DEFAULT 1      COMMENT '权重（越大越容易被选中）',
    `status`      TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0停用 1启用',
    `created_at`  DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_tip_date_status` (`tip_date`, `status`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '每日健康贴士';

-- ============================================================================
-- 30. AI 助手常见问题（首页推荐问法）
-- ============================================================================
CREATE TABLE `tk_ai_faq` (
    `id`         BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT 'FAQ ID',
    `question`   VARCHAR(200)     NOT NULL                COMMENT '推荐问题',
    `answer`     TEXT                      DEFAULT NULL   COMMENT '标准答案',
    `category`   VARCHAR(30)      NOT NULL DEFAULT '通用' COMMENT '分类',
    `hot_score`  INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '热度',
    `status`     TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0停用 1启用',
    `created_at` DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_faq_status_hot` (`status`, `hot_score`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = 'AI 助手常见问题';

-- ============================================================================
-- 31. AI 会话（“糖宝AI智能助手”）
-- ============================================================================
CREATE TABLE `tk_ai_session` (
    `id`              BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '会话ID',
    `user_id`         BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `session_title`   VARCHAR(100)     NOT NULL DEFAULT '新对话' COMMENT '会话标题',
    `scene`           TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '场景：1首页助手 2血糖解读 3饮食建议 4用药咨询',
    `message_count`   INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '消息条数',
    `last_message_at` DATETIME                  DEFAULT NULL   COMMENT '最后消息时间',
    `created_at`      DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_ai_session_user` (`user_id`, `last_message_at`),
    CONSTRAINT `fk_ai_session_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_ai_scene` CHECK (`scene` BETWEEN 1 AND 4)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = 'AI 会话';

-- ============================================================================
-- 32. AI 消息
-- ============================================================================
CREATE TABLE `tk_ai_message` (
    `id`          BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '消息ID',
    `session_id`  BIGINT UNSIGNED  NOT NULL                COMMENT '会话ID',
    `user_id`     BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `role`        TINYINT UNSIGNED NOT NULL                COMMENT '角色：1用户 2助手',
    `content`     TEXT             NOT NULL                COMMENT '消息内容',
    `ref_type`    TINYINT UNSIGNED          DEFAULT NULL   COMMENT '引用类型：1血糖记录 2饮食记录 3报告',
    `ref_id`      BIGINT UNSIGNED           DEFAULT NULL   COMMENT '引用业务ID',
    `feedback`    TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '反馈：0无 1有用 2无用',
    `token_count` INT UNSIGNED              DEFAULT NULL   COMMENT 'Token 消耗',
    `created_at`  DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '发送时间',
    PRIMARY KEY (`id`),
    KEY `idx_ai_msg_session` (`session_id`, `id`),
    KEY `idx_ai_msg_user` (`user_id`, `created_at`),
    CONSTRAINT `fk_ai_msg_session` FOREIGN KEY (`session_id`)
        REFERENCES `tk_ai_session` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_ai_msg_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_ai_role` CHECK (`role` IN (1, 2)),
    CONSTRAINT `ck_ai_feedback` CHECK (`feedback` BETWEEN 0 AND 2)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = 'AI 消息';

-- 说明：签到记录 tk_checkin_log 属于“积分任务”，前端当前未使用，
--       已整理到可选模块；如后续需要签到/积分功能，可从完整版 tangkang-db 引入。

-- ============================================================================
-- 34. 广告位（“我的-广告位”、首页 Banner）
-- ============================================================================
CREATE TABLE `tk_banner` (
    `id`         BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '广告ID',
    `position`   TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '位置：1首页 2我的 3启动页',
    `title`      VARCHAR(100)     NOT NULL                COMMENT '标题',
    `image_url`  VARCHAR(255)     NOT NULL                COMMENT '图片地址',
    `link_type`  TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '跳转类型：1无 2文章 3商品 4活动页',
    `link_value` VARCHAR(255)              DEFAULT NULL   COMMENT '跳转目标',
    `sort_no`    TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '排序',
    `status`     TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0下架 1上架',
    `start_at`   DATETIME                  DEFAULT NULL   COMMENT '生效开始',
    `end_at`     DATETIME                  DEFAULT NULL   COMMENT '生效结束',
    `created_at` DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_banner_position` (`position`, `status`, `sort_no`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '广告位';

-- ============================================================================
-- 35. 系统字典（前端下拉框、状态文案统一维护）
-- ============================================================================
CREATE TABLE `tk_sys_dict` (
    `id`         BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '字典ID',
    `dict_type`  VARCHAR(50)      NOT NULL                COMMENT '字典类型，如：measure_type',
    `dict_key`   VARCHAR(50)      NOT NULL                COMMENT '字典键',
    `dict_value` VARCHAR(100)     NOT NULL                COMMENT '字典值',
    `sort_no`    INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '排序',
    `remark`     VARCHAR(255)              DEFAULT NULL   COMMENT '备注',
    `status`     TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0停用 1启用',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_dict_type_key` (`dict_type`, `dict_key`),
    KEY `idx_dict_type` (`dict_type`, `status`, `sort_no`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '系统字典';

-- 说明：操作日志 tk_operation_log、意见反馈 tk_feedback 属于后台运营功能，
--       前端当前未使用，已整理到可选模块；如需要审计/反馈功能可从完整版引入。

-- ============================================================================
-- >>> 模块：06_functions.sql
-- ============================================================================
-- ============================================================================
-- 糖康智护（tangkang）· 06 自定义函数
-- ----------------------------------------------------------------------------
-- 说明：函数用于统一“血糖判定 / BMI 分级 / 年龄 / 健康评分”等业务口径，
--       避免 Java 与 SQL 两套规则不一致。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

DROP FUNCTION IF EXISTS `fn_glucose_status`;
DROP FUNCTION IF EXISTS `fn_bmi_level`;
DROP FUNCTION IF EXISTS `fn_age`;
DROP FUNCTION IF EXISTS `fn_health_score`;
DROP FUNCTION IF EXISTS `fn_calorie_burn`;

DELIMITER $$

-- ----------------------------------------------------------------------------
-- 血糖状态判定
--   入参：血糖值、测量类型、空腹上限、餐后上限
--   返回：0未判定 1偏低 2正常 3偏高 4严重偏高
--   规则：<3.9 偏低；>13.9 严重偏高；空腹/餐前/凌晨用空腹上限，其余用餐后上限
-- ----------------------------------------------------------------------------
CREATE FUNCTION `fn_glucose_status`(
    p_value        DECIMAL(4,1),
    p_measure_type TINYINT,
    p_fasting_max  DECIMAL(4,1),
    p_post_max     DECIMAL(4,1)
) RETURNS TINYINT
    DETERMINISTIC
    NO SQL
BEGIN
    DECLARE v_max DECIMAL(4,1);

    IF p_value IS NULL THEN
        RETURN 0;
    END IF;
    IF p_value < 3.9 THEN
        RETURN 1;
    END IF;
    IF p_value > 13.9 THEN
        RETURN 4;
    END IF;

    SET v_max = IF(p_measure_type IN (1, 2, 5),
                   COALESCE(p_fasting_max, 6.1),
                   COALESCE(p_post_max, 7.8));

    IF p_value > v_max THEN
        RETURN 3;
    END IF;
    RETURN 2;
END$$

-- ----------------------------------------------------------------------------
-- BMI 分级（中国成人标准）
-- ----------------------------------------------------------------------------
CREATE FUNCTION `fn_bmi_level`(p_bmi DECIMAL(4,1)) RETURNS VARCHAR(10)
    DETERMINISTIC
    NO SQL
BEGIN
    IF p_bmi IS NULL THEN
        RETURN NULL;
    ELSEIF p_bmi < 18.5 THEN
        RETURN '偏瘦';
    ELSEIF p_bmi < 24.0 THEN
        RETURN '正常';
    ELSEIF p_bmi < 28.0 THEN
        RETURN '超重';
    ELSE
        RETURN '肥胖';
    END IF;
END$$

-- ----------------------------------------------------------------------------
-- 根据生日计算周岁
-- ----------------------------------------------------------------------------
CREATE FUNCTION `fn_age`(p_birthday DATE) RETURNS TINYINT
    NOT DETERMINISTIC
    NO SQL
BEGIN
    IF p_birthday IS NULL THEN
        RETURN NULL;
    END IF;
    RETURN TIMESTAMPDIFF(YEAR, p_birthday, CURDATE());
END$$

-- ----------------------------------------------------------------------------
-- 健康评分：血糖达标率 60% + 用药依从性 25% + 运动达标 15%
-- ----------------------------------------------------------------------------
CREATE FUNCTION `fn_health_score`(
    p_normal_rate  DECIMAL(5,2),
    p_adherence    DECIMAL(5,2),
    p_exercise_min INT
) RETURNS TINYINT
    DETERMINISTIC
    NO SQL
BEGIN
    DECLARE v_score DECIMAL(6,2);

    SET v_score = 60 * LEAST(GREATEST(COALESCE(p_normal_rate, 0), 0), 100) / 100
                + 25 * LEAST(GREATEST(COALESCE(p_adherence, 0), 0), 100) / 100
                + 15 * LEAST(GREATEST(COALESCE(p_exercise_min, 0), 0) / 150, 1);

    RETURN ROUND(v_score);
END$$

-- ----------------------------------------------------------------------------
-- 运动热量估算：MET × 体重(kg) × 时长(h)
-- ----------------------------------------------------------------------------
CREATE FUNCTION `fn_calorie_burn`(
    p_met      DECIMAL(4,1),
    p_weight   DECIMAL(5,1),
    p_minutes  INT
) RETURNS DECIMAL(8,1)
    DETERMINISTIC
    NO SQL
BEGIN
    IF p_met IS NULL OR p_weight IS NULL OR p_minutes IS NULL THEN
        RETURN NULL;
    END IF;
    RETURN ROUND(p_met * p_weight * p_minutes / 60, 1);
END$$

DELIMITER ;

-- ============================================================================
-- >>> 模块：07_procedures_health.sql
-- ============================================================================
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

-- ============================================================================
-- >>> 模块：08_procedures_family.sql
-- ============================================================================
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

-- ============================================================================
-- >>> 模块：09_triggers.sql
-- ============================================================================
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

-- ============================================================================
-- >>> 模块：10_views.sql
-- ============================================================================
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
-- 13. 今日健康贴士（优先取指定日期，其次轮播）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `v_today_tip` AS
SELECT
    t.`id`,
    t.`tip_content`,
    t.`category`
FROM `tk_health_tip` t
WHERE t.`status` = 1
  AND (t.`tip_date` IS NULL OR t.`tip_date` = CURDATE())
ORDER BY (t.`tip_date` IS NULL) ASC, t.`weight` DESC, t.`id` DESC;

-- 说明：订单详情 v_order_detail 属于“商城/订单”可选业务模块，核心版不提供。

-- ============================================================================
-- >>> 模块：11_seed_base.sql
-- ============================================================================
-- ============================================================================
-- 糖康智护（tangkang）· 11 基础演示数据
-- ----------------------------------------------------------------------------
-- 账号：糖友_8912 / 13800008912（演示主账号）
--       糖友_1024 / 13900001024（演示亲友账号）
-- 密码哈希为示例值，正式环境请用后端 BCryptPasswordEncoder 重新生成。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ----------------------------------------------------------------------------
-- 会员等级
-- ----------------------------------------------------------------------------
INSERT INTO `tk_member_level`
    (`id`, `level_code`, `level_name`, `min_growth`, `discount_rate`, `benefits`, `icon_url`, `sort_no`)
VALUES
    (1, 'NORMAL',  '普通会员', 0,     1.00, '基础健康记录、每日贴士、AI 问答', NULL, 1),
    (2, 'SILVER',  '银卡会员', 1000,  0.98, '血糖趋势分析、周报生成、专属客服', NULL, 2),
    (3, 'GOLD',    '金卡会员', 5000,  0.95, '月报解读、设备折扣、亲友关怀', NULL, 3),
    (4, 'DIAMOND', '钻石会员', 10000, 0.90, '专家咨询、优先问诊、全年健康档案', NULL, 4);

-- ----------------------------------------------------------------------------
-- 用户（插入后由触发器自动初始化档案、设置）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_user`
    (`id`, `username`, `phone`, `password_hash`, `nickname`, `gender`, `birthday`,
     `member_level_id`, `points`, `growth_value`, `status`, `register_source`, `created_at`)
VALUES
    (1, 'tk_8912', '13800008912', '$2a$10$N9qo8uLOickgx2ZMRZoMyeIjZAgcfl7p92ldGxad68LJZdL17lhWy',
     '糖友_8912', 2, '1968-05-12', 2, 320, 1250, 1, 1, DATE_SUB(NOW(), INTERVAL 120 DAY)),
    (2, 'tk_1024', '13900001024', '$2a$10$N9qo8uLOickgx2ZMRZoMyeIjZAgcfl7p92ldGxad68LJZdL17lhWy',
     '糖友_1024', 2, '1992-08-03', 1, 80, 80, 1, 1, DATE_SUB(NOW(), INTERVAL 60 DAY));

-- 健康档案（触发器已建默认行，这里更新为真实数据）
UPDATE `tk_user_profile`
SET `real_name` = '王秀兰',
    `height_cm` = 162.0,
    `weight_kg` = 65.0,
    `diabetes_type` = 2,
    `diagnosed_at` = '2018-06-01',
    `target_glucose_min` = 3.9,
    `target_glucose_max` = 10.0,
    `fasting_target_max` = 6.1,
    `postprandial_target_max` = 7.8,
    `hospital` = '市第一人民医院',
    `doctor_name` = '李医生',
    `allergy_history` = '青霉素过敏',
    `medical_history` = '高血压（2015年确诊），规律服用降压药'
WHERE `user_id` = 1;

UPDATE `tk_user_profile`
SET `real_name` = '王小雨',
    `height_cm` = 165.0,
    `weight_kg` = 55.0,
    `diabetes_type` = 4,
    `target_glucose_min` = 3.9,
    `target_glucose_max` = 10.0,
    `fasting_target_max` = 6.1,
    `postprandial_target_max` = 7.8
WHERE `user_id` = 2;

-- 偏好设置：演示账号开启老年关怀
UPDATE `tk_user_setting`
SET `big_font_mode` = 1, `voice_broadcast` = 1, `simple_mode` = 0
WHERE `user_id` = 1;

-- 钱包属于“积分/钱包/商城”可选业务模块，核心版不初始化。

-- ----------------------------------------------------------------------------
-- 设备（我的设备）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_user_device`
    (`id`, `user_id`, `device_sn`, `device_name`, `device_type`, `brand`, `model`,
     `battery`, `status`, `last_sync_at`)
VALUES
    (1, 1, 'SN20261130001', '三诺安稳+血糖仪', 1, '三诺', '安稳+', 86, 1, NOW());

-- ----------------------------------------------------------------------------
-- 系统字典（前端下拉框统一数据源）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_sys_dict` (`dict_type`, `dict_key`, `dict_value`, `sort_no`) VALUES
    ('measure_type', '1', '空腹', 1),
    ('measure_type', '2', '餐前', 2),
    ('measure_type', '3', '餐后2小时', 3),
    ('measure_type', '4', '睡前', 4),
    ('measure_type', '5', '凌晨', 5),
    ('measure_type', '6', '随机', 6),
    ('meal_type', '0', '无', 0),
    ('meal_type', '1', '早餐', 1),
    ('meal_type', '2', '午餐', 2),
    ('meal_type', '3', '晚餐', 3),
    ('meal_type', '4', '加餐', 4),
    ('diabetes_type', '1', '1型糖尿病', 1),
    ('diabetes_type', '2', '2型糖尿病', 2),
    ('diabetes_type', '3', '妊娠糖尿病', 3),
    ('diabetes_type', '4', '糖尿病前期', 4),
    ('diabetes_type', '5', '其他类型', 5),
    ('take_route', '1', '口服', 1),
    ('take_route', '2', '注射', 2),
    ('take_route', '3', '外用', 3),
    ('before_meal', '0', '不限', 0),
    ('before_meal', '1', '餐前', 1),
    ('before_meal', '2', '餐后', 2),
    ('before_meal', '3', '随餐', 3),
    ('exercise_category', '有氧', '有氧运动', 1),
    ('exercise_category', '力量', '力量训练', 2),
    ('exercise_category', '柔韧', '柔韧训练', 3),
    ('exercise_category', '日常', '日常活动', 4),
    ('article_category', '血糖监测', '血糖监测', 1),
    ('article_category', '饮食', '饮食营养', 2),
    ('article_category', '运动', '运动康复', 3),
    ('article_category', '用药', '安全用药', 4),
    ('article_category', '急救', '急救知识', 5),
    ('article_category', '老年关怀', '老年关怀', 6),
    ('notify_type', '1', '血糖预警', 1),
    ('notify_type', '2', '用药提醒', 2),
    ('notify_type', '3', '健康报告', 3),
    ('notify_type', '4', '系统公告', 4),
    ('notify_type', '5', '亲友关怀', 5),
    ('order_status', '0', '待支付', 0),
    ('order_status', '1', '已支付', 1),
    ('order_status', '2', '已完成', 2),
    ('order_status', '3', '已取消', 3),
    ('order_status', '4', '退款中', 4),
    ('order_status', '5', '已退款', 5),
    ('goal_type', '1', '血糖', 1),
    ('goal_type', '2', '体重', 2),
    ('goal_type', '3', '步数', 3),
    ('goal_type', '4', '饮食热量', 4),
    ('goal_type', '5', '用药依从', 5);

-- ----------------------------------------------------------------------------
-- 广告位
-- ----------------------------------------------------------------------------
INSERT INTO `tk_banner` (`position`, `title`, `image_url`, `link_type`, `link_value`, `sort_no`, `status`) VALUES
    (1, '科学控糖 从每天一次记录开始', '/static/banner/glucose.png', 2, '/article/1', 1, 1),
    (2, '糖尿病关爱月：血糖仪套装立减20元', '/static/banner/device.png', 3, '/mall/device/1', 1, 1);

-- ----------------------------------------------------------------------------
-- 科普文章（知识中心）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_article`
    (`id`, `title`, `category`, `summary`, `content`, `author`, `tags`, `view_count`, `like_count`, `favorite_count`, `status`, `published_at`)
VALUES
    (1, '糖尿病患者如何科学监测血糖',
     '血糖监测',
     '不同时间点的血糖代表不同含义，掌握“空腹+餐后”组合监测，才能看清血糖全貌。',
     '空腹血糖反映基础胰岛素分泌能力，餐后2小时血糖反映进食后的血糖调节能力。建议每周选择2至3天，监测空腹和餐后2小时血糖，并记录饮食、运动、用药情况。血糖不稳定或调整治疗方案期间，应增加监测频次。所有记录应连续保存，复诊时提供给医生参考。\n\n温馨提示：本文为演示资料，内容仅供科普参考，具体诊疗请遵医嘱。',
     '糖康智护科普组（演示资料）', '血糖,监测,空腹,餐后', 1286, 96, 41, 1, '2026-11-01 09:00:00'),
    (2, '控糖饮食的“手掌法则”',
     '饮食',
     '不用精确称重，用一只手掌就能估算每餐的主食、蛋白质和蔬菜份量。',
     '主食约一拳头大小，优先选择糙米、燕麦、荞麦等低GI主食；蛋白质约一掌心大小，可选鱼、鸡胸肉、豆腐；蔬菜约两手捧起的量，绿叶菜占一半；油脂控制在一拇指以内。进餐顺序建议先吃蔬菜，再吃蛋白质，最后吃主食，有助于平缓餐后血糖。\n\n温馨提示：本文为演示资料，内容仅供科普参考，具体诊疗请遵医嘱。',
     '糖康智护科普组（演示资料）', '饮食,手掌法则,低GI', 986, 75, 33, 1, '2026-11-05 10:30:00'),
    (3, '餐后散步15分钟，血糖更平稳',
     '运动',
     '餐后适度活动可提高肌肉对葡萄糖的利用，降低餐后血糖峰值。',
     '建议餐后30分钟开始散步，每次15至30分钟，以微微出汗、能正常交谈为宜。避免空腹或注射胰岛素后立即剧烈运动，防止低血糖。运动时随身携带糖果和手机，出现心慌、出汗、手抖时立即停止并补充糖分。\n\n温馨提示：本文为演示资料，内容仅供科普参考，具体诊疗请遵医嘱。',
     '糖康智护科普组（演示资料）', '运动,餐后散步,低血糖', 764, 61, 22, 1, '2026-11-10 08:00:00'),
    (4, '二甲双胍怎么吃才更安全',
     '用药',
     '二甲双胍常见胃肠道反应，随餐服用、从小剂量开始可明显减轻不适。',
     '普通片建议餐中或餐后服用，缓释片通常每日一次、晚餐时服用。用药期间定期检查肾功能，做造影检查前需遵医嘱暂停。不要自行加量或停药，出现持续恶心、腹泻、乏力等情况及时联系医生。\n\n温馨提示：本文为演示资料，内容仅供科普参考，具体诊疗请遵医嘱。',
     '糖康智护科普组（演示资料）', '用药,二甲双胍,胃肠道', 1520, 132, 58, 1, '2026-11-15 14:20:00'),
    (5, '低血糖的识别与急救',
     '急救',
     '血糖低于3.9 mmol/L即为低血糖，严重时可危及生命，识别早期信号非常关键。',
     '常见症状包括心慌、出汗、手抖、饥饿感、头晕、视物模糊。意识清醒时立即进食15克快速升糖食物，如果汁150毫升、方糖3至4块或糖果若干，15分钟后复测血糖。若仍低于3.9 mmol/L，再次补充。意识不清时禁止喂食，应立即拨打120并静脉推注葡萄糖。\n\n温馨提示：本文为演示资料，内容仅供科普参考，具体诊疗请遵医嘱。',
     '糖康智护科普组（演示资料）', '低血糖,急救,15克法则', 2103, 188, 90, 1, '2026-11-20 16:00:00'),
    (6, '老年糖友的居家照护要点',
     '老年关怀',
     '老年患者低血糖感知能力下降，照护者应重点关注用药、饮食和足部护理。',
     '为老人设置大字模式和语音提醒，药品分装到每日药盒；家中常备血糖仪和含糖食品；每周检查双足皮肤有无破损、水疱和颜色改变；泡脚水温不超过37摄氏度，时间不超过15分钟；定期陪同复诊，携带完整血糖记录。\n\n温馨提示：本文为演示资料，内容仅供科普参考，具体诊疗请遵医嘱。',
     '糖康智护科普组（演示资料）', '老年,照护,足部护理', 642, 47, 19, 1, '2026-11-25 09:30:00');

-- ----------------------------------------------------------------------------
-- 每日健康贴士
-- ----------------------------------------------------------------------------
INSERT INTO `tk_health_tip` (`tip_content`, `category`, `weight`, `status`) VALUES
    ('随身携带含糖食品（如果汁、糖果），以备低血糖时使用。', '急救', 10, 1),
    ('每天同一时间测量空腹血糖，数据更有可比性。', '血糖监测', 9, 1),
    ('餐后2小时血糖从吃第一口饭开始计时。', '血糖监测', 9, 1),
    ('用药后不要空腹运动，避免低血糖发生。', '运动', 8, 1),
    ('每周至少完成150分钟中等强度有氧运动。', '运动', 8, 1),
    ('泡脚水温不超过37℃，时间不超过15分钟。', '老年关怀', 7, 1),
    ('每天检查足部皮肤，预防糖尿病足。', '老年关怀', 7, 1),
    ('主食粗细搭配，进餐顺序建议先菜后肉再主食。', '饮食', 8, 1),
    ('血糖试纸注意避光防潮，开封后3个月内用完。', '血糖监测', 6, 1),
    ('戒烟限酒、规律作息，有助于血糖长期稳定。', '日常', 6, 1);

-- ----------------------------------------------------------------------------
-- AI 助手推荐问题（与首页截图一致）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_ai_faq` (`question`, `answer`, `category`, `hot_score`, `status`) VALUES
    ('血糖偏高怎么办？',
     '先确认测量是否规范：洗手擦干、试纸在有效期内、采血部位无污染。若餐后2小时血糖在7.8至11.1 mmol/L之间，可先回顾本餐主食量和进餐顺序，餐后散步15至30分钟，并在下一餐前复测。若空腹血糖持续高于7.0 mmol/L，或随机血糖超过13.9 mmol/L，建议尽快复诊，由医生评估是否需要调整用药。出现口渴、多尿、乏力加重时应及时就医。',
     '血糖', 100, 1),
    ('糖尿病适合吃什么？',
     '优先选择低GI、高纤维食物：燕麦、糙米、荞麦、绿叶蔬菜、豆制品、鱼虾和鸡胸肉。水果可选苹果、梨、柚子、蓝莓，放在两餐之间少量食用。主食每餐约一拳头，蛋白质约一掌心，蔬菜约两手捧。少喝含糖饮料，少吃白粥、蛋糕、油炸食品。具体份量需结合身高体重、活动量和血糖情况个体化调整。',
     '饮食', 95, 1),
    ('最佳运动时间？',
     '一般建议在餐后30分钟至1小时开始运动，每次15至30分钟，每周累计至少150分钟中等强度有氧运动，如快走、骑车、太极拳。避免空腹运动和降糖药作用高峰时段剧烈运动。运动前后监测血糖，随身携带糖果。老年糖友建议有人陪同，选择平整场地，穿合脚的运动鞋。',
     '运动', 90, 1);

-- ============================================================================
-- >>> 模块：12_seed_food_exercise.sql
-- ============================================================================
-- ============================================================================
-- 糖康智护（tangkang）· 12 食物库、运动库与用药方案
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ----------------------------------------------------------------------------
-- 食物营养库（每 100g）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_food`
    (`id`, `food_name`, `alias`, `category`, `gi`, `gl`, `calorie`,
     `carbohydrate`, `protein`, `fat`, `fiber`, `sodium`, `default_weight`, `is_common`)
VALUES
    (1,  '米饭',     '白米饭', '主食', 83, 21.9, 116, 25.9, 2.6, 0.3, 0.3, 2.5, 150, 1),
    (2,  '馒头',     NULL,     '主食', 88, 41.4, 223, 47.0, 7.0, 1.1, 1.3, 165, 100, 1),
    (3,  '燕麦粥',   NULL,     '主食', 55, 6.1,  68,  11.1, 2.4, 1.4, 1.7, 3,   250, 1),
    (4,  '全麦面包', NULL,     '主食', 69, 30.0, 246, 43.5, 9.0, 3.4, 6.0, 400, 60, 1),
    (5,  '鸡蛋',     '水煮蛋', '肉蛋', NULL, 0,   144, 1.5, 13.3, 9.5, 0,   131, 50, 1),
    (6,  '牛奶',     '纯牛奶', '奶豆', 27, 1.4,  54,  5.0, 3.0, 3.2, 0,   37, 250, 1),
    (7,  '无糖豆浆', NULL,     '奶豆', 34, 0.5,  31,  1.2, 3.0, 1.6, 0.5, 3,  250, 1),
    (8,  '西兰花',   NULL,     '蔬菜', 15, 1.1,  34,  4.3, 4.1, 0.6, 2.6, 33, 200, 1),
    (9,  '菠菜',     NULL,     '蔬菜', 15, 0.6,  28,  4.5, 2.6, 0.3, 2.2, 85, 150, 1),
    (10, '黄瓜',     NULL,     '蔬菜', 15, 0.5,  15,  2.9, 0.8, 0.2, 0.5, 5,  150, 1),
    (11, '番茄',     '西红柿', '蔬菜', 30, 1.2,  20,  4.0, 0.9, 0.2, 0.5, 5,  150, 1),
    (12, '苹果',     NULL,     '水果', 36, 4.9,  53,  13.7, 0.4, 0.2, 2.4, 1.6, 150, 1),
    (13, '香蕉',     NULL,     '水果', 52, 11.4, 93,  22.0, 1.4, 0.2, 1.2, 0.8, 100, 1),
    (14, '橙子',     NULL,     '水果', 43, 4.8,  47,  11.1, 0.8, 0.2, 0.6, 1.2, 150, 1),
    (15, '蓝莓',     NULL,     '水果', 53, 7.0,  57,  14.5, 0.7, 0.3, 2.4, 1,   80, 1),
    (16, '瘦猪肉',   NULL,     '肉蛋', NULL, 0,   143, 1.5, 20.3, 6.2, 0,  57, 80, 1),
    (17, '鸡胸肉',   NULL,     '肉蛋', NULL, 0,   133, 0,   24.6, 3.4, 0,  45, 100, 1),
    (18, '三文鱼',   NULL,     '肉蛋', NULL, 0,   208, 0,   20.4, 13.4, 0, 63, 100, 1),
    (19, '豆腐',     '北豆腐', '奶豆', 22, 0.8,  82,  3.8, 8.1, 3.7, 0.4, 7,  100, 1),
    (20, '红薯',     '地瓜',   '主食', 77, 15.3, 86,  20.1, 1.6, 0.2, 3.0, 55, 150, 1),
    (21, '玉米',     '甜玉米', '主食', 55, 12.2, 112, 22.8, 4.0, 1.2, 2.9, 1,  150, 1),
    (22, '荞麦面',   NULL,     '主食', 59, 42.5, 340, 70.2, 11.3, 2.3, 6.5, 20, 100, 1),
    (23, '酸奶',     '无糖酸奶', '奶豆', 48, 4.9, 72,  9.3, 2.5, 2.7, 0,  39, 150, 1),
    (24, '坚果',     '混合坚果', '坚果', 15, 3.0, 578, 20.0, 21.0, 50.0, 12.0, 5, 25, 1),
    (25, '可乐',     NULL,     '饮品', 63, 6.7,  43,  10.6, 0, 0, 0, 11, 330, 0),
    (26, '蛋糕',     NULL,     '零食', 87, 48.0, 347, 55.0, 6.0, 12.0, 0.5, 300, 80, 0),
    (27, '白粥',     NULL,     '主食', 88, 8.4,  46,  9.9, 1.1, 0.2, 0.1, 2,  250, 1),
    (28, '包子',     '肉包',   '主食', 70, 33.0, 227, 47.0, 7.0, 3.0, 1.0, 400, 100, 1),
    (29, '饺子',     '水饺',   '主食', 60, 28.0, 240, 46.0, 9.0, 5.0, 1.5, 500, 150, 1),
    (30, '绿豆',     NULL,     '主食', 27, 16.0, 316, 62.0, 21.6, 0.8, 6.4, 3, 50, 0);

-- ----------------------------------------------------------------------------
-- 运动项目库
-- ----------------------------------------------------------------------------
INSERT INTO `tk_exercise` (`id`, `exercise_name`, `category`, `met`, `description`) VALUES
    (1,  '快走',     '有氧', 4.3,  '抬头挺胸，步幅适中，微微出汗'),
    (2,  '慢跑',     '有氧', 7.0,  '落地轻缓，保持能交谈的节奏'),
    (3,  '骑自行车', '有氧', 6.8,  '座椅高度适中，避免膝关节过伸'),
    (4,  '游泳',     '有氧', 8.0,  '下水前充分热身，注意防滑'),
    (5,  '太极拳',   '柔韧', 3.0,  '动作缓慢连贯，配合呼吸'),
    (6,  '广场舞',   '有氧', 4.5,  '选择平整场地，穿缓震运动鞋'),
    (7,  '瑜伽',     '柔韧', 2.5,  '量力而行，避免过度拉伸'),
    (8,  '跳绳',     '有氧', 11.0, '膝关节不适者不建议'),
    (9,  '健身操',   '有氧', 6.0,  '跟随节奏，注意补水'),
    (10, '力量训练', '力量', 5.0,  '从小重量开始，动作规范'),
    (11, '爬楼梯',   '有氧', 8.8,  '扶好扶手，下楼梯注意膝盖'),
    (12, '乒乓球',   '有氧', 4.0,  '注意手腕和肩部放松'),
    (13, '羽毛球',   '有氧', 5.5,  '运动前活动踝关节和肩关节'),
    (14, '家务',     '日常', 3.0,  '扫地、拖地等轻体力活动'),
    (15, '拉伸',     '柔韧', 2.3,  '每个动作保持20至30秒');

-- ----------------------------------------------------------------------------
-- 用药方案
-- ----------------------------------------------------------------------------
INSERT INTO `tk_medication`
    (`id`, `user_id`, `drug_name`, `specification`, `dosage`, `dosage_unit`, `frequency`,
     `take_route`, `before_meal`, `start_date`, `end_date`, `stock_qty`, `remark`, `status`)
VALUES
    (1, 1, '二甲双胍缓释片', '0.5g×30片', 0.5, 'g', 2, 1, 2,
     DATE_SUB(CURDATE(), INTERVAL 365 DAY), NULL, 60, '晚餐后服用，避免空腹', 1),
    (2, 1, '阿卡波糖片', '50mg×30片', 50, 'mg', 3, 1, 1,
     DATE_SUB(CURDATE(), INTERVAL 180 DAY), NULL, 90, '随第一口主食嚼服', 1);

-- ----------------------------------------------------------------------------
-- 用药提醒计划（1=周一 … 7=周日）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_medication_plan`
    (`id`, `medication_id`, `user_id`, `remind_time`, `dosage`, `repeat_days`, `status`)
VALUES
    (1, 1, 1, '08:00:00', 0.5, '1,2,3,4,5,6,7', 1),
    (2, 1, 1, '20:00:00', 0.5, '1,2,3,4,5,6,7', 1),
    (3, 2, 1, '07:30:00', 50,  '1,2,3,4,5,6,7', 1),
    (4, 2, 1, '12:30:00', 50,  '1,2,3,4,5,6,7', 1),
    (5, 2, 1, '18:30:00', 50,  '1,2,3,4,5,6,7', 1);

-- ============================================================================
-- >>> 模块：13_seed_health_records.sql
-- ============================================================================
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

-- ============================================================================
-- >>> 模块：14_seed_social_ai.sql
-- ============================================================================
-- ============================================================================
-- 糖康智护（tangkang）· 14 亲友、消息、AI 与收藏演示数据（核心版）
-- ----------------------------------------------------------------------------
-- 说明：积分/钱包/优惠券/订单/签到/审计/反馈属于可选业务模块，
--       其演示数据不在核心版中初始化。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ----------------------------------------------------------------------------
-- 1. 亲友关系（糖友_1024 是 糖友_8912 的女儿）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_family_relation`
    (`id`, `user_id`, `relative_user_id`, `relation`, `permission`, `status`, `invite_code`, `accepted_at`)
VALUES
    (1, 1, 2, '女儿', 7, 1, 'TK2026FAM', DATE_SUB(NOW(), INTERVAL 20 DAY));

-- ----------------------------------------------------------------------------
-- 2. 消息中心（血糖预警由触发器自动生成，这里补充系统与报告消息）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_notification`
    (`user_id`, `notify_type`, `title`, `content`, `level`, `biz_type`, `biz_id`, `is_read`, `created_at`)
VALUES
    (1, 3, '本周健康报告已生成',
     '您的本周血糖达标率、用药依从性和运动情况已汇总，点击查看完整报告。',
     1, 3, NULL, 0, DATE_SUB(NOW(), INTERVAL 1 HOUR)),
    (1, 4, '糖康智护 2.0 上线',
     '新增糖宝AI智能助手、老年关怀大字模式，欢迎体验。',
     1, 4, NULL, 1, DATE_SUB(NOW(), INTERVAL 5 DAY));

-- ----------------------------------------------------------------------------
-- 3. AI 会话与消息（糖宝）
-- ----------------------------------------------------------------------------
INSERT INTO `tk_ai_session`
    (`id`, `user_id`, `session_title`, `scene`, `message_count`, `last_message_at`, `created_at`)
VALUES
    (1, 1, '血糖偏高怎么办', 1, 4, DATE_SUB(NOW(), INTERVAL 20 MINUTE), DATE_SUB(NOW(), INTERVAL 30 MINUTE));

INSERT INTO `tk_ai_message`
    (`id`, `session_id`, `user_id`, `role`, `content`, `feedback`, `created_at`)
VALUES
    (1, 1, 1, 1, '血糖偏高怎么办？', 0, DATE_SUB(NOW(), INTERVAL 30 MINUTE)),
    (2, 1, 1, 2,
     '先确认测量是否规范。若餐后2小时血糖在7.8至11.1 mmol/L之间，可先回顾本餐主食量，餐后散步15至30分钟，并在下一餐前复测。若空腹血糖持续高于7.0 mmol/L，或随机血糖超过13.9 mmol/L，建议尽快复诊。',
     1, DATE_SUB(NOW(), INTERVAL 29 MINUTE)),
    (3, 1, 1, 1, '今天午餐后9.6，需要去医院吗？', 0, DATE_SUB(NOW(), INTERVAL 25 MINUTE)),
    (4, 1, 1, 2,
     '餐后2小时9.6 mmol/L属于轻度偏高，不必立即急诊。建议今晚清淡饮食、餐后散步，睡前复测一次。如果连续3天餐后血糖都超过11.1 mmol/L，或出现口渴、多尿、乏力明显加重，请尽快到内分泌科复诊。',
     0, DATE_SUB(NOW(), INTERVAL 20 MINUTE));

-- ----------------------------------------------------------------------------
-- 4. 我的收藏
-- ----------------------------------------------------------------------------
INSERT INTO `tk_article_favorite` (`user_id`, `target_type`, `target_id`, `created_at`) VALUES
    (1, 1, 1, DATE_SUB(NOW(), INTERVAL 4 DAY)),
    (1, 1, 5, DATE_SUB(NOW(), INTERVAL 2 DAY));

-- ============================================================================
-- >>> 模块：15_demo_queries.sql
-- ============================================================================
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

-- ############################################################################
-- # 以下为可选增强，按需保留或删除
-- ############################################################################
-- ============================================================================
-- >>> 可选模块：90_optional_fulltext.sql
-- ============================================================================
-- ============================================================================
-- 糖康智护（tangkang）· 90 可选：中文全文检索
-- ----------------------------------------------------------------------------
-- 依赖 MySQL 8.0 内置 ngram 分词器（默认已安装）。
-- 若学校/比赛环境使用 MariaDB，请删除 WITH PARSER ngram 或跳过本文件。
-- 注意：
--   1. ADD FULLTEXT 不支持 IF NOT EXISTS，本文件只应执行一次；
--      重复执行会报 Duplicate key name 'ft_article_ngram'，可忽略。
--   2. ngram 按二元分词，“低血糖”会被拆成“低血”“血糖”，
--      因此建议用 BOOLEAN MODE 短语检索并配合相关度排序。
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

ALTER TABLE `tk_article`
    ADD FULLTEXT KEY `ft_article_ngram` (`title`, `summary`, `content`) WITH PARSER ngram;

-- 示例：短语检索“低血糖”，按相关度排序
SELECT `id`, `title`, `category`,
       ROUND(MATCH(`title`, `summary`, `content`) AGAINST ('"低血糖"' IN BOOLEAN MODE), 2) AS `score`
FROM `tk_article`
WHERE MATCH(`title`, `summary`, `content`) AGAINST ('"低血糖"' IN BOOLEAN MODE)
ORDER BY `score` DESC, `view_count` DESC;

-- ============================================================================
-- >>> 可选模块：91_optional_events.sql
-- ============================================================================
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

-- ============================================================================
-- >>> 可选模块：92_optional_account.sql（需要管理员权限，默认注释）
-- ============================================================================
/*
-- ============================================================================
-- 糖康智护（tangkang）· 92 可选：数据库账号与最小权限
-- ----------------------------------------------------------------------------
-- 生产环境原则：
--   1. 应用账号只授予业务所需的 DML + EXECUTE，不授予 DDL；
--   2. 报表/数据分析使用只读账号；
--   3. 密码通过环境变量或密钥管理系统注入，不写入代码仓库。
-- ============================================================================

-- 应用账号（按实际主机限制，例如 '10.0.0.%'）
CREATE USER IF NOT EXISTS 'tk_app'@'%' IDENTIFIED BY 'ChangeMe_App_2026!';
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE
    ON `tangkang`.* TO 'tk_app'@'%';

-- 只读报表账号
CREATE USER IF NOT EXISTS 'tk_readonly'@'%' IDENTIFIED BY 'ChangeMe_Read_2026!';
GRANT SELECT ON `tangkang`.* TO 'tk_readonly'@'%';

FLUSH PRIVILEGES;

*/
-- 核心版脚本执行结束

-- 扩充科普文章（知识库整理）
INSERT INTO `tk_article`
    (`id`, `title`, `category`, `summary`, `content`, `author`, `tags`, `view_count`, `like_count`, `favorite_count`, `status`, `published_at`)
VALUES
    (7, '血糖多少算糖尿病？诊断标准与常见症状', '血糖监测', '空腹血糖≥7.0 mmol/L、餐后2小时血糖≥11.1 mmol/L 是重要诊断切点，单次异常需结合复查与症状判断。', '空腹血糖（FPG）的糖尿病诊断切点为≥7.0 mmol/L，6.1～6.9 mmol/L 属于空腹血糖受损；口服葡萄糖耐量试验（OGTT）2小时血糖诊断切点为≥11.1 mmol/L，7.8～11.0 mmol/L 属于糖耐量异常。\n\n有典型“三多一少”症状（多饮、多尿、多食、体重下降）者，单次随机血糖≥11.1 mmol/L、空腹血糖≥7.0 mmol/L 或 OGTT 2小时血糖≥11.1 mmol/L 即可达到诊断标准；没有典型症状者通常需要另一天复查确认。\n\n糖化血红蛋白会受贫血、溶血等因素影响，具体诊断和分型应由医生结合检查结果综合判断。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '中华医学会糖尿病学分会《中国糖尿病防治指南（2024年版）》', '血糖,诊断标准,空腹血糖,餐后血糖', 0, 0, 0, 1, '2026-12-01 09:00:00'),
    (8, '认识糖尿病的不同类型', '基础知识', '糖尿病分为1型、2型、妊娠期及其他特殊类型，起病年龄和症状特点可以提供分型线索。', '糖尿病常见类型包括1型糖尿病、2型糖尿病、妊娠期糖尿病及其他特殊类型糖尿病。\n\n儿童或青少年起病（小于25岁）、起病较急、多饮多尿和体重下降明显、容易发生酮症者，要优先排查1型糖尿病；成人起病且超重或肥胖者，早期症状可能较隐匿，常在体检或餐后血糖升高时发现。\n\n准确分型需要结合胰岛功能、自身抗体、家族史等检查，由专科医生综合判断，不宜自行对号入座。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '中华医学会糖尿病学分会《中国糖尿病防治指南（2024年版）》', '糖尿病,分型,1型糖尿病,2型糖尿病', 0, 0, 0, 1, '2026-12-02 09:00:00'),
    (9, '控糖饮食核心原则：主食、蔬果和蛋白质怎么吃', '饮食', '控糖饮食先控制总能量，再做到主食粗细搭配、餐餐有蔬菜、蛋白质适量、油盐有上限。', '控糖饮食的核心是控制总能量并保持营养均衡：碳水化合物约占每日总能量45%～60%，优先选择全谷物、杂豆和低GI主食；蛋白质占15%～20%，可选鱼、禽、蛋、奶、豆制品；脂肪占20%～35%，烹调油每天不超过25克，盐不超过5克。\n\n建议餐餐有蔬菜，每天蔬菜约500克，深色蔬菜占一半；水果可选苹果、梨、樱桃等低GI水果，每天约200克；少吃精制糖、油炸食品和加工肉类。\n\n定时定量进餐，主食粗细搭配，进餐顺序可先吃蔬菜、再吃蛋白质、最后吃主食。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '中华医学会糖尿病学分会《中国糖尿病医学营养治疗指南（2022年版）》', '饮食,主食,蔬菜,蛋白质,控盐', 0, 0, 0, 1, '2026-12-03 09:00:00'),
    (10, '不同地区糖友的饮食调整建议', '饮食', '保留家乡饮食习惯的同时，通过替换主食、减少油盐糖和调整烹饪方式，让地域饮食更适合控糖。', '不同地区的糖友可以保留家乡饮食习惯，但要做低盐、低油、低糖的小调整。\n\n东北地区可用玉米、藜麦、油豆角等低GI食材，炖菜少放盐、少勾芡；西北地区可选择莜麦、苦荞、山药，减少油泼辣子和腌菜盐分；华北地区适合青稞、燕麦、菌菇、海带，少做酱爆和红烧。\n\n华东地区可选糙米、赤小豆、莼菜，清蒸煲汤少放糖油；华中地区可选荞麦、莲藕，减少重油辣椒；西南地区可用藜麦、魔芋、苦瓜，少做麻辣香锅；华南地区可选红米、芡实、西洋菜，老火汤撇去浮油，增加杂粮饭比例。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '中华医学会糖尿病学分会《中国糖尿病医学营养治疗指南（2022年版）》', '饮食,地域饮食,低GI,烹饪', 0, 0, 0, 1, '2026-12-04 09:00:00'),
    (11, '1型糖尿病运动建议：有氧、混合运动与日常活动', '运动', '1型糖友运动前要评估低血糖和酮症风险，运动中监测血糖并随身携带快速升糖食物。', '1型糖尿病运动前应先评估低血糖风险：近24～48小时内有中度或持续低血糖史时不宜运动；血糖超过16.7 mmol/L且尿酮阳性时，应先处理酮症再考虑运动。\n\n有氧运动如慢跑、游泳、骑车、健身操，可从每周4～5次、每次30分钟左右开始；混合运动如篮球、足球、武术每周3～4次，运动前胰岛素剂量和碳水补充需按医嘱调整。\n\n运动时每15～20分钟监测一次血糖，随身携带糖果等快速升糖食物，避免在胰岛素作用高峰时段运动。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '中华医学会糖尿病学分会《中国1型糖尿病诊治指南》', '运动,1型糖尿病,有氧运动,低血糖', 0, 0, 0, 1, '2026-12-05 09:00:00'),
    (12, '2型糖尿病运动好处与安全原则', '运动', '规律有氧结合力量训练有助于控糖和减重，但要避开低血糖、高血糖急症和足部破损等风险时段。', '规律运动可帮助2型糖友降低糖化血红蛋白约0.5%～0.7%，提高胰岛素敏感性，并有助于减重、改善血脂和血压。\n\n适合的运动包括快走、游泳、太极拳、八段锦、广场舞、乒乓球，以及每周2～3次的哑铃或阻力带力量训练。建议餐后1～2小时开始运动，每周累计至少150分钟中等强度运动。\n\n运动前血糖低于5.6 mmol/L应先补充碳水化合物；血糖高于16.7 mmol/L或尿酮阳性时暂不运动。出现头晕、心悸、视物模糊应立即停止；足部有溃疡时避免负重运动。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '中华医学会糖尿病学分会《中国糖尿病防治指南（2024年版）》', '运动,2型糖尿病,力量训练,安全', 0, 0, 0, 1, '2026-12-06 09:00:00'),
    (13, '常用降糖药物分类速览', '用药', '从双胍类到胰岛素，不同降糖药在机制、低血糖风险和心肾获益上各有特点，需由医生个体化选择。', '常用降糖药物包括双胍类（二甲双胍）、磺脲类、格列奈类、噻唑烷二酮类、α-糖苷酶抑制剂、DPP-4抑制剂、SGLT2抑制剂、GLP-1受体激动剂及胰岛素等。\n\n不同药物在降糖机制、低血糖风险、体重影响、心肾获益和不良反应方面各有不同。例如二甲双胍价格较低、单用较少发生低血糖，但胃肠道反应和肾功能限制需关注；磺脲类和格列奈类有低血糖风险；SGLT2抑制剂和GLP-1受体激动剂对体重及心血管可能有额外获益。\n\n具体用哪种药、用多大剂量，必须由医生根据血糖、肝肾功能、并发症和经济情况决定，不要自行换药、加量或停药。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '糖康智护科普组（知识库整理）', '用药,降糖药,二甲双胍,胰岛素', 0, 0, 0, 1, '2026-12-07 09:00:00'),
    (14, '糖尿病常见并发症的早期信号', '并发症', '肾病、视网膜病变、神经病变、糖尿病足和心血管疾病都有可留意的早期表现，定期筛查很重要。', '糖尿病并发症早期信号可能不明显，需要留意这些变化：\n\n• 糖尿病肾病：尿中泡沫增多、夜尿频繁、下肢或眼睑水肿；\n• 视网膜病变：视力模糊、眼前黑点或漂浮物、夜间视力变差；\n• 神经病变：手脚麻木、刺痛、烧灼感，或出现胃胀、恶心等；\n• 糖尿病足：足部伤口愈合慢、皮肤干裂、温度感觉变差；\n• 心血管疾病：胸闷、胸痛、心悸、气短、下肢水肿。\n\n出现上述表现应尽早就医检查；平时要控制血糖、血压、血脂，定期检查肾功能、眼底、足部和心电图。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '糖康智护科普组（知识库整理）', '并发症,肾病,视网膜病变,神经病变,糖尿病足', 0, 0, 0, 1, '2026-12-08 09:00:00'),
    (15, '糖尿病的三级预防：从健康人群到规范管理', '预防', '一级预防减少发病，二级预防早发现早治疗，三级预防延缓并发症进展，三层防线缺一不可。', '糖尿病防治分为三级预防。一级预防针对健康人群和高危人群，通过健康教育、控制体重、规律运动、平衡膳食、戒烟限酒，减少糖尿病发生风险。\n\n二级预防强调早发现、早治疗：高危人群要定期查空腹血糖、餐后血糖和糖化血红蛋白，确诊后尽早接受规范治疗，减少并发症。\n\n三级预防针对已经出现并发症的患者，通过规范控糖、定期并发症筛查和综合管理，延缓疾病进展、降低致残和致死风险。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '中华医学会糖尿病学分会《中国糖尿病防治指南（2024年版）》', '预防,一级预防,二级预防,三级预防', 0, 0, 0, 1, '2026-12-09 09:00:00'),
    (16, '儿童青少年1型糖尿病运动注意事项', '运动', '不同运动类型对儿童青少年1型糖友的血糖影响不同，运动前中后都要监测血糖并做好低血糖防护。', '儿童青少年1型糖尿病血糖调节能力较弱，运动类型和强度都会影响血糖，建议在医生或运动指导下制定个体化方案。\n\n有氧运动如慢跑、游泳、骑车通常使血糖下降；100米冲刺、举重等无氧运动可能让血糖升高；篮球、足球等有氧与短时无氧混合运动对血糖影响相对平稳。\n\n运动前要监测血糖，必要时调整胰岛素剂量或补充碳水；运动中和运动后也要关注血糖变化，随身携带糖块和识别卡，避免空腹或胰岛素作用高峰时运动。\n\n温馨提示：本文为科普资料整理，内容仅供健康参考，具体诊疗请遵医嘱。', '中华医学会糖尿病学分会《中国1型糖尿病诊治指南》', '运动,儿童,青少年,1型糖尿病,低血糖', 0, 0, 0, 1, '2026-12-10 09:00:00');
