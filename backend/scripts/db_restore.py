"""数据库恢复工具。恢复前必须停止后端，并显式传入 --yes。"""

from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy.engine import URL, make_url

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def sqlite_path(database_url: str) -> Path:
    """SQLite路径。

    参数：
        database_url (str)：数据库地址。

    返回：
        Path：SQLite路径的结果。

    异常：
        ValueError：目标不是持久化 SQLite 数据库。
    """
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise ValueError("目标不是持久化 SQLite 数据库")
    path = Path(url.database)
    return path if path.is_absolute() else Path.cwd() / path


def _verify_sqlite(path: Path) -> None:
    """验证SQLite。

    参数：
        path (Path)：路径。

    返回：
        无返回值。

    异常：
        RuntimeError。
        RuntimeError：运行环境或状态异常时抛出。
    """
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()
    finally:
        connection.close()
    if not result or result[0] != "ok":
        raise RuntimeError(f"SQLite 文件完整性检查失败: {path.name}")


def restore_sqlite(source: Path, target: Path) -> Optional[Path]:
    """恢复SQLite。

    参数：
        source (Path)：来源。
        target (Path)：参数 target。

    返回：
        Optional[Path]：变量 pre_restore 的值。

    异常：
        FileNotFoundError。
        ValueError：备份文件与目标数据库不能相同。
    """
    if not source.is_file():
        raise FileNotFoundError(source)
    if source.resolve() == target.resolve():
        raise ValueError("备份文件与目标数据库不能相同")
    _verify_sqlite(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    pre_restore = None
    if target.exists() and target.stat().st_size > 0:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        pre_restore = target.with_name(f"{target.stem}.pre_restore_{stamp}{target.suffix}")
        shutil.copy2(target, pre_restore)
        _verify_sqlite(pre_restore)
    source_connection = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    target_connection = sqlite3.connect(target)
    try:
        source_connection.backup(target_connection)
    finally:
        target_connection.close()
        source_connection.close()
    _verify_sqlite(target)
    return pre_restore


def _mysql_command(binary: str, url: URL) -> tuple[list[str], dict]:
    """MySQLcommand。

    参数：
        binary (str)：参数 binary。
        url (URL)：地址。

    返回：
        tuple[list[str], dict]：MySQLcommand的结果。
    """
    command = [
        binary,
        "--host",
        url.host or "127.0.0.1",
        "--port",
        str(url.port or 3306),
        "--user",
        url.username or "root",
        "--default-character-set=utf8mb4",
    ]
    if url.database:
        command.append(url.database)
    env = os.environ.copy()
    if url.password:
        env["MYSQL_PWD"] = url.password
    return command, env


def restore_mysql(database_url: str, source: Path) -> None:
    """恢复MySQL。

    参数：
        database_url (str)：数据库地址。
        source (Path)：来源。

    返回：
        无返回值。

    异常：
        ValueError：目标不是 MySQL 数据库。
        RuntimeError：未找到 mysql 客户端，请安装 MySQL 客户端。
        RuntimeError：mysql 恢复执行失败，请检查数据库连接和权限。
        RuntimeError：运行环境或状态异常时抛出。
        ValueError：参数取值不合法时抛出。
    """
    url = make_url(database_url)
    if url.get_backend_name() != "mysql" or not url.database:
        raise ValueError("目标不是 MySQL 数据库")
    binary = shutil.which("mysql")
    if not binary:
        raise RuntimeError("未找到 mysql 客户端，请安装 MySQL 客户端")
    command, env = _mysql_command(binary, url)
    with source.open("rb") as input_file:
        process = subprocess.run(command, stdin=input_file, stderr=subprocess.PIPE, env=env, check=False)
    if process.returncode != 0:
        raise RuntimeError("mysql 恢复执行失败，请检查数据库连接和权限")


def main() -> None:
    """程序入口。

    返回：
        无返回值。

    异常：
        ValueError。
        ValueError：参数取值不合法时抛出。
    """
    from app.config.config import settings

    parser = argparse.ArgumentParser(description="恢复业务数据库和 LangGraph checkpoint")
    parser.add_argument("--file", required=True, help="业务数据库备份文件（.db/.sql）")
    parser.add_argument("--database-url", default=settings.DATABASE_URL)
    parser.add_argument("--checkpoint-file", help="可选 checkpoint 备份文件")
    parser.add_argument("--checkpoint-url", default=settings.CHECKPOINT_DATABASE_URL)
    parser.add_argument("--yes", action="store_true", help="确认恢复，会覆盖目标数据库")
    args = parser.parse_args()
    if not args.yes:
        parser.error("恢复会覆盖数据库，请停止服务后显式添加 --yes")

    backend = make_url(args.database_url).get_backend_name()
    source = Path(args.file)
    if backend == "sqlite":
        pre_restore = restore_sqlite(source, sqlite_path(args.database_url))
        print(f"业务数据库已恢复：{sqlite_path(args.database_url)}")
        if pre_restore:
            print(f"恢复前副本：{pre_restore}")
    elif backend == "mysql":
        restore_mysql(args.database_url, source)
        print("MySQL 业务数据库已恢复")
    else:
        raise ValueError(f"不支持的数据库类型: {backend}")

    if args.checkpoint_file:
        checkpoint_source = Path(args.checkpoint_file)
        pre_restore = restore_sqlite(checkpoint_source, sqlite_path(args.checkpoint_url))
        print(f"checkpoint 已恢复：{sqlite_path(args.checkpoint_url)}")
        if pre_restore:
            print(f"恢复前副本：{pre_restore}")


if __name__ == "__main__":
    main()
