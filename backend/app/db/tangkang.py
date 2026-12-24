"""Parameterized async access to the pre-provisioned TangKang MySQL schema.

The pool uses autocommit. This is intentional: TangKang stored procedures own
their transactions and must not be wrapped in an application transaction.
This module never executes DDL.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Optional

import aiomysql
from sqlalchemy.engine import make_url

from app.config.config import settings


EXPECTED_OBJECT_COUNTS = {
    # 37 delivered tables plus tk_auth_session and tk_user_wechat.
    "tables": 39,
    "views": 14,
    "functions": 5,
    "procedures": 10,
}

_pool: Optional[aiomysql.Pool] = None
_pool_lock: Optional[asyncio.Lock] = None


def _get_pool_lock() -> asyncio.Lock:
    """获取连接池加锁。

    功能说明：获取连接池加锁。

    返回：
        asyncio.Lock（asyncioLock）：函数处理结果。
    """
    global _pool_lock
    if _pool_lock is None:
        _pool_lock = asyncio.Lock()
    return _pool_lock


class TangKangDatabaseError(RuntimeError):
    """TangKangDatabaseError 业务异常类：TangKang数据库错误异常类。"""
    pass


class TangKangBusinessError(ValueError):
    """A SIGNAL SQLSTATE 45000 returned by a stored procedure."""


def _url():
    """地址。

    功能说明：地址。

    返回：
        返回处理结果。

    异常：
        RuntimeError：运行环境或状态异常时抛出。
    """
    url = make_url(settings.DATABASE_URL)
    if url.get_backend_name() != "mysql" or url.database != "tangkang":
        raise RuntimeError("TangKang 模式要求连接 MySQL 数据库 tangkang")
    if (url.username or "").strip().lower() in {"root", "admin", "sa"}:
        raise RuntimeError("TangKang 应用必须使用最小权限 tk_app 账号")
    return url


async def open_pool() -> None:
    """打开连接池。

    功能说明：打开连接池。

    返回：
        无返回值（None）。

    异常：
        TangKangDatabaseError：出现该错误时抛出，具体条件见函数内 raise 语句。
    """
    global _pool
    if _pool is not None:
        return
    async with _get_pool_lock():
        if _pool is not None:
            return
        url = _url()
        try:
            _pool = await aiomysql.create_pool(
                host=url.host or "127.0.0.1",
                port=url.port or 3306,
                user=url.username,
                password=url.password or "",
                db=url.database,
                charset="utf8mb4",
                autocommit=True,
                minsize=1,
                maxsize=10,
                connect_timeout=10,
                init_command="SET time_zone = '+08:00'",
            )
        except aiomysql.MySQLError as exc:
            raise TangKangDatabaseError(
                "无法连接 TangKang；请检查 DATABASE_URL、tk_app 账号和 MySQL 服务。"
            ) from exc


async def close_pool() -> None:
    """关闭连接池。

    功能说明：关闭连接池。

    返回：
        无返回值（None）。
    """
    global _pool
    if _pool is None:
        return
    _pool.close()
    await _pool.wait_closed()
    _pool = None


@asynccontextmanager
async def connection():
    """连接。

    功能说明：连接。

    返回：
        无返回值（None）。

    异常：
        RuntimeError：运行环境或状态异常时抛出。
    """
    if _pool is None:
        raise RuntimeError("TangKang 连接池尚未初始化")
    async with _pool.acquire() as conn:
        yield conn


async def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    """获取全部。

    功能说明：获取全部。

    参数：
        sql（str）：入参 sql。
        params（tuple）：参数。

    返回：
        list[dict]（列表）：函数处理结果。
    """
    async with connection() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cursor:
            await cursor.execute(sql, params)
            return list(await cursor.fetchall())


async def fetch_one(sql: str, params: tuple = ()) -> Optional[dict]:
    """获取单个。

    功能说明：获取单个。

    参数：
        sql（str）：入参 sql。
        params（tuple）：参数。

    返回：
        Optional[dict]（dict）：函数处理结果。
    """
    async with connection() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cursor:
            await cursor.execute(sql, params)
            return await cursor.fetchone()


async def execute(sql: str, params: tuple = ()) -> int:
    """Execute one parameterized ordinary DML statement in autocommit mode."""
    async with connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(sql, params)
            return int(cursor.rowcount or 0)


_USER_SELECT = """
SELECT
    u.id,
    u.username,
    u.phone,
    u.password_hash,
    u.nickname,
    u.avatar_url,
    u.gender,
    u.birthday,
    u.status,
    u.created_at,
    u.updated_at,
    p.height_cm,
    p.weight_kg,
    p.diabetes_type,
    p.diagnosed_at,
    p.target_glucose_min,
    p.target_glucose_max,
    p.fasting_target_max,
    p.postprandial_target_max,
    p.hospital,
    p.doctor_name,
    p.allergy_history,
    p.medical_history
