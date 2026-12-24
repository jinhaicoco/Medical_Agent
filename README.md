# 糖康智护后端（Medical_Agent）

基于 FastAPI、LangGraph 与 RAG 的医疗健康管理后端，提供账号认证、健康记录、用药计划、亲友共享和智能问答 API。

> **声明**：本项目仅供学习和研究参考，不构成诊断或治疗建议。身体不适请及时咨询医生。

## 主要能力

- 注册、账号密码登录、微信一键登录、JWT access/refresh token、退出与改密全端失效。
- 血糖、饮食、用药、运动记录的新增、修改、删除、历史时间补录、日期过滤和分页。
- 血糖/运动/用药统计及日报、周报、月报综合汇总。
- 通用血糖仪/CGM CSV 导入、来源记录、文件内和重复上传去重。
- Android Health Connect 同步接口：步数、心率、睡眠、体重和活动消耗，支持幂等去重与授权数据删除。
- 体重、血压、睡眠时长和症状日志，支持筛选、趋势查看及数据导出。
- 多时间用药计划、服药流水、库存/低库存提醒、依从率和微信订阅消息状态。
- 复诊安排、按提前时间生成待确认提醒，可标记完成或取消。
- 统一站内通知收件箱，聚合服药、低库存和复诊提醒，支持免打扰与已读管理。
- 健康资料和记录 ZIP/CSV 导出，包含个人档案、血糖、营养、运动、用药、每日步数及 AI 对话。
- 可分享的就诊 PDF 摘要，按时间段汇总血糖日趋势、用药依从、运动、饮食、观察记录及来源。
- 饮食支持热量、碳水、蛋白质、脂肪、膳食纤维和糖的结构化记录与统计。
- 饮食模板可从既有记录保存，搜索后复用为新餐次，保留当次营养快照。
- 微信运动步数解密、按日去重落库、最近 N 天步数查询。
- 稳定 `thread_id` 多轮对话、SQLite 持久化 checkpoint、聊天历史查询与删除。
- 昵称、头像、手机号、身高体重/BMI、糖尿病类型和个性化血糖目标。
- 家属联系人、7 天邀请码、亲友绑定、按数据类型授权/到期/撤销和共享访问审计。
- 输入校验、上传大小/类型限制、请求体限制、登录/AI/识图限流、请求超时、CORS 和安全响应头。
- SQLite/MySQL 备份、校验清单和恢复工具。

## 技术栈

Python 3.11+、FastAPI、Uvicorn、SQLAlchemy、LangChain、LangGraph、ChromaDB、DeepSeek/MIMO API。业务数据库默认 SQLite，可切换 MySQL；LangGraph checkpoint 使用独立 SQLite 文件。

## 安装

### Windows

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
Copy-Item backend\.env.example backend\.env
```

### Linux / macOS

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
```

编辑 `backend/.env`，至少设置随机 `JWT_SECRET_KEY`。不要提交 `.env`、数据库、日志或真实密钥。

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## 环境配置

