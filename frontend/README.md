# 糖康智护 - 糖尿病健康管理小程序

一款专为糖尿病患者（特别是老年人）设计的健康管理微信小程序。

## 项目概述

- **技术栈**：微信小程序原生框架（WXML + WXSS + JavaScript）
- **后端**：`../backend`（FastAPI + TangKang MySQL schema），通过 `utils/request.js` / `utils/api.js` 调用；未登录时自动使用本地存储演示数据
- **数据可视化**：Canvas 绘制血糖曲线
- **设计风格**：蓝白配色、平面化、适老化设计（大字体、大按钮、高对比度）

## 功能模块

| 模块 | 说明 | 页面路径 |
|------|------|----------|
| 🏠 首页 | 用户欢迎区、AI入口、应用中心 | `pages/index/index` |
| 🤖 糖宝AI | AI智能问答聊天 | `pages/ai/ai` |
| 🩸 血糖记录 | 血糖录入表单、历史列表 | `pages/blood/blood` |
| 📈 血糖曲线 | Canvas折线图、统计卡片、日历视图 | `pages/curve/curve` |
| 💊 用药提醒 | 药品管理、服用打卡、订阅消息 | `pages/medicine/medicine` |
| 🥗 饮食分析 | 手动录入、拍照识别、GI评估 | `pages/diet/diet` |
| 🏃 运动管理 | 微信步数、手动记录、运动建议 | `pages/sport/sport` |
| 📊 健康报告 | 日/周/月报告汇总 | `pages/report/report` |
| 🧓 老年关怀 | 大字体模式、一键呼叫子女 | `pages/elder/elder` |
| 👤 个人中心 | 登录、设备、会员、服务入口 | `pages/user/user` |
| 💎 会员中心 | 会员等级、成长值与权益 | `pages/vip/vip` |
| 📖 使用指南 | 6 步上手流程与常用入口 | `pages/guide/guide` |
| 📟 我的设备 | 设备绑定、扫码识别、解绑 | `pages/device/add` |
| 🎯 健康计划 | 血糖与生活方式目标管理 | `pages/plan/plan` |
| 📁 健康档案 | 身高体重、BMI、病史档案 | `pages/record/record` |
| ⭐ 我的收藏 | 收藏科普文章并分类查看 | `pages/favorites/favorites` |
| 👨‍👩‍👧 连接亲友 | 家属绑定、共享权限管理 | `pages/family/family` |
| 🔔 消息中心 | 健康、用药与系统消息 | `pages/notice/notice` |
| ⚙️ 设置 | 老年模式、通知、隐私与缓存 | `pages/settings/settings` |
| 👤 个人资料 | 头像、昵称、性别与年龄 | `pages/profile/profile` |
| 📚 糖康科普 | 分类检索、精选与文章详情 | `pages/science/science`、`pages/article/article` |
| 💬 客服中心 | 在线客服、电话与自助服务 | `pages/service/service` |
| ❓ 帮助中心 | 搜索与常见问题解答 | `pages/help/help` |
| ℹ️ 关于我们 | 版本、功能与更新记录 | `pages/about/about` |
| 📄 协议中心 | 用户服务协议与隐私政策 | `pages/agreement/agreement` |
| ✍️ 意见反馈 | 问题类型、图片与提交记录 | `pages/feedback/feedback` |

## 快速开始

### 1. 环境准备

