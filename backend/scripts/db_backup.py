"""数据库冷备份工具，支持 SQLite 在线快照和 MySQL mysqldump。"""

from __future__ import annotations

import argparse
import hashlib
import json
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
        Path：变量 path 的值。

    异常：
        ValueError：备份目标不是持久化 SQLite 数据库。
    """
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise ValueError("备份目标不是持久化 SQLite 数据库")
    path = Path(url.database)
    if not path.is_absolute():
        path = Path.cwd() / path
    return path


def _sha256(path: Path) -> str:
    """SHA256。

    参数：
        path (Path)：路径。

    返回：
        str：`hexdigest` 的返回结果。
    """
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sqlite_integrity(path: Path) -> None:
    """SQLiteintegrity。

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
        raise RuntimeError(f"SQLite 完整性检查失败: {path.name}")


def backup_sqlite(source: Path, target: Path) -> None:
    """备份SQLite。

    参数：
        source (Path)：来源。
        target (Path)：参数 target。

    返回：
        无返回值。

    异常：
        FileNotFoundError。
    """
    if not source.is_file():
        raise FileNotFoundError(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    source_connection = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    target_connection = sqlite3.connect(target)
    try:
        source_connection.backup(target_connection)
    finally:
        target_connection.close()
        source_connection.close()
    _sqlite_integrity(target)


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


def backup_mysql(database_url: str, target: Path) -> None:
    """备份MySQL。

    参数：
        database_url (str)：数据库地址。
        target (Path)：参数 target。

    返回：
        无返回值。

    异常：
        ValueError：备份目标不是 MySQL 数据库。
        RuntimeError：未找到 mysqldump，请安装 MySQL 客户端。
        RuntimeError：mysqldump 执行失败，请检查数据库连接和客户端权限。
        RuntimeError：mysqldump 输出为空。
        RuntimeError：运行环境或状态异常时抛出。
        ValueError：参数取值不合法时抛出。
    """
    url = make_url(database_url)
    if url.get_backend_name() != "mysql" or not url.database:
        raise ValueError("备份目标不是 MySQL 数据库")
    binary = shutil.which("mysqldump")
    if not binary:
        raise RuntimeError("未找到 mysqldump，请安装 MySQL 客户端")
    target.parent.mkdir(parents=True, exist_ok=True)
    command, env = _mysql_command(binary, url)
    command[1:1] = ["--single-transaction", "--quick", "--routines", "--triggers"]
    with target.open("wb") as output:
        process = subprocess.run(command, stdout=output, stderr=subprocess.PIPE, env=env, check=False)
    if process.returncode != 0:
        target.unlink(missing_ok=True)
        raise RuntimeError("mysqldump 执行失败，请检查数据库连接和客户端权限")
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError("mysqldump 输出为空")


def _prune_backups(output_dir: Path, prefixes: tuple[str, ...], keep: int) -> None:
    """清理备份。

    参数：
        output_dir (Path)：参数 output_dir。
        prefixes (tuple[str, ...])：参数 prefixes。
        keep (int)：参数 keep。

    返回：
        无返回值。
    """
    if keep <= 0:
        return
    for prefix in prefixes:
        files = [path for path in output_dir.glob(prefix + "_*") if path.is_file()]
        for path in sorted(files, key=lambda item: item.stat().st_mtime, reverse=True)[keep:]:
            path.unlink(missing_ok=True)


def backup_database(
    database_url: str,
    output_dir: Path,
    checkpoint_url: Optional[str] = None,
    keep: int = 7,
) -> dict:
    """备份数据库。

    参数：
        database_url (str)：数据库地址。
        output_dir (Path)：参数 output_dir。
        checkpoint_url (Optional[str])：检查点地址。
        keep (int)：参数 keep。

    返回：
        dict：包含 manifest、files 字段的字典。

    异常：
        ValueError。
        ValueError：参数取值不合法时抛出。
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backend = make_url(database_url).get_backend_name()
    extension = "db" if backend == "sqlite" else "sql"
    artifacts = []

    primary_path = output_dir / f"medical_{stamp}.{extension}"
    if backend == "sqlite":
        backup_sqlite(sqlite_path(database_url), primary_path)
    elif backend == "mysql":
        backup_mysql(database_url, primary_path)
    else:
        raise ValueError(f"不支持的数据库类型: {backend}")
    artifacts.append(primary_path)

    if checkpoint_url:
        checkpoint_path = output_dir / f"checkpoint_{stamp}.db"
        backup_sqlite(sqlite_path(checkpoint_url), checkpoint_path)
        artifacts.append(checkpoint_path)

    manifest = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "database_backend": backend,
        "files": [
            {
                "name": path.name,
                "size": path.stat().st_size,
                "sha256": _sha256(path),
            }
            for path in artifacts
        ],
    }
    manifest_path = output_dir / f"manifest_{stamp}.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    _prune_backups(output_dir, ("medical", "checkpoint", "manifest"), keep)
    return {"manifest": str(manifest_path), "files": [str(path) for path in artifacts]}


def main() -> None:
    """程序入口。

    返回：
        无返回值。
    """
    from app.config.config import settings

    parser = argparse.ArgumentParser(description="备份业务数据库和 LangGraph checkpoint")
    parser.add_argument("--database-url", default=settings.DATABASE_URL)
    parser.add_argument("--checkpoint-url", default=settings.CHECKPOINT_DATABASE_URL)
    parser.add_argument(
        "--output-dir",
        default=str(Path(__file__).resolve().parent.parent / "backups"),
        help="备份输出目录（默认 backend/backups）",
    )
    parser.add_argument("--keep", type=int, default=7, help="每种文件保留的最近数量")
    parser.add_argument("--no-checkpoint", action="store_true")
    args = parser.parse_args()
    result = backup_database(
        args.database_url,
        Path(args.output_dir),
        None if args.no_checkpoint else args.checkpoint_url,
        max(1, args.keep),
    )
    print(f"备份清单：{result['manifest']}")
    for path in result["files"]:
        print(f"已生成：{path}")


if __name__ == "__main__":
    main()
