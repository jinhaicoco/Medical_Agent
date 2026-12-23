# 设计说明与答辩要点（核心版）

本文解释 `tangkang` 核心版数据库为什么这样设计，以及比赛答辩时最容易被追问的技术点。

> 核心版范围：27 张表、11 个视图、5 个函数、6 个存储过程、7 个触发器。
> 与完整版（37 张表）的差异见 [`frontend-alignment.md`](frontend-alignment.md)。

---

## 一、设计目标

1. **页面有落点**：前端每个已实现页面都能在数据库中找到对应对象，不做“页面没有、库里硬塞”的表。
2. **口径唯一**：血糖分级、BMI、运动消耗、健康评分由数据库统一计算，避免前后端各写一套。
3. **数据可信**：外键、唯一键、CHECK、事务、幂等过程共同保证账实相符。
4. **查询高效**：面向首页、曲线、报告等高频页面设计联合索引与日统计表。
5. **可演进**：状态字段用 `TINYINT` 而非 `ENUM`；商城/积分等模块已拆到完整版，需要时再启用。

---

## 二、规范化分析

### 2.1 满足 3NF

以血糖记录为例：

- 每一列都是原子值（1NF）；`tags` 用 JSON 存标签，只作附属信息，不参与关联查询。
- 非主键字段完全依赖主键 `id`（2NF）。
- `status` 虽可由血糖值和目标推导，但它是**业务判定结果**，需要被索引、被报告统计，因此物化为独立列，由触发器保证与源数据一致，属于“受控冗余”。

饮食、运动按“主表 + 明细/快照”拆分：

```text
tk_diet_record（一次进餐）
  └─ tk_diet_record_item（吃了哪些食物、多少克）

tk_exercise（运动项目库）
  └─ tk_exercise_record（某次运动，保存 MET/体重快照）
```

### 2.2 有意识的冗余

| 冗余字段 | 原因 | 一致性保障 |
|---|---|---|
| `tk_diet_record_item.food_name/calorie/...` | 食物库营养数据会更新，历史记录必须保留当时口径 | 写入时由 `sp_add_diet_item` 生成快照 |
| `tk_exercise_record.exercise_name/met/weight_kg` | 运动项目可能下架，体重会变化 | 写入时快照，热量由生成列计算 |
| `tk_medication_log.medication_id` | 避免统计时多一次 JOIN | 与 `plan_id` 同事务写入 |
| `tk_glucose_daily_stat` | 曲线/周报按天查询，避免每次全表聚合 | 触发器调用 `sp_refresh_glucose_daily` 幂等刷新 |
| `tk_health_report` 各项指标 | 报告是“历史快照”，不能随原始数据变化 | 生成时固化，周期唯一 |

> 答辩表述：**冗余不是反规范化错误，而是以“查询性能 + 历史可追溯”为目标、以触发器和存储过程为一致性代价的工程取舍。**

---

## 三、关键字段与类型

| 设计 | 选择 | 理由 |
|---|---|---|
| 主键 | `BIGINT UNSIGNED AUTO_INCREMENT` | 趋势递增，索引页分裂少；比 UUID 节省空间 |
| 金额 | `DECIMAL(12,2)` | 避免浮点误差 |
| 血糖 | `DECIMAL(4,1)` | 0.1 mmol/L 精度足够，范围 0.5~40.0 |
| 状态 | `TINYINT UNSIGNED` + 注释/字典 | 比 ENUM 易扩展、易迁移 |
| 时间 | `DATETIME` | 业务时间明确，不随时区自动转换；部署统一 `Asia/Shanghai` |
| 布尔 | `TINYINT(1)` | MySQL 习惯用法 |
| 富文本 | `MEDIUMTEXT` | 文章正文 |
| 易变明细 | `JSON` | 报告 detail、图片数组、血糖标签 |
| 字符集 | `utf8mb4` | 支持 emoji、生僻字，避免 utf8 三字节陷阱 |

---

## 四、索引设计

### 4.1 核心索引

