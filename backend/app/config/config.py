"""全局配置模块：从环境变量（.env）读取数据库、服务端口、运行模式等配置项并集中暴露。
"""
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict


# 目录层级：backend/app/config/config.py -> backend/app -> backend -> 项目根目录
BACKEND_DIR = Path(__file__).resolve().parents[2]
APP_DIR = BACKEND_DIR / "app"
load_dotenv(BACKEND_DIR / ".env")


class Settings(BaseSettings):
    """设置类：设置。"""
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 模型服务。未配置时健康检查仍可使用，但对应 AI 接口会返回明确错误。
    MIMO_API_KEY: str = ""
    MIMO_BASE_URL: str = ""
    MIMO_MODEL: str = "mimo-v2.6-flash"
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-chat"

    vector_dir: str = str(APP_DIR / "agent" / "vector_db")
    rerank_path: str = str(APP_DIR / "agent" / "embedding_models" / "reranker")

    # 默认使用随项目交付的 SQLite，MySQL 可通过 DATABASE_URL 切换。
    DATABASE_URL: str = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'data' / 'medical.db').as_posix()}"
    # legacy uses the original SQLAlchemy schema; tangkang uses the delivered tk_* schema.
    DATABASE_SCHEMA_MODE: str = "legacy"
    CHECKPOINT_DATABASE_URL: str = (
        f"sqlite+aiosqlite:///{(APP_DIR / 'agent' / 'checkpoints' / 'langgraph.sqlite').as_posix()}"
    )
    DB_ECHO: bool = False
    ACCESS_LOG: bool = False

    # JWT 密钥必须在 .env 或部署平台中设置；不提供不安全的内置默认值。
    JWT_SECRET_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ENVIRONMENT: str = "development"

    # 微信登录/订阅消息均为可选配置。
    WECHAT_APPID: str = ""
    WECHAT_SECRET: str = ""
    WECHAT_REMINDER_TEMPLATE_ID: str = ""
    WECHAT_REMINDER_ENABLED: bool = False
    INTERNAL_API_TOKEN: str = ""

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    MAX_REQUEST_BYTES: int = 6 * 1024 * 1024
    MAX_IMAGE_BYTES: int = 5 * 1024 * 1024
    MAX_GLUCOSE_IMPORT_BYTES: int = 5 * 1024 * 1024
    UPLOAD_DIR: str = str(BACKEND_DIR / "uploads")
    LOGIN_MAX_ATTEMPTS: int = 10
    LOGIN_RATE_WINDOW_SECONDS: int = 60
    LOGIN_BLOCK_SECONDS: int = 900
    AI_MAX_REQUESTS: int = 20
    AI_RATE_WINDOW_SECONDS: int = 60
    AI_REQUEST_TIMEOUT_SECONDS: int = 120
    VISION_MAX_REQUESTS: int = 10
    VISION_RATE_WINDOW_SECONDS: int = 60
    VISION_REQUEST_TIMEOUT_SECONDS: int = 60
    TRUST_PROXY_HEADERS: bool = False

    @property
    def cors_origins(self) -> list[str]:
        """CORSorigins。

        功能说明：CORSorigins。

        返回：
            list[str]（列表）：函数处理结果。
        """
        value = self.CORS_ORIGINS.strip()
        if value in {"", "*"}:
            return ["*"]
        if value.startswith("["):
            import json

            parsed = json.loads(value)
            return [str(origin).strip() for origin in parsed if str(origin).strip()]
        return [origin.strip() for origin in value.split(",") if origin.strip()]


settings = Settings()
