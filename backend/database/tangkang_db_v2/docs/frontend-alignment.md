# 核心版页面 ↔ 数据库对照说明

> 用途：答辩时说明“每张表为什么存在、对应哪个页面”，以及按组长反馈删减了哪些内容。

---

## 一、调整依据

组长在群里指出两点：

1. **积分、钱包与商城（7 张）**：`tk_points_log`、`tk_wallet`、`tk_wallet_transaction`、`tk_coupon_template`、`tk_user_coupon`、`tk_order`、`tk_order_item` —— 前端当前没有这部分，建议先和雨琦确认是否保留。
2. **社交、内容与 AI（13 张）**：其中有些功能前端用不上，可以精简。

据此，核心版的处理是：

- **商城 7 张表全部移出核心版**，避免“库里有一堆页面没有的表”。
- **社交/内容/AI 保留 10 张与页面直接相关的表**，移除 3 张后台运营表：签到、操作日志、意见反馈。
- 其余健康核心表（用户、血糖、用药、饮食、运动、报告）全部保留。
- 完整版 `tangkang-db`（37 张）保留不动，随时可切回。

---

## 二、保留：27 张表 ↔ 前端页面

### 用户与设备

| 前端页面/功能 | 表 | 说明 |
|---|---|---|
| 登录 / 我的 | `tk_user` | 账号、手机号、会员等级、积分余额字段 |
| 我的-健康档案 | `tk_user_profile` | 身高体重、糖尿病类型、目标血糖、病史 |
| 设置 / 老年关怀 | `tk_user_setting` | 大字模式、语音播报、预警开关 |
| 我的-会员 | `tk_member_level` | 普通/银卡/金卡/钻石 |
| 我的设备 | `tk_user_device` | 血糖仪绑定、电量、同步时间 |

### 血糖与用药

| 前端页面/功能 | 表 / 视图 | 说明 |
|---|---|---|
| 首页-记录血糖 | `tk_glucose_record` + `sp_record_glucose` | 触发器自动判定状态、刷新日统计 |
| 血糖曲线 / 日历 | `tk_glucose_daily_stat` + `v_glucose_trend_7d` + `v_glucose_week_summary` | 日汇总由触发器维护 |
| 健康目标 | `tk_health_goal` | 空腹/餐后/运动/体重目标 |
| 用药提醒（方案） | `tk_medication` | 药名、剂量、频次、起止日期 |
| 用药提醒（时间） | `tk_medication_plan` | 每天几点、重复星期 |
| 今日用药打卡 | `tk_medication_log` + `v_today_medication` | 0待服/1已服/2漏服/3跳过 |
| 用药依从率 | `v_medication_adherence_30d` | 近 30 天统计 |

### 饮食、运动与报告

| 前端页面/功能 | 表 / 视图 | 说明 |
|---|---|---|
| 饮食-食物选择 | `tk_food` | 热量/碳水/蛋白质/脂肪/GI |
| 饮食分析 | `tk_diet_record` + `tk_diet_record_item` + `v_diet_daily_summary` | 明细走 `sp_add_diet_item` 换算营养 |
| 运动记录 | `tk_exercise` + `tk_exercise_record` + `v_exercise_daily_summary` | 热量为生成列，自动计算 |
| 健康报告 | `tk_health_report` + `v_latest_health_report` + `sp_generate_health_report` | 周报/月报，幂等生成 |

### 社交、内容与 AI

| 前端页面/功能 | 表 / 视图 | 说明 |
|---|---|---|
| 连接亲友 / 老年关怀 | `tk_family_relation` + `v_family_glucose_latest` + `sp_bind_family` | 权限位：1血糖 2用药 4报告 |
| 消息中心 | `tk_notification` | 血糖异常由触发器自动发消息 |
| 知识中心 | `tk_article` + `v_article_published` | 科普文章 |
| 我的收藏 | `tk_article_favorite` | target_type 1文章 2视频 3食谱 |
| 每日健康贴士 | `tk_health_tip` + `v_today_tip` | 支持指定日期与权重轮播 |
| 糖宝 AI | `tk_ai_faq` / `tk_ai_session` / `tk_ai_message` | 推荐问法、会话、消息 |
| 广告位 / 首页 Banner | `tk_banner` | 位置：1首页 2我的 3启动页 |
| 前端下拉框 | `tk_sys_dict` | 测量类型、餐次、糖尿病类型等 |

