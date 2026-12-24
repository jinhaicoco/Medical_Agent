"""对话数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import delete, func, select

from app.db.models import AsyncSessionLocal, ChatSession, UserChat
from app.db.repositories.common import PageResult, page_payload


def _new_thread_id() -> str:
    """新的线程ID。

    返回：
        返回 str() 转换后的值。
    """
    return str(uuid.uuid4())


async def get_or_create_session(username: str, thread_id: Optional[str] = None, title: str = "新对话") -> Optional[dict]:
    """获取创建会话。

    参数：
        username (str)：用户名。
        thread_id (Optional[str])：记录 ID。
        title (str)：标题。

    返回：
        dict：包含 id、thread_id、title 字段的字典。
    """
    async with AsyncSessionLocal() as session:
        if thread_id:
            chat_session = await session.scalar(
                select(ChatSession).where(
                    ChatSession.thread_id == thread_id,
                    ChatSession.username == username,
                )
            )
            if chat_session is None:
                return None
            return {"id": chat_session.id, "thread_id": chat_session.thread_id, "title": chat_session.title}
        chat_session = ChatSession(username=username, thread_id=_new_thread_id(), title=title[:30] or "新对话")
        session.add(chat_session)
        await session.commit()
        await session.refresh(chat_session)
        return {"id": chat_session.id, "thread_id": chat_session.thread_id, "title": chat_session.title}


async def append_exchange(username: str, thread_id: str, user_input: str, reply: str) -> None:
    """追加兑换。

    参数：
        username (str)：用户名。
        thread_id (str)：记录 ID。
        user_input (str)：当前用户对象。
        reply (str)：回复。

    返回：
        无返回值。

    异常：
        ValueError：会话不存在或无权访问。
        ValueError：参数取值不合法时抛出。
    """
    async with AsyncSessionLocal() as session:
        chat_session = await session.scalar(
            select(ChatSession).where(ChatSession.thread_id == thread_id, ChatSession.username == username)
        )
        if chat_session is None:
            raise ValueError("会话不存在或无权访问")
        session.add(
            UserChat(
                username=username,
                thread_id=thread_id,
                user_input=user_input,
                chat_content=reply,
            )
        )
        if chat_session.title == "新对话":
            chat_session.title = user_input.strip()[:30] or "新对话"
        chat_session.updated_at = datetime.now()
        await session.commit()


async def list_sessions(username: str, page: int = 1, page_size: int = 20) -> dict:
    """列出会话。

    参数：
        username (str)：用户名。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：分页信息，包含 items、total、page、page_size。
    """
    page = max(1, page)
    page_size = min(max(1, page_size), 50)
    async with AsyncSessionLocal() as session:
        total = await session.scalar(
            select(func.count()).select_from(ChatSession).where(ChatSession.username == username)
        )
        result = await session.execute(
            select(ChatSession, func.count(UserChat.id).label("message_count"))
            .outerjoin(UserChat, UserChat.thread_id == ChatSession.thread_id)
            .where(ChatSession.username == username)
            .group_by(ChatSession.id)
            .order_by(ChatSession.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [
            {
                "id": row.ChatSession.id,
                "thread_id": row.ChatSession.thread_id,
                "title": row.ChatSession.title,
                "message_count": int(row.message_count),
                "created_at": row.ChatSession.created_at,
                "updated_at": row.ChatSession.updated_at,
            }
            for row in result.all()
        ]
    return page_payload(PageResult(items, int(total or 0), page, page_size))


async def list_messages(username: str, thread_id: str, page: int = 1, page_size: int = 50) -> Optional[dict]:
    """列出消息。

    参数：
        username (str)：用户名。
        thread_id (str)：记录 ID。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        Optional[dict]：处理后的 payload（列出消息 的结果）。
    """
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    async with AsyncSessionLocal() as session:
        chat_session = await session.scalar(
            select(ChatSession).where(ChatSession.thread_id == thread_id, ChatSession.username == username)
        )
        if chat_session is None:
            return None
        total = await session.scalar(
            select(func.count()).select_from(UserChat).where(
                UserChat.username == username,
                UserChat.thread_id == thread_id,
            )
        )
        result = await session.execute(
            select(UserChat)
            .where(UserChat.username == username, UserChat.thread_id == thread_id)
            .order_by(UserChat.chat_time.asc(), UserChat.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [
            {
                "id": row.id,
                "user_input": row.user_input,
                "reply": row.chat_content,
                "chat_time": row.chat_time,
            }
            for row in result.scalars().all()
        ]
    payload = page_payload(PageResult(items, int(total or 0), page, page_size))
    payload["session"] = {
        "id": chat_session.id,
        "thread_id": chat_session.thread_id,
        "title": chat_session.title,
    }
    return payload


async def resolve_session(username: str, session_ref: str) -> Optional[dict]:
    """解析会话。

    参数：
        username (str)：用户名。
        session_ref (str)：数据库会话对象。

    返回：
        dict：包含 id、thread_id 字段的字典。
    """
    async with AsyncSessionLocal() as session:
        if session_ref.isdigit():
            chat_session = await session.scalar(
                select(ChatSession).where(ChatSession.id == int(session_ref), ChatSession.username == username)
            )
        else:
            chat_session = await session.scalar(
                select(ChatSession).where(ChatSession.thread_id == session_ref, ChatSession.username == username)
            )
        if chat_session is None:
            return None
        return {"id": chat_session.id, "thread_id": chat_session.thread_id}


async def delete_session(username: str, session_ref: str) -> Optional[str]:
    """session_ref 支持数字会话 ID 或 thread_id，删除后返回 thread_id。"""
    async with AsyncSessionLocal() as session:
        if session_ref.isdigit():
            chat_session = await session.scalar(
                select(ChatSession).where(ChatSession.id == int(session_ref), ChatSession.username == username)
            )
        else:
            chat_session = await session.scalar(
                select(ChatSession).where(ChatSession.thread_id == session_ref, ChatSession.username == username)
            )
        if chat_session is None:
            return None
        thread_id = chat_session.thread_id
        await session.execute(
            delete(UserChat).where(UserChat.username == username, UserChat.thread_id == thread_id)
        )
        await session.delete(chat_session)
        await session.commit()
        return thread_id


async def delete_user_chat_data(username: str) -> None:
    """删除用户聊天数据。

    参数：
        username (str)：用户名。

    返回：
        无返回值。
    """
    async with AsyncSessionLocal() as session:
        await session.execute(delete(UserChat).where(UserChat.username == username))
        await session.execute(delete(ChatSession).where(ChatSession.username == username))
        await session.commit()
