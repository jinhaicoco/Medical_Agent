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
    """后端运行配置集合。

    字段名大写（如 ``DATABASE_URL``）以便与 .env / 环境变量同名映射；
    小写字段（``vector_dir`` / ``rerank_path``）为本地模型与向量库路径。
    未显式配置的可选项保持空字符串/默认值，由运行时校验决定是否可用。
    """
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

    # 部署相关：CORS 来源、上传与请求体上限、上传目录。
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    MAX_REQUEST_BYTES: int = 6 * 1024 * 1024
    MAX_IMAGE_BYTES: int = 5 * 1024 * 1024
    MAX_GLUCOSE_IMPORT_BYTES: int = 5 * 1024 * 1024
    UPLOAD_DIR: str = str(BACKEND_DIR / "uploads")
    # 登录爆破防护：窗口内失败次数达到上限后封禁指定时长。
    LOGIN_MAX_ATTEMPTS: int = 10
    LOGIN_RATE_WINDOW_SECONDS: int = 60
    LOGIN_BLOCK_SECONDS: int = 900
    # AI / 图片识别接口的配额与超时（进程内滑动窗口限流）。
    AI_MAX_REQUESTS: int = 20
    AI_RATE_WINDOW_SECONDS: int = 60
    AI_REQUEST_TIMEOUT_SECONDS: int = 120
    VISION_MAX_REQUESTS: int = 10
    VISION_RATE_WINDOW_SECONDS: int = 60
    VISION_REQUEST_TIMEOUT_SECONDS: int = 60
    # 科普文章抓取刷新：配额、上游超时与单次最多新增篇数。
    ARTICLE_REFRESH_MAX_REQUESTS: int = 6
    ARTICLE_REFRESH_WINDOW_SECONDS: int = 300
    ARTICLE_REFRESH_TIMEOUT_SECONDS: int = 15
    ARTICLE_REFRESH_MAX_ADD: int = 12
    # 每日自动更新：启用后后端进程每隔指定秒数检查一次，默认每天 6 点后
    # 执行一次抓取，并按本地日期记录，避免同一天重复执行。
    ARTICLE_AUTO_REFRESH_ENABLED: bool = True
    ARTICLE_AUTO_REFRESH_HOUR: int = 6
    ARTICLE_AUTO_REFRESH_POLL_SECONDS: int = 300
    # 当天权威外部源没有新文章时，是否从本地知识库指南中自动整理一篇。
    ARTICLE_AUTO_GENERATE_ENABLED: bool = True
    # 仅当部署在可信反向代理之后才开启，否则 X-Forwarded-For 可被伪造。
    TRUST_PROXY_HEADERS: bool = False

    @property
    def cors_origins(self) -> list[str]:
        """把 ``CORS_ORIGINS`` 解析为来源列表。

        支持三种写法：空串/``*``（返回 ``["*"]``）、JSON 数组
        （``["https://a.com"]``）或逗号分隔字符串；同时去除空白项。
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
