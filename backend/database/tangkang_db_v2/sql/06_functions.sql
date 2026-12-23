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
