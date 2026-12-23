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
