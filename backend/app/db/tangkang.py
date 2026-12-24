"""TangKang（tk_*）MySQL 数据访问层。

设计约束：
- 连接池开启 autocommit：存储过程自行管理事务边界，应用层不应再包一层事务；
- 只允许执行参数化查询与预置存储过程，模块内不执行任何 DDL；
- 存储过程通过 ``SIGNAL SQLSTATE '45000'`` 抛出的业务错误（错误码 1644）转换为
  ``TangKangBusinessError``，其余数据库错误转换为 ``TangKangDatabaseError``，
  避免把底层 SQL 细节泄露给接口调用方。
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
    """惰性返回连接池初始化锁（首次调用时创建，避免导入阶段依赖事件循环）。"""
    global _pool_lock
    if _pool_lock is None:
        _pool_lock = asyncio.Lock()
    return _pool_lock


class TangKangDatabaseError(RuntimeError):
    """TangKang 数据库访问失败（连接、SQL 执行或 schema 校验异常）。"""


class TangKangBusinessError(ValueError):
    """存储过程主动抛出的业务错误（MySQL 错误码 1644），消息可直接展示给用户。"""


def _url():
    """校验并返回 TangKang 数据库连接 URL。

    仅允许连接 MySQL 的 ``tangkang`` 库，且禁止使用 root/admin/sa 等高权限账号，
    防止误连旧库或生产库越权操作。
    """
    url = make_url(settings.DATABASE_URL)
    if url.get_backend_name() != "mysql" or url.database != "tangkang":
        raise RuntimeError("TangKang 模式要求连接 MySQL 数据库 tangkang")
    if (url.username or "").strip().lower() in {"root", "admin", "sa"}:
        raise RuntimeError("TangKang 应用必须使用最小权限 tk_app 账号")
    return url


async def open_pool() -> None:
    """创建全局连接池（幂等，双重检查 + 锁防止并发重复创建）。

    连接参数：utf8mb4 字符集、autocommit、1~10 个连接、10 秒连接超时，
    会话时区固定为东八区以与业务时间口径一致。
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
    """关闭全局连接池并等待所有连接释放；重复调用安全。"""
    global _pool
    if _pool is None:
        return
    _pool.close()
    await _pool.wait_closed()
    _pool = None


@asynccontextmanager
async def connection():
    """从连接池借出一个连接的异步上下文管理器，退出时自动归还。

    异常：
        RuntimeError：应用尚未执行 ``open_pool``（lifespan 启动阶段完成）。
    """
    if _pool is None:
        raise RuntimeError("TangKang 连接池尚未初始化")
    async with _pool.acquire() as conn:
        yield conn


async def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    """执行参数化 SELECT 并返回全部行（每行为 ``dict``）。"""
    async with connection() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cursor:
            await cursor.execute(sql, params)
            return list(await cursor.fetchall())


async def fetch_one(sql: str, params: tuple = ()) -> Optional[dict]:
    """执行参数化 SELECT 并返回第一行字典；无结果时返回 None。"""
    async with connection() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cursor:
            await cursor.execute(sql, params)
            return await cursor.fetchone()


async def execute(sql: str, params: tuple = ()) -> int:
    """执行单条参数化 DML（autocommit）并返回受影响行数。"""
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
    """按登录标识查询用户：同时匹配用户名与手机号（含资料表字段）。"""
    return await fetch_one(
        _USER_SELECT + " WHERE (u.username=%s OR u.phone=%s) LIMIT 1",
        (identifier, identifier),
    )


async def get_user_by_username(username: str) -> Optional[dict]:
    """按用户名精确查询用户（含资料表字段），不存在返回 None。"""
    return await fetch_one(
        _USER_SELECT + " WHERE u.username=%s LIMIT 1",
        (username,),
    )


async def get_user_by_openid(openid: str) -> Optional[dict]:
    """按微信 openid 反查已绑定用户（含资料表字段）。"""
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
    """把微信 openid/unionid 绑定到指定用户。

    先对 ``tk_user_wechat`` 行加排他锁（``FOR UPDATE``）再判断归属：若该 openid
    已绑定到其他账号则抛出 ``ValueError``，防止跨账号抢占；同一用户重复绑定
    通过 ``ON DUPLICATE KEY UPDATE`` 幂等覆盖。
    """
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

    参数：
        username (str)：用户名。
        phone (str)：手机号。
        password_hash (str)：明文密码。
        nickname (str)：昵称。
        gender (int)：性别。
        birthday：生日。
        register_source (int)：注册来源。

    返回：
        返回 int() 转换后的值。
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

    参数：
        user_id (int)：用户 ID。
        refresh_jti (str)：刷新jti。
        refresh_hash (str)：刷新哈希。
        user_agent (Optional[str])：当前用户对象。
        ip_address (Optional[str])：IP地址。
        expires_at：过期时间at。

    返回：
        返回 int() 转换后的值。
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

    参数：
        refresh_jti (str)：刷新jti。

    返回：
        Optional[dict]：获取认证会话的结果。
    """
    return await fetch_one(
        "SELECT * FROM tk_auth_session WHERE refresh_jti=%s",
        (refresh_jti,),
    )


async def revoke_auth_session(session_id: int) -> bool:
    """撤销认证会话。

    参数：
        session_id (int)：数据库会话对象。

    返回：
        bool：条件成立返回 True，否则返回 False。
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

    参数：
        user_id (int)：用户 ID。

    返回：
        返回 int() 转换后的值。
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
    """列出用户当前有效会话（未撤销且未过期），最多返回最近 100 条。"""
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

    参数：
        user_id (int)：用户 ID。
        session_id (int)：数据库会话对象。

    返回：
        bool：条件成立返回 True，否则返回 False。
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
    """把 MySQL TIME 值统一格式化 ``HH:MM``。

    aiomysql 对 TIME 列可能返回 ``timedelta``、``time`` 或字符串，这里兼容三种
    形态，便于按时间字符串与用药计划比对。
    """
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
    """同步用药提醒计划（``tk_medication_plan``）与编辑后的服药时间。

    采用“软对齐”而非删除重建：新时间对应的行置 ``status=1``，被移除的时间对应
    行置 ``status=0``，从而保留历史服药日志的关联。同时更新
    ``tk_medication.frequency`` 为新的服药次数。
    """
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
    """调用预置存储过程并返回所有 OUT 变量的值元组。

    安全约束：过程名只允许字母数字下划线，OUT 变量必须以 ``@out_`` 开头，
    防止通过接口参数拼入任意 SQL。若存储过程抛出业务错误（1644）则转为
    ``TangKangBusinessError``；其它数据库错误转为 ``TangKangDatabaseError``。
    """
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
    """统计 ``tangkang`` 库中表、视图、函数、存储过程的数量。"""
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
    """校验 TangKang schema 与约定对象数量一致，并确认核心视图可读。

    异常：
        TangKangDatabaseError：对象数量与 ``EXPECTED_OBJECT_COUNTS`` 不一致。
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
