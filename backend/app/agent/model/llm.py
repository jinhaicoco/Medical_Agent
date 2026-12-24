"""智能体大模型（LLM）客户端初始化模块：根据配置创建并暴露用于 LangGraph 工作流调用的大模型实例。
"""
from langchain_openai import ChatOpenAI
from app.config.config import settings

llm=ChatOpenAI(
    api_key=settings.DEEPSEEK_API_KEY,
    base_url=settings.DEEPSEEK_BASE_URL,
    model=settings.DEEPSEEK_MODEL,
    temperature=0.0,
    timeout=30,
    max_tokens=2048
)

rewrite_llm=ChatOpenAI(
    api_key=settings.DEEPSEEK_API_KEY,
    base_url=settings.DEEPSEEK_BASE_URL,
    model=settings.DEEPSEEK_MODEL,
    temperature=0.0,
    timeout=30,
    max_tokens=256
)