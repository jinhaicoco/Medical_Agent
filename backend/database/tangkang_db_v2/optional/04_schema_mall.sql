-- ============================================================================
-- 糖康智护（tangkang）· 04 积分、钱包、优惠券与订单
-- ============================================================================

SET NAMES utf8mb4;
USE `tangkang`;

-- ============================================================================
-- 18. 积分流水（“我的-积分”）
-- ============================================================================
CREATE TABLE `tk_points_log` (
    `id`            BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '流水ID',
    `user_id`       BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `change_amount` INT              NOT NULL                COMMENT '变动积分（正加负减）',
    `balance`       INT              NOT NULL                COMMENT '变动后余额',
    `biz_type`      TINYINT UNSIGNED NOT NULL                COMMENT '业务类型：1签到 2记录血糖 3记录饮食 4记录运动 5服药打卡 6邀请好友 7积分兑换 8订单 9其他',
    `biz_id`        BIGINT UNSIGNED           DEFAULT NULL   COMMENT '关联业务ID',
    `remark`        VARCHAR(100)              DEFAULT NULL   COMMENT '说明',
    `created_at`    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '发生时间',
    PRIMARY KEY (`id`),
    KEY `idx_points_user_time` (`user_id`, `created_at`),
    KEY `idx_points_biz` (`biz_type`, `biz_id`),
    CONSTRAINT `fk_points_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '积分流水';

-- ============================================================================
-- 19. 用户钱包（“我的-钱包”）
-- ============================================================================
CREATE TABLE `tk_wallet` (
    `user_id`        BIGINT UNSIGNED NOT NULL COMMENT '用户ID',
    `balance`        DECIMAL(12,2)   NOT NULL DEFAULT 0.00 COMMENT '可用余额（元）',
    `frozen_amount`  DECIMAL(12,2)   NOT NULL DEFAULT 0.00 COMMENT '冻结金额（元）',
    `total_recharge` DECIMAL(12,2)   NOT NULL DEFAULT 0.00 COMMENT '累计充值（元）',
    `total_consume`  DECIMAL(12,2)   NOT NULL DEFAULT 0.00 COMMENT '累计消费（元）',
    `version`        INT UNSIGNED    NOT NULL DEFAULT 0    COMMENT '乐观锁版本号',
    `created_at`     DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`     DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`user_id`),
    CONSTRAINT `fk_wallet_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_wallet_balance` CHECK (`balance` >= 0 AND `frozen_amount` >= 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '用户钱包';

-- ============================================================================
-- 20. 钱包流水
-- ============================================================================
CREATE TABLE `tk_wallet_transaction` (
    `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '流水ID',
    `user_id`       BIGINT UNSIGNED NOT NULL                COMMENT '用户ID',
    `trade_no`      VARCHAR(40)     NOT NULL                COMMENT '交易单号',
    `direction`     TINYINT UNSIGNED NOT NULL               COMMENT '方向：1收入 2支出',
    `amount`        DECIMAL(12,2)   NOT NULL                COMMENT '金额（元）',
    `balance_after` DECIMAL(12,2)   NOT NULL                COMMENT '交易后余额',
    `biz_type`      TINYINT UNSIGNED NOT NULL               COMMENT '业务：1充值 2提现 3消费 4退款',
    `order_id`      BIGINT UNSIGNED          DEFAULT NULL   COMMENT '关联订单ID',
    `remark`        VARCHAR(255)             DEFAULT NULL   COMMENT '备注',
    `created_at`    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '交易时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_wallet_trade_no` (`trade_no`),
    KEY `idx_wtx_user_time` (`user_id`, `created_at`),
    KEY `idx_wtx_order` (`order_id`),
    CONSTRAINT `fk_wtx_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_wtx_direction` CHECK (`direction` IN (1, 2)),
    CONSTRAINT `ck_wtx_amount` CHECK (`amount` > 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '钱包交易流水';

-- ============================================================================
-- 21. 优惠券模板（“我的-优惠券”）
-- ============================================================================
CREATE TABLE `tk_coupon_template` (
    `id`               BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '模板ID',
    `coupon_name`      VARCHAR(100)     NOT NULL                COMMENT '优惠券名称',
    `coupon_type`      TINYINT UNSIGNED NOT NULL                COMMENT '类型：1满减 2折扣 3立减',
    `threshold_amount` DECIMAL(10,2)    NOT NULL DEFAULT 0      COMMENT '使用门槛（元，0 表示无门槛）',
    `discount_amount`  DECIMAL(10,2)             DEFAULT NULL   COMMENT '优惠金额（满减/立减）',
    `discount_rate`    DECIMAL(3,2)              DEFAULT NULL   COMMENT '折扣率（9折=0.90）',
    `valid_days`       INT UNSIGNED     NOT NULL DEFAULT 30     COMMENT '领取后有效天数',
    `total_qty`        INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '发行总量',
    `issued_qty`       INT UNSIGNED     NOT NULL DEFAULT 0      COMMENT '已领取数量',
    `per_limit`        TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '每人限领张数',
    `scope`            TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '适用范围：1全场 2会员 3设备',
    `status`           TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：0下架 1上架',
    `start_at`         DATETIME         NOT NULL                COMMENT '发放开始时间',
    `end_at`           DATETIME         NOT NULL                COMMENT '发放结束时间',
    `created_at`       DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at`       DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    KEY `idx_coupon_status_time` (`status`, `start_at`, `end_at`),
    CONSTRAINT `ck_coupon_type` CHECK (`coupon_type` BETWEEN 1 AND 3),
    CONSTRAINT `ck_coupon_qty` CHECK (`issued_qty` <= `total_qty`),
    CONSTRAINT `ck_coupon_time` CHECK (`end_at` >= `start_at`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '优惠券模板';

-- ============================================================================
-- 22. 用户优惠券
-- ============================================================================
CREATE TABLE `tk_user_coupon` (
    `id`          BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '用户券ID',
    `user_id`     BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `template_id` BIGINT UNSIGNED  NOT NULL                COMMENT '模板ID',
    `coupon_no`   VARCHAR(40)      NOT NULL                COMMENT '券码',
    `status`      TINYINT UNSIGNED NOT NULL DEFAULT 1      COMMENT '状态：1未使用 2已使用 3已过期',
    `received_at` DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '领取时间',
    `expire_at`   DATETIME         NOT NULL                COMMENT '过期时间',
    `used_at`     DATETIME                  DEFAULT NULL   COMMENT '使用时间',
    `order_id`    BIGINT UNSIGNED           DEFAULT NULL   COMMENT '使用的订单ID',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_coupon_no` (`coupon_no`),
    KEY `idx_uc_user_status` (`user_id`, `status`, `expire_at`),
    KEY `idx_uc_template` (`template_id`),
    CONSTRAINT `fk_uc_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_uc_template` FOREIGN KEY (`template_id`)
        REFERENCES `tk_coupon_template` (`id`) ON DELETE RESTRICT,
    CONSTRAINT `ck_uc_status` CHECK (`status` BETWEEN 1 AND 3)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '用户优惠券';

-- ============================================================================
-- 23. 订单（“我的-订单”）
-- ============================================================================
CREATE TABLE `tk_order` (
    `id`              BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '订单ID',
    `order_no`        VARCHAR(32)      NOT NULL                COMMENT '订单号',
    `user_id`         BIGINT UNSIGNED  NOT NULL                COMMENT '用户ID',
    `order_type`      TINYINT UNSIGNED NOT NULL DEFAULT 2      COMMENT '类型：1会员 2设备 3服务包 4充值',
    `total_amount`    DECIMAL(10,2)    NOT NULL DEFAULT 0      COMMENT '订单原价',
    `discount_amount` DECIMAL(10,2)    NOT NULL DEFAULT 0      COMMENT '优惠金额',
    `pay_amount`      DECIMAL(10,2)    NOT NULL DEFAULT 0      COMMENT '实付金额',
    `coupon_id`       BIGINT UNSIGNED           DEFAULT NULL   COMMENT '使用的用户券ID',
    `status`          TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '状态：0待支付 1已支付 2已完成 3已取消 4退款中 5已退款',
    `pay_channel`     TINYINT UNSIGNED          DEFAULT NULL   COMMENT '支付渠道：1微信 2支付宝 3钱包',
    `pay_no`          VARCHAR(64)               DEFAULT NULL   COMMENT '第三方支付流水号',
    `paid_at`         DATETIME                  DEFAULT NULL   COMMENT '支付时间',
    `closed_at`       DATETIME                  DEFAULT NULL   COMMENT '关闭时间',
    `remark`          VARCHAR(255)              DEFAULT NULL   COMMENT '备注',
    `created_at`      DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '下单时间',
    `updated_at`      DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_order_no` (`order_no`),
    KEY `idx_order_user_status` (`user_id`, `status`, `created_at`),
    KEY `idx_order_paid` (`paid_at`),
    CONSTRAINT `fk_order_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_order_status` CHECK (`status` BETWEEN 0 AND 5),
    CONSTRAINT `ck_order_amount` CHECK (`total_amount` >= 0 AND `pay_amount` >= 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '订单主表';

-- ============================================================================
-- 24. 订单明细
-- ============================================================================
CREATE TABLE `tk_order_item` (
    `id`           BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '明细ID',
    `order_id`     BIGINT UNSIGNED  NOT NULL                COMMENT '订单ID',
    `product_type` TINYINT UNSIGNED NOT NULL DEFAULT 2      COMMENT '商品类型：1会员 2设备 3服务包',
    `product_id`   BIGINT UNSIGNED           DEFAULT NULL   COMMENT '商品ID',
    `product_name` VARCHAR(100)     NOT NULL                COMMENT '商品名称快照',
    `price`        DECIMAL(10,2)    NOT NULL                COMMENT '单价',
    `quantity`     INT UNSIGNED     NOT NULL DEFAULT 1      COMMENT '数量',
    `subtotal`     DECIMAL(10,2)    NOT NULL                COMMENT '小计',
    PRIMARY KEY (`id`),
    KEY `idx_oi_order` (`order_id`),
    CONSTRAINT `fk_oi_order` FOREIGN KEY (`order_id`)
        REFERENCES `tk_order` (`id`) ON DELETE CASCADE,
    CONSTRAINT `ck_oi_quantity` CHECK (`quantity` > 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '订单明细';
