# 医疗类智能体

基于 RAG（检索增强生成）和 LangGraph 的医疗类智能问答系统。系统结合医学指南知识库，为患者提供专业、准确的信息。

> **声明**：本项目仅供学习和研究参考，不构成医疗建议。具体诊疗方案请咨询主治医生。

## 系统架构

```
用户输入
  │
  ▼
Query Rewrite（查询重写）
  │  利用 LLM 结合对话历史，将用户问题改写为语义完整的独立查询
  ▼
Hybrid Retrieval（混合检索）
  │  BM25（40%）+ 向量检索（60%）
  │  基于 RRF（倒数排名融合）合并结果
  ▼
Rerank（重排序）
  │  使用 bge-reranker-base 交叉编码器，取 Top-5
  ▼
LLM 回答生成
  │  DeepSeek 模型，基于检索到的参考资料生成回答
  ▼
历史记录持久化
     存入 MySQL 数据库
```

**技术栈**：LangChain + LangGraph + ChromaDB + SQLAlchemy + DeepSeek API

## 前置条件

- Python 3.11+
- MySQL 数据库
- DeepSeek API Key（[申请地址](https://platform.deepseek.com/)）

## 安装

1. 克隆仓库

```bash
git clone <仓库地址>
cd 医疗类智能体
```

2. 安装依赖

```bash
pip install -r requirements.txt
```

3. 下载模型

本项目需要以下模型，可通过 ModelScope 下载：

- **Embedding 模型**：[BAAI/bge-base-zh-v1.5](https://modelscope.cn/models/BAAI/bge-base-zh-v1.5)
- **Reranker 模型**：[BAAI/bge-reranker-base](https://modelscope.cn/models/BAAI/bge-reranker-base)

下载完成后将模型放置到对应目录：

```
Agent/embedding_models/bge-base-zh-v1.5/
Agent/embedding_models/reranker/models/BAAI--bge-reranker-base/snapshots/master/
```

也可以修改 `Agent/embedding_models/pull_model.py` 中的路径后运行下载脚本。

## 配置

1. 复制环境变量模板

```bash
cp .env.example .env
```

2. 编辑 `.env`，填入实际值

| 变量 | 说明 |
|---|---|
| `MIMO_API_KEY` | MIMO 平台 API Key |
| `MIMO_BASE_URL` | MIMO API 地址 |
| `MIMO_MODEL` | MIMO 模型名称 |
| `PADDLEOCR_TOKEN` | PaddleOCR Token |
| `DEEPSEEK_API_KEY` | DeepSeek API Key |
| `DEEPSEEK_BASE_URL` | DeepSeek API 地址 |
| `DEEPSEEK_MODEL` | DeepSeek 模型名称 |
| `DATABASE_URL` | MySQL 异步连接串 |

3. 创建数据库表

```bash
python DB/create_db.py
```

4. 添加测试用户数据

编辑 `DB/add_data.py` 中的用户信息后运行：

```bash
python DB/add_data.py
```

## 使用

确保 MySQL 已启动，模型已下载，`.env` 已配置，然后运行：

```bash
python Agent/agent.py
```

系统会提示输入 `user_id`（需为数据库中已存在的用户），之后即可开始对话。输入 `exit` 退出。

首次运行时，系统会自动：
- 加载知识库文档
- 构建 ChromaDB 向量库（后续运行会直接加载已有向量库）

## 项目结构

```
├── Agent/
│   ├── agent.py                  # 主程序入口，LangGraph 工作流定义
│   ├── model/
│   │   └── LLM.py                # LLM 模型初始化（DeepSeek）
│   ├── RAG/
│   │   ├── define_rag.py         # 文档加载、分块、Embedding、向量库初始化
│   │   ├── Retrieval.py          # 查询重写与知识检索节点
│   │   ├── VectorRetriever.py    # 向量检索器
│   │   ├── BM25Retriever.py      # BM25 关键词检索器
│   │   ├── RRF.py                # 倒数排名融合（混合检索）
│   │   └── CrossEncoder.py       # 交叉编码器重排序
│   ├── State/
│   │   └── langgraph_State.py    # LangGraph 状态定义
│   └── vector_db/                # ChromaDB 向量库（运行时生成）
├── config/
│   └── config.py                 # 配置管理（Pydantic Settings）
├── DB/
│   ├── define_db.py              # 数据库模型定义（SQLAlchemy）
│   ├── create_db.py              # 建表脚本
│   └── add_data.py               # 测试数据脚本
├── .env.example                  # 环境变量模板
├── requirements.txt              # Python 依赖
├── LICENSE                       # MIT 许可证
└── README.md                     # 项目说明
```

## 知识库说明

`Agent/知识库文档/` 目录下的医学指南文档受版权保护，未包含在本仓库中。如需使用，请自行获取文档并放置到该目录：



## 许可证

[MIT License](LICENSE)
