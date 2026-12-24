"""轻量、幂等的数据库初始化与版本迁移。

create_all 只能创建新表，不能给旧表补列。这里在应用启动时先创建缺失表，
再按当前模型补齐旧表字段和索引，并记录 schema 版本。支持 SQLite/MySQL。
"""

from __future__ import annotations

import asyncio
import logging
import secrets
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Integer, inspect, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.config.config import settings
from app.config.jwt_auth import get_password_hash
from app.db.models import Base, engine


logger = logging.getLogger(__name__)
SCHEMA_VERSION = 8
_migration_lock: asyncio.Lock | None = None


def _get_migration_lock() -> asyncio.Lock:
    """获取迁移加锁。

    返回：
        asyncio.Lock：变量 _migration_lock 的值。
    """
    global _migration_lock
    if _migration_lock is None:
        _migration_lock = asyncio.Lock()
    return _migration_lock


def _quote(conn, identifier: str) -> str:
    """报价。

    参数：
        conn：参数 conn。
        identifier (str)：参数 identifier。

    返回：
        str：`quote` 的返回结果。
    """
    return conn.dialect.identifier_preparer.quote(identifier)


def _literal(value: Any) -> str:
    """literal。

    参数：
        value (Any)：字段值。

    返回：
        返回 str() 转换后的值。
    """
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, datetime):
        return "'" + value.strftime("%Y-%m-%d %H:%M:%S") + "'"
    return "'" + str(value).replace("'", "''") + "'"


def _column_default(column) -> str | None:
    """字段默认。

    参数：
        column：字段。

    返回：
        返回 str() 转换后的值。
    """
    if column.server_default is not None:
        arg = column.server_default.arg
        if isinstance(arg, str):
            return arg
        return str(arg)
    if column.default is not None:
        default = column.default
        if getattr(default, "is_scalar", False):
            return _literal(default.arg)
        if getattr(default, "is_callable", False):
            if column.type.python_type is datetime:
                return "CURRENT_TIMESTAMP"
            if column.type.python_type is list:
                return "'[]'"
    return None


