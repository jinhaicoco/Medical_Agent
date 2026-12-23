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
