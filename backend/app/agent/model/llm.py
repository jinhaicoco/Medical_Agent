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