FROM tk_user u
LEFT JOIN tk_user_profile p ON p.user_id = u.id
"""


async def get_user_by_login(identifier: str) -> Optional[dict]:
    """获取用户按登录。

    功能说明：获取用户按登录。

    参数：
        identifier（str）：入参 identifier。

    返回：
        Optional[dict]（dict）：函数处理结果。
    """
    return await fetch_one(
        _USER_SELECT + " WHERE (u.username=%s OR u.phone=%s) LIMIT 1",
        (identifier, identifier),
    )


async def get_user_by_username(username: str) -> Optional[dict]:
    """获取用户按用户名。

    功能说明：获取用户按用户名。

    参数：
        username（str）：用户名。

    返回：
        Optional[dict]（dict）：函数处理结果。
    """
    return await fetch_one(
        _USER_SELECT + " WHERE u.username=%s LIMIT 1",
        (username,),
    )


async def get_user_by_openid(openid: str) -> Optional[dict]:
    """获取用户按OpenID。

    功能说明：获取用户按OpenID。

    参数：
        openid（str）：入参 openid。

    返回：
        Optional[dict]（dict）：函数处理结果。
    """
    return await fetch_one(
        _USER_SELECT
        + " WHERE u.id = (SELECT user_id FROM tk_user_wechat WHERE openid=%s) LIMIT 1",
        (openid,),
    )


async def bind_wechat(
    user_id: int,
    openid: str,
    unionid: Optional[str] = None,
) -> None:
    """Bind one WeChat identity to a TangKang user without cross-account takeover."""
    async with connection() as conn:
        try:
            await conn.begin()
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(
                    "SELECT user_id FROM tk_user_wechat WHERE openid=%s FOR UPDATE",
                    (openid,),
                )
                existing = await cursor.fetchone()
                if existing is not None and int(existing["user_id"]) != user_id:
                    raise ValueError("该微信已绑定其他账号")
                await cursor.execute(
                    """
                    INSERT INTO tk_user_wechat (user_id, openid, unionid)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        openid=VALUES(openid), unionid=VALUES(unionid)
                    """,
                    (user_id, openid, unionid),
                )
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise


async def insert_user(
    username: str,
    phone: str,
    password_hash: str,
    nickname: str,
    gender: int,
    birthday,
    register_source: int = 1,
) -> int:
    """插入用户。

    功能说明：插入用户。

    参数：
        username（str）：用户名。
        phone（str）：手机号。
        password_hash（str）：明文密码。
        nickname（str）：昵称。
        gender（int）：性别。
        birthday：生日。
        register_source（int）：注册来源。

    返回：
        int：函数处理结果。
    """
    async with connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO tk_user
                    (username, phone, password_hash, nickname, gender, birthday, register_source, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 1)
                """,
                (
                    username,
                    phone,
                    password_hash,
                    nickname,
                    gender,
                    birthday,
                    register_source,
                ),
            )
            return int(cursor.lastrowid)


async def create_auth_session(
    user_id: int,
    refresh_jti: str,
    refresh_hash: str,
    user_agent: Optional[str],
    ip_address: Optional[str],
    expires_at,
) -> int:
    """创建认证会话。

    功能说明：创建认证会话。

    参数：
        user_id（int）：用户 ID。
        refresh_jti（str）：刷新jti。
        refresh_hash（str）：刷新哈希。
        user_agent（Optional[str]，str）：当前用户对象。
        ip_address（Optional[str]，str）：IP地址。
        expires_at：过期时间at。

    返回：
        int：函数处理结果。
    """
    async with connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO tk_auth_session
                    (user_id, refresh_jti, refresh_hash, user_agent, ip, expires_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    refresh_jti,
                    refresh_hash,
                    (user_agent or "")[:300] or None,
                    ip_address,
                    expires_at,
                ),
            )
            return int(cursor.lastrowid)