---

## 三、移除：10 张表及原因

| 表 | 所属模块 | 移除原因 | 如需恢复 |
|---|---|---|---|
| `tk_points_log` | 积分 | 前端无积分流水页面 | 完整版 `tangkang-db` |
| `tk_wallet` | 钱包 | 前端无钱包页面 | 同上 |
| `tk_wallet_transaction` | 钱包 | 同上 | 同上 |
| `tk_coupon_template` | 优惠券 | 前端无领券/用券页面 | 同上 |
| `tk_user_coupon` | 优惠券 | 同上 | 同上 |
| `tk_order` | 订单 | 前端无订单列表/支付页面 | 同上 |
| `tk_order_item` | 订单 | 同上 | 同上 |
| `tk_checkin_log` | 签到 | 前端无签到入口 | 同上 |
| `tk_operation_log` | 审计 | 后台运营功能，前端不可见 | 同上 |
| `tk_feedback` | 反馈 | 前端无意见反馈入口 | 同上 |

> 对应移除的数据库对象：
> - 存储过程：`sp_add_points`、`sp_daily_checkin`、`sp_receive_coupon`、`sp_pay_order`
> - 视图：`v_user_points_rank`、`v_available_coupon`、`v_order_detail`
> - 触发器：新用户自动建钱包（已从 `trg_user_after_insert` 中去除）
> - 事件：优惠券过期（已从 `91_optional_events.sql` 中去除）

---

## 四、核心版对象清单（答辩可直接念）

| 类型 | 数量 | 明细 |
|---|---|---|
| 表 | 27 | 见第二节 |
| 视图 | 11 | `v_user_overview`、`v_glucose_trend_7d`、`v_glucose_week_summary`、`v_today_medication`、`v_medication_adherence_30d`、`v_diet_daily_summary`、`v_exercise_daily_summary`、`v_latest_health_report`、`v_family_glucose_latest`、`v_article_published`、`v_today_tip` |
| 函数 | 5 | `fn_glucose_status`、`fn_bmi_level`、`fn_age`、`fn_health_score`、`fn_calorie_burn` |
| 存储过程 | 6 | `sp_record_glucose`、`sp_refresh_glucose_daily`、`sp_generate_medication_logs`、`sp_add_diet_item`、`sp_generate_health_report`、`sp_bind_family` |
| 触发器 | 7 | 新用户初始化、血糖状态判定×2、日统计刷新×3、服药延迟计算 |
| 可选事件 | 4 | 每日服药任务、漏服标记、周报、月报 |

---

## 五、答辩口径（为什么这样删）

> “我们没有为了凑表数量把前端没有的功能硬塞进数据库。核心版 27 张表都能在页面上找到落点：查用视图、写用表、关键动作调存储过程。商城/积分这部分本期前端未实现，所以拆到完整版备用，等确认要做再启用，避免表结构与页面脱节。”

如果评委问“为什么用户表里还有 points 字段”：
> “会员成长值/积分是用户体系的一部分，首页会员标识会用到；但积分流水、钱包、订单等交易表没有页面承接，所以本期不建，避免空表。”

---

## 六、与完整版的切换

| 场景 | 用哪个 |
|---|---|
| 本期答辩、前端就是这 14 个页面 | `tangkang-db-v2`（27 张） |
| 雨琦确认要保留商城/积分/订单 | `tangkang-db`（37 张，已实测） |
| 先答辩、后续再加商城 | 先 v2，后续按完整版增量补 |

两个版本都使用同一个库名 `tangkang`，**不要同时导入**。
