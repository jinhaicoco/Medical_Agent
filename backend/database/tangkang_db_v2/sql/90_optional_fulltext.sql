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