async def get_auth_session(refresh_jti: str) -> Optional[dict]:
    """获取认证会话。

    功能说明：获取认证会话。

    参数：
        refresh_jti（str）：刷新jti。

    返回：
        Optional[dict]（dict）：函数处理结果。
    """
    return await fetch_one(
        "SELECT * FROM tk_auth_session WHERE refresh_jti=%s",
        (refresh_jti,),
    )


async def revoke_auth_session(session_id: int) -> bool:
    """撤销认证会话。

    功能说明：撤销认证会话。

    参数：
        session_id（int）：数据库会话对象。

    返回：
        bool：函数处理结果。
    """
    async with connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                "UPDATE tk_auth_session SET revoked_at=NOW() "
                "WHERE id=%s AND revoked_at IS NULL",
                (session_id,),
            )
            return cursor.rowcount == 1


async def rotate_auth_session(session_id: int, expected_hash: str) -> bool:
    """Atomically revoke the old refresh token; a replayed token cannot rotate again."""
    async with connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                """
                UPDATE tk_auth_session SET revoked_at=NOW()
                 WHERE id=%s AND refresh_hash=%s AND revoked_at IS NULL AND expires_at > NOW()
                """,
                (session_id, expected_hash),
            )
            return cursor.rowcount == 1


async def revoke_all_auth_sessions(user_id: int) -> int:
    """撤销全部认证会话。

    功能说明：撤销全部认证会话。

    参数：
        user_id（int）：用户 ID。

    返回：
        int：函数处理结果。
    """
    async with connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                "UPDATE tk_auth_session SET revoked_at=NOW() "
                "WHERE user_id=%s AND revoked_at IS NULL",
                (user_id,),
            )
            return int(cursor.rowcount or 0)


async def list_auth_sessions(user_id: int) -> list[dict]:
    """列出认证会话。

    功能说明：列出认证会话。

    参数：
        user_id（int）：用户 ID。

    返回：
        list[dict]（列表）：函数处理结果。
    """
    return await fetch_all(
        """
        SELECT id, user_agent, ip, expires_at, revoked_at, created_at
          FROM tk_auth_session
         WHERE user_id=%s AND revoked_at IS NULL AND expires_at > NOW()
         ORDER BY created_at DESC
         LIMIT 100
        """,
        (user_id,),
    )


async def revoke_owned_auth_session(user_id: int, session_id: int) -> bool:
    """撤销已拥有认证会话。

    功能说明：撤销已拥有认证会话。

    参数：
        user_id（int）：用户 ID。
        session_id（int）：数据库会话对象。

    返回：
        bool：函数处理结果。
    """
    async with connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                "UPDATE tk_auth_session SET revoked_at=NOW() "
                "WHERE id=%s AND user_id=%s AND revoked_at IS NULL",
                (session_id, user_id),
            )
            return cursor.rowcount == 1


def time_text(value) -> Optional[str]:
    """Normalize MySQL TIME (aiomysql returns timedelta) to HH:MM."""
    if value is None:
        return None
    if isinstance(value, timedelta):
        seconds = int(value.total_seconds()) % 86400
        return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}"
    if hasattr(value, "strftime"):
        return value.strftime("%H:%M")
    parts = str(value).split(":")
    if len(parts) >= 2:
        try:
            return f"{int(parts[0]):02d}:{parts[1]}"
        except ValueError:
            return str(value)
    return str(value)


