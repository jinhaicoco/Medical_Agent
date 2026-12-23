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