async def _create_mysql_database_if_needed() -> None:
    """创建MySQL数据库ifneeded。

    返回：
        无返回值。
    """
    url = make_url(settings.DATABASE_URL)
    if url.get_backend_name() != "mysql" or not url.database:
        return
    server_url = url.set(database=None)
    server_engine = create_async_engine(server_url, pool_pre_ping=True)
    try:
        async with server_engine.begin() as conn:
            database_name = url.database.replace("`", "``")
            await conn.execute(
                text(
                    f"CREATE DATABASE IF NOT EXISTS `{database_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            )
    except Exception as exc:
        # 生产最小权限账号可能没有 CREATE DATABASE 权限；若库已存在，继续连接即可。
        logger.warning("自动建库未执行，将尝试直接连接目标数据库: %s", type(exc).__name__)
    finally:
        await server_engine.dispose()


async def _add_missing_columns(conn, table_name: str, columns) -> set[str]:
    """新增缺失字段。

    参数：
        conn：参数 conn。
        table_name (str)：数据表名称。
        columns：字段。

    返回：
        set[str]：变量 added 的值。
    """
    existing = await conn.run_sync(lambda sync_conn: {
        item["name"] for item in inspect(sync_conn).get_columns(table_name)
    })
    added: set[str] = set()
    for column in columns:
        if column.name in existing:
            continue
        type_sql = column.type.compile(dialect=conn.dialect)
        ddl = (
            f"ALTER TABLE {_quote(conn, table_name)} "
            f"ADD COLUMN {_quote(conn, column.name)} {type_sql}"
        )
        default = _column_default(column)
        non_constant_datetime_default = bool(
            default and default.upper() == "CURRENT_TIMESTAMP" and conn.dialect.name == "sqlite"
        )
        if non_constant_datetime_default:
            # SQLite 禁止 ADD COLUMN 使用 CURRENT_TIMESTAMP 默认值；旧库列先允许 NULL，再回填。
            default = None
        if default is not None:
            ddl += f" DEFAULT {default}"
        if not column.nullable and not non_constant_datetime_default:
            ddl += " NOT NULL"
        try:
            await conn.execute(text(ddl))
            if non_constant_datetime_default:
                await conn.execute(
                    text(
                        f"UPDATE {_quote(conn, table_name)} "
                        f"SET {_quote(conn, column.name)}=CURRENT_TIMESTAMP "
                        f"WHERE {_quote(conn, column.name)} IS NULL"
                    )
                )
            added.add(column.name)
        except Exception:
            # 多进程首次启动可能同时迁移；重新检查后忽略已添加的列。
            current = await conn.run_sync(lambda sync_conn: {
                item["name"] for item in inspect(sync_conn).get_columns(table_name)
            })
            if column.name not in current:
                raise
    return added


async def _prepare_legacy_user(conn) -> None:
    """兼容最早版本的明文 password 和整数 gender。"""
    columns = await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_columns("user"))
    names = {column["name"] for column in columns}
    if "password" in names:
        if "hashed_password" not in names:
            await conn.execute(text("ALTER TABLE user ADD COLUMN hashed_password VARCHAR(255)"))
        rows = await conn.execute(text("SELECT id, password, hashed_password FROM user"))
        for user_id, plain_password, hashed_password in rows.fetchall():
            if not hashed_password:
                password = plain_password if isinstance(plain_password, str) and plain_password else secrets.token_urlsafe(24)
                await conn.execute(
                    text("UPDATE user SET hashed_password=:hashed WHERE id=:id"),
                    {"hashed": get_password_hash(password), "id": user_id},
                )
        # 明文密码不能在迁移后继续保留。
        await conn.execute(text("ALTER TABLE user DROP COLUMN password"))

    gender_column = next((column for column in columns if column["name"] == "gender"), None)
    if gender_column and isinstance(gender_column["type"], Integer):
        if conn.dialect.name == "mysql":
            await conn.execute(text("ALTER TABLE user MODIFY gender VARCHAR(7) NOT NULL DEFAULT 'Unknown'"))
        await conn.execute(
            text(
                "UPDATE user SET gender=CASE gender "
                "WHEN '1' THEN 'Male' WHEN '0' THEN 'FeMale' ELSE 'Unknown' END "
                "WHERE gender IS NULL OR gender IN ('0', '1')"
            )
        )


async def _ensure_required_unique_indexes(conn, table_name: str, column_names: list[str]) -> None:
    """确保必填唯一索引。

    参数：
        conn：参数 conn。
        table_name (str)：数据表名称。
        column_names (list[str])：字段名称。

    返回：
        无返回值。

    异常：
        RuntimeError。
        RuntimeError：运行环境或状态异常时抛出。
    """
    from sqlalchemy import Index

    table = Base.metadata.tables[table_name]
    for column_name in column_names:
        duplicate = await conn.scalar(
            text(
                f"SELECT {_quote(conn, column_name)} FROM {_quote(conn, table_name)} "
                f"WHERE {_quote(conn, column_name)} IS NOT NULL "
                f"GROUP BY {_quote(conn, column_name)} HAVING COUNT(*) > 1 LIMIT 1"
            )
        )
        if duplicate is not None:
            raise RuntimeError(f"{table_name}.{column_name} 存在重复值，请先人工修复后再启动")
        index = Index(f"uq_{table_name}_{column_name}", table.c[column_name], unique=True)
        await conn.run_sync(lambda sync_conn, idx=index: idx.create(sync_conn, checkfirst=True))


async def _normalize_legacy_values(conn) -> None:
    """规范化旧版数值。

    参数：
        conn：参数 conn。

    返回：
        无返回值。
    """
    period_aliases = {
        "餐后两小时": "餐后2h",
        "餐后2小时": "餐后2h",
        "早餐后2小时": "餐后2h",
        "饭后2小时": "餐后2h",
        "晚饭后2小时": "餐后2h",
    }
    for old, normalized in period_aliases.items():
        await conn.execute(
            text("UPDATE blood_glucose_record SET measure_period=:new WHERE measure_period=:old"),
            {"new": normalized, "old": old},
        )
    meal_aliases = {"早饭": "早餐", "午饭": "午餐", "晚饭": "晚餐"}
    for old, normalized in meal_aliases.items():
        await conn.execute(
            text("UPDATE diet_record SET meal_type=:new WHERE meal_type=:old"),
            {"new": normalized, "old": old},
        )
    intensity_aliases = {"轻度": "低", "中等": "中", "剧烈": "高"}
    for old, normalized in intensity_aliases.items():
        await conn.execute(
            text("UPDATE sport_record SET intensity=:new WHERE intensity=:old"),
            {"new": normalized, "old": old},
        )


async def _expire_legacy_invites(conn) -> None:
    """过期时间旧版邀请。

    参数：
        conn：参数 conn。

    返回：
        无返回值。
    """
    result = await conn.execute(
        text(
            "SELECT id, created_at FROM family_binding "
            "WHERE status='pending' AND expires_at IS NULL"
        )
    )
    for row in result.fetchall():
        created = row.created_at or datetime.now()
        if isinstance(created, str):
            created = datetime.fromisoformat(created)
        await conn.execute(
            text("UPDATE family_binding SET expires_at=:expires WHERE id=:id"),
            {"expires": created + timedelta(days=7), "id": row.id},
        )


def _validate_schema_mode(mode: str, configured_url) -> None:
    """拦截危险组合，避免在错误 schema 上执行旧版建表/迁移。

    - legacy 模式却指向 tangkang 库：create_all 会在交接库中创建旧表，必须拒绝；
    - tangkang 模式：schema 由预置 SQL 交付，应用层禁止通过 ORM 修改。
    """
    if mode != "tangkang" and configured_url.get_backend_name() == "mysql" and configured_url.database == "tangkang":
        raise RuntimeError(
            "legacy 模式指向 tangkang 数据库：请设置 DATABASE_SCHEMA_MODE=tangkang，"
            "否则 create_all 会在交接数据库中创建旧表。"
        )
    if mode == "tangkang":
        raise RuntimeError(
            "TangKang schema 是预置数据库；禁止通过 SQLAlchemy create_all/自定义迁移修改。"
        )


async def _ensure_tables_and_columns(conn, existing_tables: set[str]) -> tuple[set[str], set[str]]:
    """建表并给已存在的旧表补齐新增列与索引，返回 user/family_binding 新增列集合。

    新库由 ``create_all`` 直接建全；旧库走 ``ALTER TABLE ADD COLUMN`` 与
    ``CREATE INDEX IF NOT EXISTS`` 的增量迁移路径。
    """
    await conn.run_sync(Base.metadata.create_all)
    if "user" in existing_tables:
        await _prepare_legacy_user(conn)

    added_user_columns: set[str] = set()
    added_family_columns: set[str] = set()
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        added = await _add_missing_columns(conn, table.name, table.columns)
        if table.name == "user":
            added_user_columns = added
        if table.name == "family_binding":
            added_family_columns = added
        # 为旧库补建模型声明的索引（新表已由 create_all 创建）。
        for index in table.indexes:
            try:
                await conn.run_sync(lambda sync_conn, idx=index: idx.create(sync_conn, checkfirst=True))
            except Exception as exc:
                logger.warning("索引 %s 未自动创建，请检查历史重复数据: %s", index.name, exc)
    return added_user_columns, added_family_columns


async def _backfill_new_columns(conn, added_user_columns: set[str], added_family_columns: set[str]) -> None:
    """为本次新增的列回填历史数据语义。

    - 新增 ``age_known``：按旧 age 是否大于 0 推断；
    - 新增 ``gender_known``：旧库无法区分未填写与女性，统一置 0 让用户重新确认；
    - 新增 ``permissions_json``：已接受的旧绑定保留原摘要权限范围。
    """
    if added_user_columns:
        await conn.execute(text("UPDATE user SET age_known=CASE WHEN age > 0 THEN 1 ELSE 0 END"))
        # 旧数据无法区分“未填写”和“女性”，迁移后统一要求用户确认性别。
        await conn.execute(text("UPDATE user SET gender_known=0"))

    if "permissions_json" in added_family_columns:
        # 已经通过邀请码授权的旧绑定，保留原先摘要的访问范围；新绑定默认无权限。
        from app.db.models import FamilyBinding

        await conn.execute(
            update(FamilyBinding)
            .where(
                FamilyBinding.status == "accepted",
                FamilyBinding.permissions_json == [],
            )
            .values(permissions_json=["glucose", "diet", "sport", "medicine"])
        )


async def _widen_mysql_user_columns(conn, existing_tables: set[str]) -> None:
    """MySQL 旧库的列宽修复：gender 需容纳 'Unknown'，密码哈希需容纳更长算法输出。"""
    if conn.dialect.name != "mysql" or "user" not in existing_tables:
        return
    user_columns = await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_columns("user"))
    gender_column = next((item for item in user_columns if item["name"] == "gender"), None)
    if gender_column and getattr(gender_column["type"], "length", 0) < 7:
        await conn.execute(
            text("ALTER TABLE user MODIFY gender VARCHAR(7) NOT NULL DEFAULT 'Unknown'")
        )
    password_column = next((item for item in user_columns if item["name"] == "hashed_password"), None)
    if password_column and getattr(password_column["type"], "length", 0) < 255:
        await conn.execute(text("ALTER TABLE user MODIFY hashed_password VARCHAR(255) NOT NULL"))