async def sync_medication_plan_times(
    user_id: int,
    medication_id: int,
    times: list[str],
    repeat_days: Optional[list[int]] = None,
) -> None:
    """Align reminder rows with the edited times without deleting historical logs."""
    normalized = sorted(set(times))
    repeat_text = ",".join(str(day) for day in repeat_days) if repeat_days else None
    async with connection() as conn:
        try:
            await conn.begin()
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(
                    "SELECT id, remind_time, status FROM tk_medication_plan "
                    "WHERE medication_id=%s AND user_id=%s",
                    (medication_id, user_id),
                )
                existing = {
                    time_text(row["remind_time"]): row for row in await cursor.fetchall()
                }
                for remind_time in normalized:
                    row = existing.get(remind_time)
                    if row is not None:
                        await cursor.execute(
                            "UPDATE tk_medication_plan SET status=1 WHERE id=%s",
                            (row["id"],),
                        )
                    else:
                        await cursor.execute(
                            """
                            INSERT INTO tk_medication_plan
                                (medication_id, user_id, remind_time, repeat_days, status)
                            VALUES (%s, %s, %s, %s, 1)
                            """,
                            (
                                medication_id,
                                user_id,
                                remind_time,
                                repeat_text or "1,2,3,4,5,6,7",
                            ),
                        )
                for remind_time, row in existing.items():
                    if remind_time not in normalized:
                        await cursor.execute(
                            "UPDATE tk_medication_plan SET status=0 WHERE id=%s",
                            (row["id"],),
                        )
                if repeat_text:
                    await cursor.execute(
                        "UPDATE tk_medication_plan SET repeat_days=%s "
                        "WHERE medication_id=%s AND user_id=%s",
                        (repeat_text, medication_id, user_id),
                    )
                await cursor.execute(
                    "UPDATE tk_medication SET frequency=%s WHERE id=%s AND user_id=%s",
                    (len(normalized), medication_id, user_id),
                )
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise


async def call_procedure(
    procedure: str,
    params: tuple = (),
    out_variables: tuple[str, ...] = (),
) -> tuple:
    """Call a statically named stored procedure; never open an outer transaction."""
    if not procedure.replace("_", "").isalnum():
        raise ValueError("Invalid stored-procedure identifier")
    if any(
        not variable.startswith("@out_")
        or not variable[1:].replace("_", "").isalnum()
        for variable in out_variables
    ):
        raise ValueError("Invalid OUT variable identifier")
    placeholders = ["%s"] * len(params) + list(out_variables)
    call_sql = f"CALL `{procedure}`({', '.join(placeholders)})"
    async with connection() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cursor:
            try:
                await cursor.execute(call_sql, params)
                while await cursor.nextset():
                    pass
                if not out_variables:
                    return ()
                await cursor.execute(
                    "SELECT "
                    + ", ".join(f"{name} AS `{name[1:]}`" for name in out_variables)
                )
                row = await cursor.fetchone()
                return tuple(row.get(name[1:]) for name in out_variables) if row else ()
            except aiomysql.MySQLError as exc:
                if getattr(exc, "args", ()) and exc.args[0] == 1644:
                    message = str(exc.args[1]) if len(exc.args) > 1 else "业务操作失败"
                    raise TangKangBusinessError(message) from exc
                raise TangKangDatabaseError("TangKang 数据库操作失败") from exc


async def object_counts() -> dict[str, int]:
    """对象计数。

    功能说明：对象计数。

    返回：
        dict[str, int]（dictstrint）：函数处理结果。
    """
    row = await fetch_one(
        """
        SELECT
          (SELECT COUNT(*) FROM information_schema.TABLES
             WHERE TABLE_SCHEMA=%s AND TABLE_TYPE='BASE TABLE') AS tables_count,
          (SELECT COUNT(*) FROM information_schema.VIEWS
             WHERE TABLE_SCHEMA=%s) AS views_count,
          (SELECT COUNT(*) FROM information_schema.ROUTINES
             WHERE ROUTINE_SCHEMA=%s AND ROUTINE_TYPE='FUNCTION') AS functions_count,
          (SELECT COUNT(*) FROM information_schema.ROUTINES
             WHERE ROUTINE_SCHEMA=%s AND ROUTINE_TYPE='PROCEDURE') AS procedures_count
        """,
        ("tangkang", "tangkang", "tangkang", "tangkang"),
    )
    return {
        "tables": int(row["tables_count"]),
        "views": int(row["views_count"]),
        "functions": int(row["functions_count"]),
        "procedures": int(row["procedures_count"]),
    }


async def verify_schema() -> dict[str, int]:
    """验证数据模型。

    功能说明：验证数据模型。

    返回：
        dict[str, int]（dictstrint）：函数处理结果。

    异常：
        TangKangDatabaseError：出现该错误时抛出，具体条件见函数内 raise 语句。
    """
    counts = await object_counts()
    if counts != EXPECTED_OBJECT_COUNTS:
        raise TangKangDatabaseError(
            "TangKang schema 对象数量不符合交接单；"
            f"实际 {counts}，预期 {EXPECTED_OBJECT_COUNTS}。"
        )
    # Verify a required application view is readable without modifying data.
    await fetch_all("SELECT `user_id` FROM `v_user_overview` LIMIT 0")
    return counts
