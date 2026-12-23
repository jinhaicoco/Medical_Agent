-- Optional WeChat identity mapping for TangKang.
-- Apply once with a DBA/root account. The application account needs
-- SELECT/INSERT/UPDATE/DELETE on this table (database-level grant already covers it).

CREATE TABLE IF NOT EXISTS `tk_user_wechat` (
    `user_id`    BIGINT UNSIGNED NOT NULL COMMENT '用户ID',
    `openid`     VARCHAR(64)     NOT NULL COMMENT '微信小程序 openid',
    `unionid`    VARCHAR(64)              DEFAULT NULL COMMENT '微信 unionid（可选）',
    `created_at` DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`user_id`),
    UNIQUE KEY `uk_wechat_openid` (`openid`),
    KEY `idx_wechat_unionid` (`unionid`),
    CONSTRAINT `fk_wechat_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='微信账号映射';
