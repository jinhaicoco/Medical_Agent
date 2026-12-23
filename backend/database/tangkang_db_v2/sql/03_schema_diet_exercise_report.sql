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
