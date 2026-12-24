"""后端启动入口：初始化数据库并启动 FastAPI 服务。"""
import argparse
import asyncio
import logging
import os
import re
import sys
from pathlib import Path

import uvicorn
from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_BASE_URL_PATTERN = re.compile(r"(const\s+BASE_URL\s*=\s*)['\"][^'\"]*['\"]")


def _parse_bool(value: str) -> bool:
    """解析布尔值。

    功能说明：解析布尔值。

    参数：
        value（str）：数值。

    返回：
        bool：函数处理结果。

    异常：
        ValueError：参数取值不合法时抛出。
    """
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"无效的布尔值：{value!r}，请使用 true/false")


def _parse_port(value: str) -> int:
    """解析端口。

    功能说明：解析端口。

    参数：
        value（str）：数值。

    返回：
        int：函数处理结果。

    异常：
        ArgumentTypeError：出现该错误时抛出，具体条件见函数内 raise 语句。
    """
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("端口必须是整数") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("端口必须在 1-65535 之间")
    return port


def _resolve_request_file(value: str) -> Path:
    """解析请求文件。

    功能说明：解析请求文件。

    参数：
        value（str）：数值。

    返回：
        Path：函数处理结果。
    """
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


def _access_host(bind_host: str) -> str:
    """访问主机。

    功能说明：访问主机。

    参数：
        bind_host（str）：绑定主机。

    返回：
        str：函数处理结果。
    """
    if bind_host in {"0.0.0.0", "::"}:
        # 仅在需要展示或同步访问地址时探测局域网 IP。
        from app.config.network import get_lan_ip

        return get_lan_ip()
    return bind_host


def _url_host(host: str) -> str:
    """地址主机。

    功能说明：地址主机。

    参数：
        host（str）：主机。

    返回：
        str：函数处理结果。
    """
    if ":" in host and not host.startswith("["):
        return f"[{host}]"
    return host


def sync_miniprogram_base_url(request_file: Path, host: str, port: int) -> None:
    """在明确指定 request.js 路径时，同步其中的 BASE_URL。"""
    if not request_file.is_file():
        print(f"[提示] 未找到小程序文件：{request_file}，跳过 BASE_URL 同步")
        return

    with request_file.open("r", encoding="utf-8", newline="") as file:
        text = file.read()

    new_url = f"http://{_url_host(host)}:{port}"
    new_text, count = _BASE_URL_PATTERN.subn(
        lambda match: match.group(1) + f"'{new_url}'", text, count=1
    )
    if count == 0:
        print("[提示] request.js 中未匹配到 BASE_URL 定义，跳过自动更新")
        return
    if new_text == text:
        print(f"[IP同步] BASE_URL 已是最新：{new_url}")
        return

    with request_file.open("w", encoding="utf-8", newline="") as file:
        file.write(new_text)
    print(f"[IP同步] 已自动更新 request.js -> {new_url}")


async def initialize_database() -> None:
    """启动前初始化并释放连接池，避免跨 asyncio.run 与 Uvicorn 事件循环复用连接。"""
    from app.db.create_db import create_table
    from app.db.models import engine

    await create_table()
    await engine.dispose()


def _build_parser() -> argparse.ArgumentParser:
    """构建解析器。

    功能说明：构建解析器。

    返回：
        argparse.ArgumentParser（argparseArgumentParser）：函数处理结果。
    """
    parser = argparse.ArgumentParser(description="初始化数据库并启动医疗 Agent 后端")
    parser.add_argument(
        "--host",
        default=os.getenv("HOST", "0.0.0.0"),
        help="监听地址（默认读取 HOST，未设置时为 0.0.0.0）",
    )
    parser.add_argument(
        "--port",
        type=_parse_port,
        default=os.getenv("PORT", "8000"),
        help="监听端口（默认读取 PORT，未设置时为 8000）",
    )
    parser.add_argument(
        "--reload",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="开启/关闭热重载（默认读取 RELOAD，未设置时为 true）",
    )
    parser.add_argument(
        "--request-file",
        "--miniapp-request-file",
        dest="request_file",
        default=os.getenv("MINIAPP_REQUEST_FILE"),
        help="可选：小程序 request.js 路径；指定后才同步 BASE_URL",
    )
    return parser


def main() -> None:
    """程序入口。

    功能说明：程序入口。

    返回：
        无返回值（None）。
    """
    load_dotenv(BACKEND_DIR / ".env")
    parser = _build_parser()
    args = parser.parse_args()

    host = args.host.strip()
    if not host:
        parser.error("监听地址不能为空")

    try:
        reload_enabled = (
            args.reload
            if args.reload is not None
            else _parse_bool(os.getenv("RELOAD", "true"))
        )
    except ValueError as exc:
        parser.error(str(exc))

    from app.config.config import settings
    from app.config.runtime import validate_runtime_settings

    validate_runtime_settings(settings)
    if settings.ENVIRONMENT.strip().lower() == "production" and reload_enabled:
        parser.error("生产环境必须关闭热重载：请使用 --no-reload")

    request_file = (
        _resolve_request_file(args.request_file) if args.request_file else None
    )

    asyncio.run(initialize_database())

    access_host = _access_host(host)
    if request_file is not None:
        sync_miniprogram_base_url(request_file, access_host, args.port)

    local_url = f"http://127.0.0.1:{args.port}"
    access_url = f"http://{_url_host(access_host)}:{args.port}"
    print("=" * 56)
    print(f" 数据库初始化完成，后端服务启动中：{host}:{args.port}")
    print(f" 本机访问：{local_url}")
    print(f" 局域网访问：{access_url}")
    print(f" 健康检查：{local_url}/health")
    print(f" API 文档：{local_url}/docs")
    if access_url != local_url:
        print(" 注意：手机须与电脑连接同一个 Wi-Fi/热点")
    print("=" * 56)

    if reload_enabled:
        # 运行时文件（会话 checkpoint sqlite、日志、数据 JSON）写入会触发 watchfiles 打印
        # “N changes detected” 噪声；热重载本身只关心 .py（uvicorn 默认过滤），这里静默该日志。
        logging.getLogger("watchfiles").setLevel(logging.WARNING)

    uvicorn_kwargs = {
        "host": host,
        "port": args.port,
        "reload": reload_enabled,
        "access_log": settings.ACCESS_LOG,
    }
    if reload_enabled:
        # 显式指定监听目录为 backend，避免 PyCharm 工作目录不同导致热重载失效
        uvicorn_kwargs["reload_dirs"] = [str(BACKEND_DIR)]
        uvicorn_kwargs["reload_excludes"] = ["__pycache__", "*.pyc"]
    uvicorn.run(
        "app.main:app",
        app_dir=str(BACKEND_DIR),
        **uvicorn_kwargs,
    )


if __name__ == "__main__":
    main()