async def _ensure_family_binding_pair_index(conn) -> None:
    """为亲友绑定建立 (owner, family) 唯一索引；存在历史重复数据时阻止启动。"""
    from sqlalchemy import Index

    # SQLite/MySQL 均允许多个 NULL，因此该唯一索引不会阻止用户生成多张待使用邀请码。
    index = Index(
        "uq_family_binding_pair",
        Base.metadata.tables["family_binding"].c.owner_username,
        Base.metadata.tables["family_binding"].c.family_username,
        unique=True,
    )
    duplicate = await conn.scalar(
        text(
            "SELECT owner_username FROM family_binding "
            "WHERE family_username IS NOT NULL "
            "GROUP BY owner_username, family_username HAVING COUNT(*) > 1 LIMIT 1"
        )
    )
    if duplicate is not None:
        raise RuntimeError("family_binding 存在重复绑定，请先人工修复后再启动")
    await conn.run_sync(lambda sync_conn: index.create(sync_conn, checkfirst=True))


async def _record_schema_version(conn) -> None:
    """创建 ``schema_migration`` 表并写入当前 schema 版本（幂等 upsert，兼容 MySQL/SQLite）。"""
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS schema_migration ("
            "id INTEGER PRIMARY KEY, version INTEGER NOT NULL, "
            "applied_at DATETIME NOT NULL)"
        )
    )
    migration_values = {"version": SCHEMA_VERSION, "applied": datetime.now()}
    if conn.dialect.name == "mysql":
        await conn.execute(
            text(
                "INSERT INTO schema_migration (id, version, applied_at) "
                "VALUES (1, :version, :applied) ON DUPLICATE KEY UPDATE "
                "version=VALUES(version), applied_at=VALUES(applied_at)"
            ),
            migration_values,
        )
    else:
        await conn.execute(
            text(
                "INSERT INTO schema_migration (id, version, applied_at) VALUES (1, :version, :applied) "
                "ON CONFLICT(id) DO UPDATE SET version=excluded.version, applied_at=excluded.applied_at"
            ),
            migration_values,
        )