| 表 | 索引 | 支撑查询 |
|---|---|---|
| `tk_glucose_record` | `(user_id, measure_at)` | 首页最新血糖、7 天曲线、按月筛选 |
| `tk_glucose_record` | `(user_id, measure_type, measure_at)` | 空腹/餐后分类统计 |
| `tk_glucose_daily_stat` | PK `(user_id, stat_date)` | 按天直查，天然覆盖 |
| `tk_medication_log` | `(user_id, plan_date, status)` | 今日待服、依从率 |
| `tk_medication_log` | UK `(plan_id, plan_date)` | 防止重复生成任务 |
| `tk_diet_record` | `(user_id, eat_at)` | 今日/近 30 天饮食 |
| `tk_exercise_record` | `(user_id, start_at)` | 运动汇总 |
| `tk_notification` | `(user_id, is_read, created_at)` | 未读消息列表 |
| `tk_article_favorite` | UK `(user_id, target_type, target_id)` | 收藏去重 |
| `tk_family_relation` | UK `(user_id, relative_user_id)` | 亲友关系去重 |

### 4.2 设计原则

- **最左前缀**：联合索引把区分度高、必填的 `user_id` 放最左。
- **覆盖排序**：`(user_id, measure_at)` 同时满足过滤与 `ORDER BY measure_at DESC`，避免 filesort。
- **避免函数索引失效**：查询统一写成 `measure_at >= 起始 AND measure_at < 结束`，而不是 `DATE(measure_at) = ?`。
- **控制数量**：写多读少的表不堆索引；每个索引都要能对应一条真实 SQL。

验证：

```sql
EXPLAIN
SELECT id, measure_value, measure_at
FROM tk_glucose_record
WHERE user_id = 1
  AND measure_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
ORDER BY measure_at DESC
LIMIT 10;
```

> 演示库仅 27 条血糖，优化器可能选择全表扫描，这是正常成本选择；
> 可用 `FORCE INDEX (idx_glucose_user_time)` 验证联合索引能同时满足过滤与排序。

---

## 五、事务、锁与并发

核心版保留的过程都尽量“短小、幂等”：

### 5.1 饮食明细原子写入

`sp_add_diet_item` 需要“插入明细 + 回写主表合计”，因此使用显式事务：

```sql
START TRANSACTION;
INSERT INTO tk_diet_record_item (...) VALUES (...);
UPDATE tk_diet_record SET total_calorie = ..., ... WHERE id = ?;
COMMIT;
```

并声明 `EXIT HANDLER FOR SQLEXCEPTION`，异常时 `ROLLBACK` 后 `RESIGNAL`。

> 后端调用该过程时，**不要再在外面包一层事务**，否则过程内的 `COMMIT` 会提前提交外层操作。

### 5.2 服药打卡幂等

`tk_medication_log` 上有唯一键 `uk_log_plan_date (plan_id, plan_date)`：

- `sp_generate_medication_logs` 用 `INSERT ... ON DUPLICATE KEY UPDATE`，同一天重复调用不会产生重复任务。
- 打卡用 `UPDATE ... WHERE status = 0`，重复提交不会覆盖已服状态。

### 5.3 报告幂等

`tk_health_report` 上有唯一键 `uk_report_period (user_id, report_type, period_start)`：

- `sp_generate_health_report` 生成时按周期覆盖更新，重复调用仍只有 1 条。
- 周报/月报可由事件调度器、后台任务、手动补算复用。

### 5.4 隔离级别

默认 `REPEATABLE READ` 即可满足：

- 唯一键解决重复写入；
- 报告生成是“读多表 + 幂等写”，不需要串行化；
- 不使用长事务，避免间隙锁扩大。

---

## 六、触发器边界

核心版共 7 个触发器，只做三类“轻量、强一致”的事情：

1. `BEFORE INSERT/UPDATE`：血糖状态判定（保证任何写入路径都正确）。
2. `AFTER INSERT/UPDATE/DELETE`：刷新当日统计、异常预警。
3. `AFTER INSERT ON tk_user`：初始化健康档案、偏好设置。
4. `BEFORE UPDATE ON tk_medication_log`：计算服药延迟分钟数。

**不放在触发器里的**：生成报告、饮食合计、亲友绑定——这些涉及多表写入，放在存储过程/应用层，避免触发器嵌套过深、难排查。

触发器调用链：

```text
INSERT tk_glucose_record
  → trg_glucose_before_insert（判定 status）
  → trg_glucose_after_insert
      → sp_refresh_glucose_daily（写 tk_glucose_daily_stat）
      → INSERT tk_notification（异常时）
```

`sp_refresh_glucose_daily` 是幂等的：同一天重复调用结果一致，所以新增、修改、删除、批量导入都可以安全触发。

---

## 七、视图设计

11 个视图分成三类：

