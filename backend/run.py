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

    参数：
        value (str)：字段值。

    返回：
        bool：固定返回的布尔结果。

    异常：
        ValueError。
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

    参数：
        value (str)：字段值。

    返回：
        int：变量 port 的值。

    异常：
        ArgumentTypeError：端口必须是整数。
        ArgumentTypeError：端口必须在 1-65535 之间。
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

    参数：
        value (str)：字段值。

    返回：
        Path：`resolve` 的返回结果。
    """
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


def _access_host(bind_host: str) -> str:
    """访问主机。

    参数：
        bind_host (str)：绑定主机。

    返回：
        str：`get_lan_ip` 的返回结果。
    """
    if bind_host in {"0.0.0.0", "::"}:
        # 仅在需要展示或同步访问地址时探测局域网 IP。
        from app.config.network import get_lan_ip

        return get_lan_ip()
    return bind_host


def _url_host(host: str) -> str:
    """地址主机。

    参数：
        host (str)：主机。

    返回：
        str：变量 host 的值。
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


def _enable_reliable_windows_reload() -> None:
    """修复 Windows 下 uvicorn 热重载偶发卡在 “Reloading...” 的问题。

    uvicorn 在 Windows 通过向子进程发送 CTRL_C_EVENT 触发重启；当后端运行在
    无控制台的后台环境（脚本、任务计划、部分 IDE 运行窗口）时，该事件无法送达，
    父进程会一直阻塞在 process.join()，新代码不会生效。这里改用 terminate 结束
    子进程再拉起新进程，与 Linux/macOS 行为一致。
    """
    if sys.platform != "win32":
        return
    try:
        from uvicorn.supervisors import basereload as baseload
    except ImportError:  # pragma: no cover - 兼容旧版 uvicorn 的模块名
        try:
            from uvicorn.supervisors import baseload  # type: ignore
        except ImportError:
            return
    base_reload = getattr(baseload, "BaseReload", None)
    get_subprocess = getattr(baseload, "get_subprocess", None)
    default_restart = getattr(base_reload, "restart", None)
    if base_reload is None or get_subprocess is None or default_restart is None:
        return
    if getattr(default_restart, "_tk_patched", False):
        return

    def _restart(self) -> None:
        """结束旧子进程并启动新子进程。"""
        if getattr(self, "process", None) is not None:
            self.process.terminate()
            self.process.join()
        self.process = get_subprocess(
            config=self.config,
            target=self.target,
            sockets=self.sockets,
        )
        self.process.start()

    _restart._tk_patched = True
    base_reload.restart = _restart


def _build_parser() -> argparse.ArgumentParser:
    """构建解析器。

    返回：
        argparse.ArgumentParser：变量 parser 的值。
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

    返回：
        无返回值。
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
        _enable_reliable_windows_reload()
    uvicorn.run(
        "app.main:app",
        app_dir=str(BACKEND_DIR),
        **uvicorn_kwargs,
    )


if __name__ == "__main__":
    main()