- 安装 [微信开发者工具](https://developers.weixin.qq.com/miniprogram/dev/devtools/download.html)
- 注册微信小程序账号并获取 AppID
- 开通微信云开发

### 2. 配置项目

1. 在 `project.config.json` 中将 `appid` 改为你的小程序 AppID
2. 在 `app.js` 中将 `env: 'your-env-id'` 改为你的云开发环境 ID
3. 在微信开发者工具中打开本项目

### 3. 后端联调

1. 启动后端：在项目根目录执行 `python backend/run.py`（默认监听 `0.0.0.0:8000`）
2. 用微信开发者工具打开 `frontend/` 目录；`project.config.json` 已关闭 `urlCheck`，允许请求 `http://127.0.0.1:8000`
3. 确认 `utils/request.js` 中的 `BASE_URL` 为 `http://127.0.0.1:8000`（真机调试改为电脑局域网 IP，或在启动后端时加 `--request-file frontend/utils/request.js` 自动同步）
4. 在登录页使用手机号 + 密码登录或注册（注册时以手机号作为用户名），登录成功后即可读写后端数据；登录时会把本机演示模式的血糖记录去重上传到后端
5. 已接入后端的页面：登录注册、首页（贴士/概览/轮播）、血糖记录（增删改查）/曲线、饮食分析（记录编辑删除、汇总、食物库搜索、拍照识别）、运动管理（记录编辑删除、类型、汇总、微信运动）、用药提醒（含历史与依从率、单方案服药记录）、健康报告（周/月报云端生成与历史详情）、糖宝 AI（会话记忆、回复反馈、Markdown 富文本渲染）、个人资料、健康档案（字典）、健康计划、设置（修改密码、登录设备管理）、消息中心、意见反馈、我的设备（绑定/重命名/解绑）、连接亲友（邀请码/权限/共享摘要/手机号绑定）、会员中心（钱包/优惠券/商城/订单/排行/云端福利）、我的、糖康科普/文章/收藏、帮助中心热门问题；未登录时这些页面自动使用 `utils/local-db.js` / `utils/content.js` 本地演示数据，方便离线预览界面

接口说明：`utils/request.js` 负责令牌注入、401 自动刷新与统一错误提示；`utils/api.js` 是接口目录与字段映射；`utils/sync.js` 负责登录后把本机血糖记录同步到后端。

### 4. 云开发配置

1. 在微信开发者工具中点击「云开发」按钮
2. 创建以下数据库集合：
   - `users` - 用户信息
   - `blood_sugar` - 血糖记录
   - `medication` - 用药记录
   - `diet_records` - 饮食记录
   - `exercise_records` - 运动记录
   - `ai_conversations` - AI对话记录
   - `reminder_logs` - 提醒日志
3. 上传云函数：
   - `cloudfunctions/login`
   - `cloudfunctions/aiChat`
   - `cloudfunctions/sendReminder`

### 5. Tab Bar 图标

项目使用自定义 Tab Bar，图标位于 `images/tabbar/`：
- `home_gray.png` / `home_blue.png`
- `health_gray.png` / `health_blue.png`
- `profile_gray.png` / `profile_blue.png`

`app.json` 与 `custom-tab-bar/index.js` 中的路径需要保持一致。新增页面（会员、设置、科普等）均为普通页面，通过 `wx.navigateTo` 进入，不占用 Tab Bar。

### 6. 订阅消息配置

用药提醒需要配置订阅消息模板：
1. 在微信公众平台添加订阅消息模板
2. 将模板 ID 填入 `cloudfunctions/sendReminder/index.js` 的 `REMINDER_TEMPLATE_ID`

### 7. AI API 接入

`cloudfunctions/aiChat/index.js` 目前使用 Mock 数据，替换真实 API：
1. 在云函数环境变量中配置 `AI_API_KEY` 和 `AI_API_URL`
2. 取消注释 `callRealAPI` 函数并替换 `callMockAPI`

## 数据库集合权限

所有数据库集合建议设置权限为：**仅创建者可读写**

## 设计规范

- 主色调：蓝色 `#3A7BFF`、`#4A90E2`
- 背景色：浅灰 `#F5F5F5`
- 卡片色：白色 `#FFFFFF`
- 基础字号：18px（老年模式24px）
- 按钮最小高度：80px（老年模式96px+）
- 圆角：12rpx-28rpx

## 项目结构

```
糖康智护/
├── app.js                    # 应用入口
├── app.json                  # 应用配置
├── app.wxss                  # 全局样式
├── project.config.json       # 项目配置
├── sitemap.json              # 站点地图
├── cloudfunctions/           # 云函数
│   ├── login/                # 用户登录
│   ├── aiChat/               # AI对话
│   └── sendReminder/         # 用药提醒
├── pages/                    # 页面
│   ├── index/                # 首页
│   ├── ai/                   # AI问答
│   ├── blood/                # 血糖记录
│   ├── curve/                # 血糖曲线
│   ├── medicine/             # 用药提醒
│   ├── diet/                 # 饮食分析
│   ├── sport/                # 运动管理
│   ├── report/               # 健康报告
│   ├── elder/                # 老年关怀
│   └── user/                 # 个人中心
├── utils/
│   ├── request.js            # 后端请求封装（BASE_URL、token、401 自动刷新）
│   ├── api.js                # 后端接口目录与字段映射
│   ├── sync.js               # 登录后本机血糖记录去重同步
│   ├── local-db.js           # 本地存储适配层（未登录兜底）
│   └── util.js               # 工具函数
└── images/                   # 图片资源
```

## 免责声明

本应用提供的所有健康建议仅供参考，不构成医疗诊断或治疗建议。如有健康问题，请及时就医咨询专业医生。