| 类型 | 视图 | 作用 |
|---|---|---|
| 首页/概览 | `v_user_overview`、`v_today_medication`、`v_today_tip` | 一次查询返回卡片所需字段 |
| 趋势/统计 | `v_glucose_trend_7d`、`v_glucose_week_summary`、`v_medication_adherence_30d`、`v_diet_daily_summary`、`v_exercise_daily_summary` | 图表与统计卡直出 |
| 内容/关系 | `v_latest_health_report`、`v_family_glucose_latest`、`v_article_published` | 报告、亲友、文章列表 |

设计原则：

- 视图只做“读”，不承担写逻辑；
- 复杂窗口函数（如每日排名）放在视图或演示 SQL，避免后端重复写；
- 视图字段名直接对应前端字段，减少 DTO 转换。

---

## 八、数据一致性校验

### 8.1 统计表对账

```sql
SELECT g.user_id, DATE(g.measure_at) d, COUNT(*) raw_count,
       s.record_count, ROUND(AVG(g.measure_value),1) raw_avg, s.avg_value
FROM tk_glucose_record g
LEFT JOIN tk_glucose_daily_stat s
  ON s.user_id = g.user_id AND s.stat_date = DATE(g.measure_at)
WHERE g.is_deleted = 0
GROUP BY g.user_id, d, s.record_count, s.avg_value
HAVING raw_count <> COALESCE(s.record_count, 0)
    OR raw_avg <> COALESCE(s.avg_value, 0);
```

正常应返回 0 行；若不一致，可重算：

```sql
CALL sp_refresh_glucose_daily(1, '2026-12-01');
```

### 8.2 其他核对

- 饮食主表合计应等于明细汇总；
- 运动热量是生成列，天然与 MET/体重/时长一致；
- 报告指标是周期快照，不应随原始数据变化。

---

## 九、性能与扩展

### 9.1 当前规模

- 单用户每天约 3~7 条血糖、3~5 条服药任务；
- 10 万用户、1 年约 2 亿条血糖记录，单表压力较大。

### 9.2 演进路线

1. **冷热分离**：`tk_glucose_record` 只保留近 1 年热数据，历史归档。
2. **按用户分表**：以 `user_id` 哈希分 16/64 表，应用层路由；日统计表同步分片。
3. **读写分离**：报表走只读库；血糖写入走主库。
4. **缓存**：首页用户卡、今日贴士、文章列表适合 Redis 缓存。
5. **分区**：InnoDB 分区表不支持外键，若采用 RANGE 按月分区，需要移除血糖表外键并由应用保证引用完整性。当前版本优先保证约束完整，不分区。

### 9.3 慢查询治理

- 开启 `slow_query_log`，阈值 1s；
- 用 `EXPLAIN` / `EXPLAIN ANALYZE` 检查 `type`、`rows`、`Extra`；
- 避免 `SELECT *`、避免在索引列上做函数运算；
- 列表接口必须分页，禁止一次性拉全量血糖。

---

## 十、安全与合规

1. **最小权限**：应用账号只有 DML + EXECUTE；报表只读；DDL 仅运维账号。
2. **防注入**：后端统一预编译参数，禁止字符串拼接 SQL。
3. **敏感数据**：手机号、真实姓名、健康档案属于敏感信息，接口脱敏展示（如 `123****8912`）。
4. **密码存储**：BCrypt 哈希，数据库不存明文；示例哈希仅用于演示。
5. **备份**：每日全量 + binlog 增量，定期做恢复演练。

---

## 十一、答辩 Q&A

**Q1：为什么血糖状态要用触发器，不在 Java 里判断？**  
A：血糖可能来自手动录入、设备同步、医院导入、批量脚本，任何一条路径都可能绕过 Java 业务层。放在 `BEFORE INSERT/UPDATE` 触发器里，能保证“只要进库，状态一定正确”，并且修改血糖值时会自动重算。

**Q2：有了血糖明细，为什么还要日统计表？**  
A：曲线页、周报、月报都要按天聚合。明细表数据量大，每次 `GROUP BY DATE()` 成本高；日统计表用 `(user_id, stat_date)` 复合主键，查询是常量级，且由触发器幂等维护。

**Q3：触发器会不会影响写入性能？**  
A：会带来一次统计表的 UPSERT，但这是单行写、走主键，成本可控。复杂逻辑（报告、饮食合计、亲友绑定）都没有放进触发器，避免长事务和嵌套调用。

