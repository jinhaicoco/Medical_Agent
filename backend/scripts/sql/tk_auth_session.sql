-- Optional server-side session store for TangKang.
-- Apply once with a DBA/root account if revocable refresh tokens are required.
-- The application account tk_app must receive SELECT/INSERT/UPDATE/DELETE on this table.

CREATE TABLE IF NOT EXISTS `tk_auth_session` (
    `id`           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '会话ID',
    `user_id`      BIGINT UNSIGNED NOT NULL COMMENT '用户ID',
    `refresh_jti`  CHAR(36)        NOT NULL COMMENT 'refresh token JWT ID',
    `refresh_hash` CHAR(64)        NOT NULL COMMENT 'refresh token SHA-256',
    `user_agent`   VARCHAR(300)             DEFAULT NULL COMMENT '客户端标识',
    `ip`           VARCHAR(45)              DEFAULT NULL COMMENT '客户端IP',
    `expires_at`   DATETIME        NOT NULL COMMENT '过期时间',
    `revoked_at`   DATETIME                 DEFAULT NULL COMMENT '撤销时间',
    `created_at`   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_auth_session_jti` (`refresh_jti`),
    KEY `idx_auth_session_user` (`user_id`, `revoked_at`, `expires_at`),
    CONSTRAINT `fk_auth_session_user` FOREIGN KEY (`user_id`)
        REFERENCES `tk_user` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci
  COMMENT = '服务端登录会话（refresh token 轮换/撤销）';
