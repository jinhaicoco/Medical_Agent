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