async def initialize_database() -> None:
    """启动时初始化/迁移 legacy 数据库；可安全重复调用。

    流程：模式安全校验 → 建库建表补列 → 回填历史数据语义 → 列宽/唯一索引修复
    → 兼容数据清理 → 记录 schema 版本。全程持有迁移锁，避免多进程并发迁移。
    """
    mode = settings.DATABASE_SCHEMA_MODE.strip().lower()
    _validate_schema_mode(mode, make_url(settings.DATABASE_URL))
    async with _get_migration_lock():
        await _create_mysql_database_if_needed()
        async with engine.begin() as conn:
            existing_tables = set(await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names()))
            added_user_columns, added_family_columns = await _ensure_tables_and_columns(conn, existing_tables)
            await _backfill_new_columns(conn, added_user_columns, added_family_columns)
            await _widen_mysql_user_columns(conn, existing_tables)

            if "user" in existing_tables:
                await _ensure_required_unique_indexes(conn, "user", ["username", "phone", "wx_openid"])
            if "family_binding" in existing_tables:
                await _ensure_family_binding_pair_index(conn)

            await _normalize_legacy_values(conn)
            await _expire_legacy_invites(conn)
            await _record_schema_version(conn)
        logger.info("数据库初始化与迁移完成（schema v%s）", SCHEMA_VERSION)
