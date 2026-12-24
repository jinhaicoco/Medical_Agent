"""运行环境预检：开发配置保持宽松，生产配置遇到不安全项时快速失败。"""

from urllib.parse import urlparse

from sqlalchemy.engine import make_url

from app.config.config import Settings, settings


def validate_runtime_settings(config: Settings = settings) -> None:
    """校验运行时设置。

    参数：
        config (Settings)：运行配置（含当前用户与会话标识）。

    返回：
        无返回值。

    异常：
        RuntimeError：DATABASE_SCHEMA_MODE 仅支持 legacy 或 tangkang。
        RuntimeError：tangkang 模式要求 DATABASE_URL 指向 MySQL tangkang 数据库。
        RuntimeError：tangkang 模式禁止使用 root/admin/sa，请配置 tk_app 应用账号。
        RuntimeError：ENVIRONMENT 仅支持 development、test 或 production。
        RuntimeError：生产环境必须设置至少32位且非示例值的 JWT_SECRET_KEY。
        RuntimeError：生产环境禁止启用 DB_ECHO，避免在日志中写入健康数据。
        RuntimeError：生产环境默认关闭 ACCESS_LOG，避免请求路径泄露账号信息。
        RuntimeError：生产环境目前要求使用 MySQL；SQLite 仅建议用于开发和单机试用。
        RuntimeError：生产环境禁止使用 root/admin/sa 数据库账号，请配置最小权限专用账号。
        RuntimeError：生产环境 CORS_ORIGINS 必须明确指定 HTTPS 来源，不能使用通配符。
        RuntimeError：生产环境 CORS_ORIGINS 中的每个来源都必须使用 HTTPS。
        RuntimeError：生产环境必须配置 DEEPSEEK_API_KEY 才能启用 AI 问答。
        RuntimeError：启用生产微信提醒时必须配置 WECHAT_APPID、WECHAT_SECRET、WECHAT_REMINDER_TEMPLATE_ID 和 INTERNAL_API_TOKEN。
        RuntimeError：生产 INTERNAL_API_TOKEN 至少需要32位随机值。
        RuntimeError：运行环境或状态异常时抛出。
    """
    environment = config.ENVIRONMENT.strip().lower()
    schema_mode = config.DATABASE_SCHEMA_MODE.strip().lower()
    if schema_mode not in {"legacy", "tangkang"}:
        raise RuntimeError("DATABASE_SCHEMA_MODE 仅支持 legacy 或 tangkang")
    if schema_mode == "tangkang":
        tk_url = make_url(config.DATABASE_URL)
        if tk_url.get_backend_name() != "mysql" or tk_url.database != "tangkang":
            raise RuntimeError("tangkang 模式要求 DATABASE_URL 指向 MySQL tangkang 数据库")
        if (tk_url.username or "").strip().lower() in {"root", "admin", "sa"}:
            raise RuntimeError("tangkang 模式禁止使用 root/admin/sa，请配置 tk_app 应用账号")
    if environment not in {"development", "test", "production"}:
        raise RuntimeError("ENVIRONMENT 仅支持 development、test 或 production")
    if environment != "production":
        return

    secret = config.JWT_SECRET_KEY.strip()
    if len(secret) < 32 or secret.startswith("replace-with-"):
        raise RuntimeError("生产环境必须设置至少32位且非示例值的 JWT_SECRET_KEY")
    if config.DB_ECHO:
        raise RuntimeError("生产环境禁止启用 DB_ECHO，避免在日志中写入健康数据")
    if config.ACCESS_LOG:
        raise RuntimeError("生产环境默认关闭 ACCESS_LOG，避免请求路径泄露账号信息")

    database_url = make_url(config.DATABASE_URL)
    if database_url.get_backend_name() != "mysql":
        raise RuntimeError("生产环境目前要求使用 MySQL；SQLite 仅建议用于开发和单机试用")
    if (database_url.username or "").strip().lower() in {"root", "admin", "sa"}:
        raise RuntimeError("生产环境禁止使用 root/admin/sa 数据库账号，请配置最小权限专用账号")

    origins = config.cors_origins
    if not origins or origins == ["*"]:
        raise RuntimeError("生产环境 CORS_ORIGINS 必须明确指定 HTTPS 来源，不能使用通配符")
    for origin in origins:
        parsed = urlparse(origin)
        if parsed.scheme != "https" or not parsed.netloc:
            raise RuntimeError("生产环境 CORS_ORIGINS 中的每个来源都必须使用 HTTPS")

    if not config.DEEPSEEK_API_KEY.strip():
        raise RuntimeError("生产环境必须配置 DEEPSEEK_API_KEY 才能启用 AI 问答")
    if config.WECHAT_REMINDER_ENABLED:
        required = (
            config.WECHAT_APPID,
            config.WECHAT_SECRET,
            config.WECHAT_REMINDER_TEMPLATE_ID,
            config.INTERNAL_API_TOKEN,
        )
        if any(not value.strip() for value in required):
            raise RuntimeError(
                "启用生产微信提醒时必须配置 WECHAT_APPID、WECHAT_SECRET、"
                "WECHAT_REMINDER_TEMPLATE_ID 和 INTERNAL_API_TOKEN"
            )
        if len(config.INTERNAL_API_TOKEN.strip()) < 32:
            raise RuntimeError("生产 INTERNAL_API_TOKEN 至少需要32位随机值")