**Q4：为什么核心版没有积分、钱包、订单表？**  
A：本期前端没有这些页面，硬建表会出现“库里有表、页面没有入口”的脱节。我们把它们拆到完整版备用，等确认要做商城再启用；核心版 27 张表都能在页面上找到落点。

**Q5：用户表里为什么还保留 `points` 字段？**  
A：会员等级/成长值是用户体系的一部分，首页会员标识会用到；但没有积分流水、钱包、订单等交易页面，所以本期不建交易表，避免空表。

**Q6：为什么用 BIGINT 主键而不是 UUID？**  
A：BIGINT 自增索引更紧凑、写入页分裂少；UUID 随机分布会导致 B+ 树频繁分裂。若需要对外隐藏 ID，可在应用层加短码映射。

**Q7：为什么用 DATETIME 而不是 TIMESTAMP？**  
A：健康业务关注“用户本地时间”（比如早上 7 点空腹），`DATETIME` 不随时区转换；部署统一时区即可。跨时区产品可在应用层存 UTC，再按用户时区展示。

**Q8：外键会不会影响性能？**  
A：外键写入会做一次父表检查，但本项目写入量可控，换来的引用完整性更重要。互联网大厂高并发场景可能去掉外键、由应用保证，这是规模取舍，不是对错。

**Q9：软删除会不会导致唯一键冲突？**  
A：会。所以账号类表用 `status` 表示注销，不物理删除；血糖等流水表用 `is_deleted`，唯一键只建在业务自然键上（如服药任务的 `plan_id + plan_date`），删除后允许重建同一天任务。

**Q10：报告为什么用存储过程而不是定时在 Java 里算？**  
A：报告涉及血糖、饮食、运动、用药四张表聚合，SQL 一次完成比多次网络往返更高效；存储过程可被事件调度器、后台任务、手动补算复用，且按 `(user_id, report_type, period_start)` 唯一键幂等覆盖。

**Q11：如何保证饮食记录的历史准确性？**  
A：明细表保存食物名称、热量、碳水、蛋白、脂肪、GI 的快照；食物库后续调整不会改变历史记录。主表合计由 `sp_add_diet_item` 在同一事务内回写。

**Q12：服药打卡怎么防止重复/并发？**  
A：`uk_log_plan_date (plan_id, plan_date)` 保证每天每计划只有一条任务；打卡只更新 `status = 0` 的行，重复请求不会覆盖已服状态。

**Q13：如果数据量继续增长怎么办？**  
A：先做归档和冷热分离，再按 `user_id` 分表；报表走只读库和预聚合；首页热点加 Redis。分区方案要评估外键限制，当前版本优先保证约束完整。

---

## 十二、可继续扩展的方向

- 动态血糖监测（CGM）：新增 `tk_cgm_reading`，按分钟级数据分区/时序库存储。
- 医生端：新增 `tk_doctor`、`tk_consultation`，与用户、报告关联。
- 药品库存：服药打卡时扣减 `stock_qty`，低于阈值生成补药提醒。
- 消息推送：`tk_notification` 增加推送渠道与失败重试表。
- 数据导出：按用户导出 PDF/Excel，报告 detail JSON 直接复用。
- 商城/积分：确认本期范围后，从完整版 `tangkang-db` 启用。

---

## 十三、实测记录

| 项 | 值 |
|---|---|
| 版本 | MySQL 8.0.46 Community（Windows x64） |
| 字符集 | utf8mb4 / utf8mb4_0900_ai_ci |
| 时区 | +08:00 |
| 执行范围 | 核心版 `01` → `15` 全量顺序执行，另执行 `90` / `91` / `92` |
| 结果 | 全部对象创建成功，种子数据与触发器统计一致 |

关键实测结论：

1. 27 条血糖写入后，`tk_glucose_daily_stat` 自动生成 7 天统计，`record_count` / `avg_value` 与明细逐日一致。
2. 15.2 mmol/L 与 3.6 mmol/L 两条异常记录分别触发“严重偏高”“低血糖”消息。
3. `tk_medication_log` 共 35 条（5 个计划 × 7 天），触发器把“已服”行的 `delay_minutes` 自动计算。
4. 同一周期重复调用 `sp_generate_health_report`，`uk_report_period` 保证仍只有 1 条报告。
5. `sp_bind_family` 重复绑定会把关系重置为“待确认”，不产生重复关系。
6. `EXPLAIN` 在 27 行小表上选择全表扫描属正常；`FORCE INDEX (idx_glucose_user_time)` 可验证联合索引可同时满足过滤与排序。