| 变量 | 说明 |
|---|---|
| `JWT_SECRET_KEY` | JWT 签名密钥，至少 32 位，必须替换示例值 |
| `ENVIRONMENT` | `development` / `test` / `production`；生产模式启动前会执行安全配置校验 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | access token 有效期，默认 30 分钟 |
| `REFRESH_TOKEN_EXPIRE_DAYS` | refresh token 有效期，默认 7 天 |
| `DATABASE_URL` | 默认使用 `backend/data/medical.db`（绝对路径）；MySQL 使用 `mysql+aiomysql://...` |
| `CHECKPOINT_DATABASE_URL` | LangGraph SQLite checkpoint 文件，默认 `backend/app/agent/checkpoints/langgraph.sqlite` |
| `DB_ECHO` | SQL 日志开关，默认关闭，避免输出健康数据 |
| `ACCESS_LOG` | HTTP 访问日志开关，默认关闭，避免记录含用户名的请求路径 |
| `CORS_ORIGINS` | 允许的前端来源，多个地址用英文逗号分隔 |
| `MAX_REQUEST_BYTES` | 请求体上限，默认 6MB（为 multipart 上传头预留空间） |
| `MAX_IMAGE_BYTES` | 图片上限，默认 5MB |
| `UPLOAD_DIR` | 上传目录，默认 `backend/uploads` |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` / `DEEPSEEK_MODEL` | Agent 对话模型 |
| `MIMO_API_KEY` / `MIMO_BASE_URL` / `MIMO_MODEL` | 饮食图片识别 |
| `WECHAT_APPID` / `WECHAT_SECRET` | 微信登录、运动和订阅消息 |
| `WECHAT_REMINDER_TEMPLATE_ID` | 微信订阅消息模板 ID；小程序须上报实际授权结果 |
| `WECHAT_REMINDER_ENABLED` | 是否启用每分钟提醒调度，默认关闭 |
| `INTERNAL_API_TOKEN` | 手动触发内部提醒任务所需的随机令牌 |
| `LOGIN_MAX_ATTEMPTS` / `LOGIN_BLOCK_SECONDS` | 进程内登录失败锁定参数 |
| `AI_MAX_REQUESTS` / `AI_RATE_WINDOW_SECONDS` | 每用户 AI 对话限流，默认 20 次/分钟 |
| `AI_REQUEST_TIMEOUT_SECONDS` | AI 整轮请求超时，默认 120 秒 |
| `VISION_MAX_REQUESTS` / `VISION_RATE_WINDOW_SECONDS` | 每用户识图限流，默认 10 次/分钟 |
| `VISION_REQUEST_TIMEOUT_SECONDS` | 识图请求超时，默认 60 秒 |
| `DATABASE_SCHEMA_MODE` | `legacy`（默认，原有 SQLite/MySQL 表结构）或 `tangkang`（预置 tk_* schema） |

微信或模型密钥未配置时，相关接口会返回明确错误，不影响健康检查。

## TangKang 数据库模式

`DATABASE_SCHEMA_MODE=tangkang` 用于连接已经由交付 SQL 初始化好的 `tangkang` MySQL 数据库：

```dotenv
DATABASE_SCHEMA_MODE='tangkang'
DATABASE_URL='mysql+aiomysql://tk_app:<strong-password>@127.0.0.1:3306/tangkang?charset=utf8mb4'
```

- 应用账号必须是 `tk_app` 等最小权限账号，**禁止 root/admin/sa**。
- 应用**不会**执行 `CREATE TABLE`、`ALTER TABLE`、`drop_all` 或自定义迁移；启动时只校验对象数量并读取必需视图。
- 可选的 `tk_auth_session` 会话表和 `tk_user_wechat` 微信映射表由 DBA 使用 `backend/scripts/sql/` 下对应 SQL 一次性创建；未应用时相应接口会报数据库错误。当前对象数校验期望 39 张表（37 张交付表 + 会话表 + 微信映射表）。
- 连接设置 `utf8mb4` 和会话时区 `+08:00`，使用 autocommit；存储过程自身管理事务，外层不再包事务。
- 血糖新增调用 `sp_record_glucose`；`status` 与 `tk_glucose_daily_stat` 由触发器维护，应用不直接写。
- 当前已接入：
  - 注册/登录/资料/改密，`/health`、`/ready`
  - 首页概览 `v_user_overview`
  - 血糖新增/列表/趋势/统计/修改/软删除（新增走 `sp_record_glucose`）
  - 用药方案、提醒计划、今日任务、服药打卡、30 天依从率（`sp_generate_medication_logs`）
  - 饮食记录、食物库查询、营养日汇总（`sp_add_diet_item`）
  - 运动记录与日汇总（热量由数据库生成列计算）
  - 亲友绑定/确认/权限/解除和授权范围摘要（`sp_bind_family`）
  - 消息中心、健康报告生成与查看（`sp_generate_health_report`）
  - AI 对话、会话历史、删除和回答反馈；消息写入 `tk_ai_session`/`tk_ai_message`，对话上下文由独立的 SQLite checkpoint 保存
  - 知识中心文章/收藏、今日贴士、Banner、AI 常见问题、系统字典、意见反馈
  - 积分与每日签到（`sp_daily_checkin`）、优惠券列表/领取（`sp_receive_coupon`）、钱包与订单只读查询
  - 血糖仪/手环等设备绑定、修改和解绑
  - 用户偏好设置、健康目标增删改查
  - 微信一键登录 `POST /login/wechat`：用 `wx.login` 的 code 换取 openid，首次登录自动创建并绑定账号（无需手机号授权）；微信手机号授权登录 `POST /login/wechat-phone`：用 `getPhoneNumber` 的 code 换取手机号，可登录已有手机号账号并同时绑定 openid
  - 管理端（`X-Internal-Token`）：文章、Banner、贴士、FAQ、字典、优惠券模板维护，反馈回复和操作日志查询
- 订单支付接口**未开放**：必须接入并校验真实支付渠道回调后才能扣款，不能仅凭请求参数把订单标记为已支付。
- 管理端位于 `/admin/*`，只接受 `X-Internal-Token`。该令牌绝不能下发到小程序或公开前端；管理操作会写入 `tk_operation_log`。
- 当前未接入：复诊、手表明细。微信身份保存在独立的 `tk_user_wechat` 表（`openid` 唯一，`unionid` 可选），不修改 `tk_user`；登录页默认「微信一键登录」走 `wx.login` + `POST /login/wechat`，未绑定 openid 时自动创建账号（`wx_` 前缀占位手机号，资料接口不展示），无需手机号授权，开发者工具与真机均可用；「使用微信手机号快捷登录」走 `getPhoneNumber` + `POST /login/wechat-phone`，可登录已有手机号账号并绑定 openid，但要求已认证的小程序主体，真实授权只能在微信环境/真机联调。登录会同时签发 30 分钟 access token 和 refresh token；refresh token 只以哈希存储于 `tk_auth_session`，支持轮换、重放拒绝、退出撤销和改密全端下线。
- 交接 SQL 含 `DROP TABLE`，只能用于可清空的开发/演示库；生产环境不要重复导入。

## 数据库初始化与迁移

`backend/run.py` 和 FastAPI lifespan 都会调用 `initialize_database()`：

1. 新库自动建表。
2. 旧库按当前模型补齐缺失字段和索引。
3. 规范部分历史时段/餐次值并补邀请码过期时间。
4. 兼容最早版本的明文 `password`/整数性别：转换为 bcrypt 与枚举后删除明文列；检测到重复用户名、手机号、openid 或亲友绑定时拒绝启动，避免数据混合。
5. 写入 `schema_migration` 版本，可重复执行。

也可以单独运行：

```bash
python backend/app/db/create_db.py
```

MySQL 账号有权限时会尝试自动建库；生产最小权限账号通常需要 DBA 预先创建数据库。当前迁移器支持补列和索引，不替代完整的 Alembic 类型/约束迁移；生产变更前请备份，并由一个迁移任务独占执行。

## 模型与知识库

智能问答需要自行准备：

- Embedding：`backend/app/agent/embedding_models/BAAI/bge-base-zh-v1___5/`
- Reranker：`backend/app/agent/embedding_models/reranker/`
- 知识库：`backend/app/agent/knowledge_base/` 下的 `.docx`

模型可用 ModelScope 下载。医学指南文档受版权保护，未包含在仓库中。

## 启动

```bash
python backend/run.py
# 也可以：cd backend && python run.py
```

Windows 可双击项目根目录的 `run.bat`。脚本优先使用项目 `.venv`/`venv`、已激活环境，再查找 `py -3`/`python`。

```bash
python backend/run.py --host 0.0.0.0 --port 8000 --reload
python backend/run.py --host 127.0.0.1 --port 8000 --no-reload
```

| 环境变量 | 等效参数 | 默认值 |
|---|---|---|
| `HOST` | `--host` | `0.0.0.0` |
| `PORT` | `--port` | `8000` |
| `RELOAD` | `--reload` / `--no-reload` | `true` |
| `MINIAPP_REQUEST_FILE` | `--request-file` | 未设置 |

只有明确指定小程序 `request.js` 路径时，才同步其中的 `BASE_URL`：

```bash
python backend/run.py --request-file frontend/utils/request.js
```

生产环境应关闭热重载，并在 Nginx/网关终止 HTTPS。

### 小程序前端调用后端

前端请求层位于 `frontend/utils/request.js`，接口目录位于 `frontend/utils/api.js`（对应 TangKang schema 模式路由）。默认后端地址：

```js
// frontend/utils/request.js
const BASE_URL = 'http://127.0.0.1:8000';
```

- **开发者工具本机调试**：保持默认地址即可；`project.config.json` / `project.private.config.json` 已设置 `urlCheck: false`，允许请求本地 HTTP 接口。
- **真机调试**：手机与电脑连接同一局域网，将 `BASE_URL` 改为电脑局域网 IP，或启动后端时加 `--request-file frontend/utils/request.js` 自动更新。
- **令牌管理**：登录成功后将 `access_token` / `refresh_token` 存入 `token` / `refreshToken`；普通接口自动附带 `Authorization: Bearer <token>`，遇到 401 时自动调用 `/auth/refresh` 续期并重放原请求，续期失败则清理登录态并跳转登录页。
- **已接入后端的页面**：登录/注册/微信手机号登录、首页（最新血糖 + 今日贴士 + 首页概览 + 科普轮播，轮播图由后端 `/banners` + `/static/banner/*.png` 提供）、血糖记录（新增/列表/编辑/删除）、血糖曲线与日历（`/glucose/stats` 汇总 + `/glucose/trend` 兜底）、饮食分析（记录与列表、编辑/删除、当日营养汇总 `/diet/summary`、食物库搜索 `/diet/foods`、拍照识别：后端视觉模型识别菜品名称/详细配料/分量/营养估算，可修改后确认保存，配料随记录写入 remark 并在列表回显）、运动管理（记录/编辑/删除/历史/建议、运动类型 `/sport/exercises`、今日汇总 `/sport/summary`、微信运动 `/sport/werun`）、用药提醒（方案新增/修改/停药、今日打卡、近 30 天依从率与服药历史、单方案服药记录 `/medicine/plan/{id}/logs`）、健康报告（周报/月报云端生成 `/report/generate`、云端历史 `/report/latest` 与详情 `/report/{id}`，日报仍为本地汇总）、糖宝AI 问答（会话记忆：自动恢复最近会话、续聊、新建/切换/删除/重命名/清空历史会话、搜索会话 `/chat/history?keyword=`、会话列表带最后一条消息预览、助手回复“有用/无用”反馈 `/chat/messages/{id}/feedback`、失败重试、会话失效自动新建恢复、推荐问题快捷提问、长按复制、助手回复 Markdown 富文本渲染 `utils/markdown.js`（标题/加粗/斜体/列表/表格/引用/代码块/行内代码/分割线））、个人资料、健康档案（糖尿病类型字典 `/dictionary/diabetes_type`）、健康计划（血糖目标 + 每日步数目标）、设置（老年模式、通知开关、修改密码 `/user/change-password`、登录设备列表与下线 `/auth/sessions`）、消息中心（已读/全部已读）、意见反馈、我的设备（绑定/重命名/解绑）、连接亲友（联系人增删、邀请码绑定/接受/确认/权限位/解除/共享摘要 `/family/*`、手机号直接绑定 `/family/bind`、旧版绑定列表与解除兜底）、会员中心（概览/签到/积分记录/钱包充值/优惠券与积分兑换/积分商城/订单创建与取消/积分排行，以及数据库版云端福利：`/points/checkin`、`/coupons*`、`/wallet`、`/orders*`）、我的页面（会员等级、未读数、设备）、糖康科普与文章详情/收藏、帮助中心热门问题、退出登录。
- **本机记录同步**：登录成功后（或已登录状态启动小程序时）`frontend/utils/sync.js` 会把本地演示模式的血糖记录按「日期|时间|血糖值|时段」去重上传到后端，成功后清理本机副本；未来时间的记录保留在本机。
- **本地兜底**：未登录时页面保持本地演示模式（`utils/local-db.js` / `utils/content.js`）；已登录但网络/后端不可用时，各页面回退到本地缓存或本地内容，不会白屏。
- **接入注意事项**：
  - 首页科普轮播优先使用后端 `GET /banners` 返回的 `/static/banner/*.png`（已挂载 `/static` 并提供图片），图片加载失败时自动回退到本地封面图。
  - 后端文章只有 6 篇纯文本文章（无封面），前端 `utils/article.js` 会把正文拆成段落并按分类补默认封面；本地旧文章 id（字符串 slug）仍可正常打开，但收藏需在登录后以数字 id 同步到后端。
  - 亲友联系人权限、健康计划中的运动分钟数与饮水杯数后端暂无对应字段，保存在本机；其余字段以后端为准。
  - 健康报告云端接口仅支持周报（1）与月报（2），日报由前端按当日记录汇总。
  - 会员中心同时展示两套账户数据：`/member/*`（本地 JSON 演示账户，用于签到、充值、积分商城下单）与数据库版 `/points`、`/coupons*`、`/wallet`、`/orders*`（只读订单，不提供前端支付）；`/user/info` 与 `/user/profile` 为同一处理函数的别名。
  - 意见反馈图片后端只接受可公开访问的 URL，本地临时图片不会随反馈上传。

糖宝AI 对话说明：未登录时页面顶部提示"本地体验模式"，仅用内置关键词规则回复、不保存记录；登录后进入"已开启对话记忆"模式，调用 `POST /chat` 并由后端 `tk_ai_session`/`tk_ai_message` + SQLite checkpoint 保存上下文，重新进入页面会自动载入最近一次会话。页面能力：
- 空对话时展示推荐问题，点击直接提问；消息气泡支持长按复制，助手回复下方可复制或点“有用/无用”反馈。
- 提问失败时错误气泡保留原问题并提供「重新提问」；若历史会话已失效（404）自动新建会话重试一次；限流/超时/网络异常分别给出对应提示。
- 顶部「历史」面板支持搜索标题或对话内容（`GET /chat/history?keyword=`，输入防抖）、加载更多分页、重命名（`PUT /chat/history/{ref}`）、删除单条（`DELETE /chat/history/{ref}`）与清空全部（`DELETE /chat/history`）。

## 健康检查与文档

- 存活/基础健康检查：`http://127.0.0.1:8000/health`
- 就绪检查：`http://127.0.0.1:8000/ready`，同时检查业务库、schema 版本、JWT 配置和 checkpoint 可读写
- Swagger：`http://127.0.0.1:8000/docs`
- OpenAPI：`http://127.0.0.1:8000/openapi.json`

容器编排建议使用 `/health` 做存活探针、`/ready` 做就绪探针。

## API 约定

### 认证

除 `/health`、注册、登录、刷新令牌等公开接口外，业务接口使用：

```http
Authorization: Bearer <access_token>
```

`POST /auth/refresh` 使用 refresh token 轮换；`POST /auth/logout` 撤销指定的 refresh 会话。TangKang 模式下 access token 是无状态的，退出后最长 30 分钟自然过期；legacy 模式还会将当前 access token 加入黑名单。改密会撤销全部 refresh 会话，并使旧 access token 因密码指纹不匹配而失效。

TangKang 会话管理：

```http
GET /auth/sessions
DELETE /auth/sessions/{session_id}
```

### 健康记录

四类记录新增接口支持可选历史时间字段：

- 血糖：`record_time`
- 饮食：`meal_time`
- 运动：`sport_time`
- 用药：`take_time`

时间不能晚于当前时间。列表统一支持：

```http
GET /glucose/list?start=2026-11-01&end=2026-11-30&page=1&page_size=20
```

返回 `{items, total, page, page_size}`。为兼容旧小程序，同时保留 `data` 别名；新前端应使用 `items`。

### 血糖设备 CSV 导入

```http
GET /glucose/import/template.csv
POST /glucose/import/csv?source=libre
```

上传 UTF-8/GB18030 编码、最大 5MB、最多 5000 行的 CSV。推荐列为 `record_time,glucose_value,measure_period,source_record_id`；也接受常见中文列名，以及分开的 `date,time` 列。时段统一为 `空腹/餐前/餐后2h/睡前/随机`，血糖范围为 0.1–33.3 mmol/L。

文件会先整体校验，任何无效行都会拒绝整份导入；设备 ID 用于跨次导入去重，没有设备 ID 时按时间、数值、时段生成稳定指纹。`source` 用于标明设备/文件来源。历史导入不可晚于当前时间。

### Android 手表 / Health Connect

Android 客户端在用户明确授权后，从 Health Connect 读取用户选定的数据类型，再用当前用户的 Bearer token 上传：

```http
POST /wearables/health-connect/sync
GET /wearables/health-connect/status
GET /wearables/health-connect/summary?days=30
GET /wearables/health-connect/records?record_type=heart_rate&page=1
DELETE /wearables/health-connect/data
```

同步批次最多1000条；记录类型支持 `steps_daily`（每日聚合整数）、`heart_rate`（bpm）、`sleep`（小时及起止时间）、`weight`（kg）、`active_calories_daily`（每日聚合 kcal）。每条记录需提供 Health Connect `external_id` 和带时区的 RFC3339 时间。后端按用户、类型和设备 ID 幂等去重，不接收客户端提供的用户名，也不保存 Health Connect 访问令牌。

**当前仓库只有后端，没有 Android 客户端。** 要真正读取手表数据，还需开发原生 Android/Flutter 客户端，实现 Health Connect 权限申请、按日聚合、增量读取、断网重试和用户撤权；应用上架前也需按 Google Play 的 Health Connect 政策申报数据用途。健康数据只用于展示，不用于自动诊断。

### 体重、血压、睡眠和症状

```http
POST /health/observations
GET /health/observations?kind=weight&start=2026-11-01&end=2026-11-30&page=1
GET /health/observations/trend?kind=blood_pressure&days=30
DELETE /health/observations/{id}
```

`kind` 支持 `weight`（kg）、`blood_pressure`（systolic/diastolic，mmHg）、`sleep`（小时）和 `symptom`（文字）。趋势接口只返回原始测量记录，不做诊断或阈值判断。

### 亲友共享授权

```http
GET /family/care/people
PUT /family/bind/{binding_id}/permissions
GET /family/care/{owner_username}/summary
GET /family/care/{owner_username}/records/{kind}
```

接受邀请码只建立绑定，不会自动开放健康数据。被关注者可通过 `PUT /family/bind/{binding_id}/permissions` 分别授权 `glucose`、`diet`、`sport`、`medicine`、`observations`；默认授权期限为90天，可设置最长一年的到期时间。发送空权限列表可立即撤销，已过期授权也无法继续读取。旧版本已经接受的绑定迁移时保留原摘要权限。

家属端先从 `/family/care/people` 选择被照护人，再按权限加载摘要或明细。首版为只读，不允许家属代替本人标记服药或修改计划；每次查看摘要/明细都会写审计日志。

### 用药计划

```http
POST /medicine/plan
GET /medicine/today
POST /medicine/intake
GET /medicine/adherence?days=7
POST /medicine/subscribe
GET /medicine/reminders
```

`times` 使用 `HH:MM`；`weekly/custom` 必须提供 ISO 星期 `weekdays`（1=周一，7=周日）。DELETE 计划为停用并保留历史流水。

微信订阅消息当前按 `thing1`（药品）、`time2`（服药时间）、`thing3`（剂量/提示）字段发送。订阅接口只接受服务端配置的模板 ID，授权次数最多记 1 次，发送成功后扣减。小程序必须只在 `wx.requestSubscribeMessage` 返回 `accept` 后调用订阅接口；真实的授权/发送结果仍必须在微信环境完成联调。`GET /medicine/reminders` 可查看本人订阅状态和最近发送结果。

计划可选填 `stock_quantity`、`stock_unit`、`low_stock_threshold`。库存跟踪的服药流水需传 `quantity_used`；实际服药记录不会因库存不足而被拒绝，但会返回库存警告。补货使用 `POST /medicine/plan/{id}/stock`，库存概览和变更流水分别见 `GET /medicine/stock`、`GET /medicine/plan/{id}/stock/history`。库存是用户维护的数据，系统不会推断剂量或替用户决定停药。

### 复诊安排

```http
POST /appointments
GET /appointments?status=scheduled
GET /appointments/reminders/due
POST /appointments/{id}/reminder/ack
PUT /appointments/{id}
DELETE /appointments/{id}
```

可设置复诊时间和提前提醒分钟数。`/appointments/reminders/due` 是供客户端轮询的待提醒列表，并非主动推送；客户端展示后调用 ack 确认。若要系统推送通知，需另行配置和联调通知渠道。

### 通知中心

```http
GET /notifications?unread_only=true&page=1&page_size=20
GET /notifications/unread-count
POST /notifications/{id}/read
POST /notifications/read-all
DELETE /notifications/{id}
GET /notifications/preferences
PUT /notifications/preferences
```

后台每分钟同步服药、低库存和复诊事件到站内收件箱，并用幂等键避免重复创建。用户可分别关闭站内通知或微信提醒，设置 IANA 时区和跨午夜免打扰时段；免打扰只影响微信发送，站内提醒仍会保留。复诊通知当前为站内/客户端轮询，不代表系统已主动推送。

### 饮食营养记录

`POST /diet/add`、`PUT /diet/update/{id}` 和 `/diet/list` 支持 `carbohydrate`、`protein`、`fat`、`fiber`、`sugar`（单位均为克）及 `calories`（千卡）。识图接口会尽可能返回这些估算值；模型无法判断时返回 `null`，前端应允许用户核对修改。图像估算值不是实验室检测结果。

### 常吃食物与饮食模板

```http
POST /diet/templates/from-record/{record_id}
GET /diet/templates?search=燕麦&page=1&page_size=20
POST /diet/templates/{template_id}/use
PUT /diet/templates/{template_id}
DELETE /diet/templates/{template_id}
```

模板从用户自己的饮食记录创建，或直接提交营养字段创建。使用模板会新建一条饮食记录，可覆盖餐次、时间和备注；营养数据复制成当次记录快照，之后编辑模板不会修改历史记录。删除模板也不会删除已记录的饮食。

### 健康数据导出

```http
GET /user/export
GET /user/export?start=2026-01-01&end=2026-01-31
```

返回 Excel 兼容 UTF-8 CSV 的 ZIP，包括个人档案、血糖、饮食营养及模板、运动、体重/血压/睡眠/症状观察、历史用药、用药计划/流水、步数和 AI 对话；每个文件只含当前用户数据，导出操作会写入审计日志。日期范围最多 366 天；无日期时导出全量，但最多 10,000 条记录。导出文件属于敏感健康数据，请勿公开分享。

### 就诊 PDF 摘要

```http
GET /reports/visit.pdf
GET /reports/visit.pdf?start=2026-10-01&end=2026-10-31
```

返回适合打印/分享的横向 A4 PDF，默认汇总最近30天，日期范围最多366天。包含每日血糖均值趋势、个性化目标范围、记录来源、用药依从率与计划、饮食/运动、观察记录、用户备注及期间复诊安排；单类明细最多展示最近100条，并标注截断。导出写入审计日志。报告只汇总记录，不提供医疗判断。

### AI 会话

首次 `POST /chat` 不传 `thread_id`，服务端创建会话并返回；后续追问传回同一 `thread_id`。checkpoint 持久化到 SQLite，重启后仍可续接，并保留最近 20 条消息作为上下文。

```http
GET /chat/history                      # 会话列表（含 last_message 最后一条消息摘要）
GET /chat/history?keyword=血糖          # 按会话标题或消息内容搜索
GET /chat/history?thread_id=...
DELETE /chat/history/{session_id_or_thread_id}
PUT /chat/history/{session_id_or_thread_id}   # 请求体 {"title": "新标题"}，重命名会话
DELETE /chat/history                   # 清空当前用户全部会话（同时清理 checkpoint）
POST /chat/messages/{message_id}/feedback     # 请求体 {"feedback": 1|2}
```

### 其他新增接口

- `GET /glucose/stats`、`GET /sport/stats`、`GET /medicine/stats`
- `GET /report/summary?type=day|week|month`
- `GET /sport/steps?days=7`
- `GET/PUT /user/profile`、`POST /user/avatar`、`DELETE /user`（密码或本人微信 code 二次验证）
- `GET /audit/logs`
- `POST /internal/reminders/dispatch`（需要 `X-Internal-Token`）

## 创建演示用户

```bash
python backend/app/db/create_user.py --username demo_user --password "replace-with-local-password"
python backend/app/db/create_user.py --username demo_user --password "replace-with-local-password" --age 30 --gender 1
```

用户名已存在时跳过，不覆盖资料。性别 `1` 男、`0` 女；不提供时记录为未知。

## 命令行对话（可选）

```bash
cd backend && python -m app.agent.workflow
```

按提示输入数据库中的用户名，输入 `exit` 退出。生产/小程序使用应走 FastAPI。

## 测试

测试使用临时 SQLite，不连接真实业务数据库：

```bash
python -m unittest discover -s backend/tests -t backend -v
```

覆盖认证刷新/退出/改密失效、历史补录与分页、CSV 导入去重/校验、观察记录校验/隔离/趋势、饮食营养与模板复用、用户隔离 ZIP/PDF 导出、用药库存/补货、复诊提醒、通知收件箱/免打扰、亲友细分权限/撤销、生产配置预检、AI 限流/超时、会话历史、账号注销以及 SQLite 备份恢复。

人工冒烟脚本位于 `backend/tests/manual/`，其中 `api_smoke.py` 和 `chat_manual.py` 会在 `.env` 指向的数据库注册用户并写入测试记录；`http_manual.py` 会调用正在运行的本机服务。只在明确选择测试数据库后运行：

```bash
python backend/tests/manual/api_smoke.py
python backend/tests/manual/chat_manual.py
python backend/tests/manual/http_manual.py
```

原 `test_api_smoke.py`、`test_chat.py`、`test_http.py` 已归档到 `backend/tests/manual/` 并改名为 `legacy_*.py`，不会被自动测试收集。

## 备份与恢复

备份业务库和 checkpoint：

```bash
python backend/scripts/db_backup.py --keep 7
```

- SQLite 使用在线一致性快照，并执行 `PRAGMA integrity_check`。
- MySQL 使用 `mysqldump --single-transaction`，需安装 MySQL 客户端。
- 每次生成 SHA-256 清单 `manifest_*.json`，默认保留最近 7 组。

恢复前必须停止后端，确认备份清单后执行：

```bash
python backend/scripts/db_restore.py --file backend/backups/medical_YYYYmmdd_HHMMSS.db --checkpoint-file backend/backups/checkpoint_YYYYmmdd_HHMMSS.db --yes
```

SQLite 恢复前会自动保留一份 `*.pre_restore_*` 副本。MySQL 恢复使用 `mysql` 客户端读取 `.sql` 文件。

## 安全与运维

- 生产使用独立最小权限数据库账号，禁止 root。
- 通过反向代理启用 HTTPS，并将备份脚本加入每日定时任务；进程内限流不替代 Redis/网关限流。
- 设置 `ENVIRONMENT=production` 后，应用会拒绝示例/弱 JWT 密钥、MySQL root/admin/sa 账号、SQLite、HTTP/通配符 CORS、SQL echo、访问日志和缺失的 DeepSeek Key；生产启动须加 `--no-reload`。
- 定期演练恢复；日志不得记录 token、健康数据或请求体。
- 更换曾经外泄的微信 Secret、数据库密码和模型 Key。
- 亲友共享和账号注销会处理关联数据；上线前仍需完成隐私政策、短信服务商、内容审核和合规评估。

## 项目结构

```text
backend/
├─ .env / .env.example            # 后端环境变量（.env 不提交）
├─ requirements.txt               # Python 依赖
├─ run.py                         # 启动入口（校验配置、初始化数据库、启动 Uvicorn）
├─ app/
│  ├─ main.py                     # ASGI 入口（app.api.app:app）
│  ├─ api/
│  │  ├─ app.py                   # FastAPI app 工厂与 lifespan
│  │  ├─ common.py                # 通用请求解析与响应辅助
│  │  ├─ dependencies.py          # 认证/数据库依赖（legacy）
│  │  ├─ middleware.py            # CORS、请求大小限制、安全响应头
│  │  ├─ tangkang_dependencies.py # TangKang 认证依赖
│  │  ├─ routes/                  # 按领域拆分的路由
│  │  │  └─ tangkang/             # TangKang tk_* schema 的路由
│  │  └─ schemas/                 # 按领域拆分的 Pydantic 输入模型
│  ├─ agent/                      # LangGraph 智能体
│  │  ├─ workflow.py              # 工作流、健康记录工具与命令行入口
│  │  ├─ checkpoint.py            # SQLite 持久化 saver 生命周期
│  │  ├─ user_context.py          # 用户上下文格式化
│  │  ├─ rag/                     # 检索增强：bm25/vector/rrf/cross_encoder/retrieval/knowledge_base
│  │  ├─ state/                   # LangGraph 状态定义
│  │  ├─ model/                   # LLM 客户端
│  │  ├─ embedding_models/        # 向量/重排模型（大文件，已忽略）
│  │  ├─ knowledge_base/          # 知识库文档（版权文档，已忽略）
│  │  ├─ vector_db/               # Chroma 向量库（已忽略）
│  │  └─ checkpoints/             # LangGraph checkpoint SQLite
│  ├─ config/                     # 配置、JWT、限流、网络与运行时校验
│  ├─ db/
│  │  ├─ models/                  # 按领域拆分的 SQLAlchemy ORM 模型
│  │  ├─ repositories/            # 按领域拆分的数据访问层
│  │  ├─ migrations.py            # 自动建表、补列、索引与版本记录
│  │  ├─ create_db.py             # 初始化/校验数据库（命令行）
│  │  ├─ create_user.py           # 幂等创建演示用户（命令行）
│  │  └─ tangkang.py              # TangKang MySQL 连接与存储过程访问
│  └─ services/                   # 导入/导出、报告、微信、通知等应用服务
├─ database/
│  └─ tangkang_db_v2/             # TangKang 核心版 v2 数据库 SQL 与设计文档
├─ scripts/                       # 数据库备份/恢复与补充 SQL
├─ tests/                         # 自动化测试
│  └─ manual/                     # 会连接配置数据库的手工冒烟脚本
├─ data/                          # 本地 SQLite/Family/Member JSON 运行时数据（已忽略）
├─ uploads/                       # 头像等上传文件（已忽略）
├─ backups/                       # 本地数据库/环境备份（已忽略，切勿提交）
└─ logs/                          # 本地日志（已忽略，注意脱敏）
frontend/                         # 微信小程序（糖康智护）
├─ app.js / app.json / app.wxss   # 小程序入口与全局配置
├─ project.config.json            # 微信开发者工具项目配置
├─ pages/                         # 28 个页面（pages/<模块>/<模块>.*）
├─ custom-tab-bar/                # 自定义 Tab Bar
├─ cloudfunctions/                # 云函数（login / aiChat / sendReminder）
├─ utils/                         # 本地数据适配、业务工具、字体子集
├─ images/                        # 图片资源（统一小写英文 snake_case 命名）
└─ styles/                        # 公共样式
docs/                             # 项目文档（专利交底书等）
```

旧路径 `test_api_smoke.py`、`test_chat.py`、`test_http.py` 已归档为 `backend/tests/manual/legacy_*.py`；这些手工脚本可能写入 `backend/.env` 配置的数据库，不应当作自动化单元测试执行。

## 代码风格与注释规范

本项目以**可读性优先**：注释必须提供代码本身看不出的信息（业务约束、并发/事务语义、边界条件与原因），禁止“处理结果”“返回处理结果”“封装后的结果对象”等占位式模板注释。

### 后端（Python / FastAPI）

- **模块 docstring**：说明模块职责、关键约束或主要流程入口。
- **函数/方法 docstring**：采用 Numpy 风格，包含「摘要 + Parameters + Returns + Raises（按需）」，写清参数类型与含义，以及关键约束。例如：

  ```python
  async def record_intake(plan_id: int, quantity_used: float | None = None) -> dict | None:
      """记录一次服药并联动库存与站内通知。

      并发说明：同一计划的库存流水通过唯一键兜底，冲突时返回 None 由调用方提示重试。

      Parameters
      ----------
      plan_id : int
          用药计划主键。
      quantity_used : float | None
          本次消耗数量；None 表示该计划不跟踪库存。

      Returns
      -------
      dict | None
          成功返回服药流水；并发唯一键冲突返回 None。

      Raises
      ------
      HTTPException
          计划不存在返回 404；扣减后库存不足会记录告警但仍允许服药。
      """
  ```

- **函数拆分**：单个函数尽量不超过 100 行并保持单一职责；路由函数只做参数校验、限流、权限与调用服务，复杂流程拆为模块级私有函数（`_xxx`），多分支映射优先用字典表或辅助函数。
- **行内注释**：解释“为什么”，重点标注事务边界与补偿（如存储过程 autocommit 失败后补偿 DELETE）、幂等冲突回滚重试、库存归零告警、越界裁剪、手写 SQL 标识符白名单、时间区间半开等非显而易见逻辑。

### 前端（微信小程序 JavaScript）

- **文件头注释**：说明页面/工具模块的职责与数据来源（远程接口、本地缓存回退等）。
- **函数 JSDoc**：统一使用「摘要 + `@param {类型} 名称 说明` + `@returns {类型} 说明`」，注明真实语义与异常/兜底行为。例如：

  ```javascript
  /**
   * 规范化时段名称：把历史别名统一为页面使用的标准写法
   *
   * @param {string} period 后端或页面传入的时段名称
   * @returns {string} 标准时段名；入参为空时回退为「随机」
   */
  ```

- **异步方法**：标注 `Promise<T>` 及 resolve 内容；无返回值的异步流程写作 `@returns {Promise<void>} 无返回值；<完成后做了什么>`。
- **事件处理函数**：确实无返回值的写作 `@returns {void} 无返回值`，不沿用“封装后的结果对象”等模板表述。

### 可读性自查

新增或修改代码后可运行审计脚本检查占位注释、缺失 docstring、超长函数与长函数缺少行内注释：

```bash
python backend/scripts/readability_audit.py            # 列出问题明细
python backend/scripts/readability_audit.py --summary  # 按规则汇总数量
python backend/scripts/readability_audit.py --strict   # 存在问题时返回非零退出码，可用于 CI
```

规则说明：`PY-PLACEHOLDER` / `JS-PLACEHOLDER`（模板化占位注释）、`PY-MODULE-DOC`（模块 docstring）、`PY-MISSING-DOC`（函数 docstring）、`PY-LONG`（超过 100 行的函数）、`PY-NO-INLINE`（≥25 行但没有行内注释的 Python 函数，提示级）。前五类应保持为 0；`PY-NO-INLINE` 仅作建议，单独计入“提示”，不影响问题总数与 `--strict` 退出码。

前端语法与静态检查可配合使用：

```bash
node --check frontend/utils/request.js      # 任意前端 JS 文件语法检查
node .workbuddy/static_audit.js             # 前端静态体检
```

## 团队协作与分支约定

仓库按团队职责拆分长期分支。各团队在自己的分支上开发，完成后通过 Pull Request 合入 `main`；`main` 始终保留可运行、可部署的稳定版本。

| 分支 | 主要负责团队 | 主要目录 / 内容 |
| --- | --- | --- |
| `main` | 项目负责人（集成） | 稳定主分支，只接受经过验证的合并，不直接在上面做日常开发 |
| `backend` | 后端团队 | `backend/app/api/`、`backend/app/services/`、`backend/app/config/`、`backend/run.py` 等接口与业务逻辑 |
| `frontend` | 前端 / 小程序团队 | `frontend/` 下页面、组件、样式、`utils/`、`cloudfunctions/` 及小程序配置 |
| `database` | 数据库团队 | `backend/database/`（建表、存储过程、视图、种子数据）、`backend/scripts/sql/`、`backend/app/db/` 中与库表结构 / 迁移相关的改动 |
| `knowledge-base` | 知识库 / 智能体团队 | `backend/app/agent/`（`rag/`、`workflow.py`、`knowledge_base/`、`embedding_models/` 等）、知识文档与检索配置 |

协作流程建议：

1. 首次拉取后切到本团队分支：`git checkout backend`（或 `frontend` / `database` / `knowledge-base`）。
2. 开发前先同步主干，减少后期冲突：`git pull origin main`，再合并进自己的分支并推送。
3. 每次提交只包含本团队职责范围内的改动；跨目录改动提前在群里说明，由相关负责人一起评审。
4. 功能完成后在 GitHub 上向 `main` 发起 Pull Request，描述改动内容与验证方式，至少 1 人评审后再合并。
5. 合并后其他团队及时执行 `git pull origin main` 并合并到自己的分支，保持各分支与主干同步。

数据库结构、接口字段等跨团队约定发生变更时，请先在 `main` 上更新文档或接口说明，再同步到各团队分支。

## 许可证

[MIT License](LICENSE)
