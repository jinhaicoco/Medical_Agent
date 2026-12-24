"""FastAPI 使用的 LangGraph 持久化 checkpointer 生命周期管理。"""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langchain_core.messages import RemoveMessage
from sqlalchemy.engine import make_url

from app.config.config import settings


_CHECKPOINT_SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS checkpoints (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    parent_checkpoint_id TEXT,
    type TEXT,
    checkpoint BLOB,
    metadata BLOB,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);
CREATE TABLE IF NOT EXISTS writes (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    channel TEXT NOT NULL,
    type TEXT,
    value BLOB,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);
"""


async def setup_checkpointer(saver: AsyncSqliteSaver) -> None:
    """兼容 aiosqlite 0.22（其 Connection 不再提供 is_alive）。"""
    if hasattr(saver.conn, "is_alive"):
        await saver.setup()
        return
    async with saver.lock:
        if saver.is_setup:
            return
        async with saver.conn.executescript(_CHECKPOINT_SCHEMA):
            await saver.conn.commit()
        saver.is_setup = True


class PersistentAgentManager:
    """Persistent智能体Manager类：Persistent智能体Manager。"""
    def __init__(self):
        """初始化实例属性。

        功能说明：初始化实例属性。

        返回：
            无返回值（None）。
        """
        self._graph = None
        self._saver: Optional[AsyncSqliteSaver] = None
        self._context = None
        # Python 3.9 在没有运行事件循环的线程中无法于导入时创建 asyncio.Lock，故惰性初始化。
        self._init_lock: Optional[asyncio.Lock] = None
        self._thread_locks: dict[str, asyncio.Lock] = {}
        self._lock_users: dict[str, int] = {}

    @property
    def init_lock(self) -> asyncio.Lock:
        """初始化加锁。

        功能说明：初始化加锁。

        返回：
            asyncio.Lock（asyncioLock）：函数处理结果。
        """
        if self._init_lock is None:
            self._init_lock = asyncio.Lock()
        return self._init_lock

    async def _open_saver(self):
        """打开保存器。

        功能说明：打开保存器。

        返回：
            返回处理结果。

        异常：
            RuntimeError：运行环境或状态异常时抛出。
        """
        if self._saver is not None:
            return self._saver
        url = make_url(settings.CHECKPOINT_DATABASE_URL)
        if url.get_backend_name() != "sqlite" or not url.database:
            raise RuntimeError("CHECKPOINT_DATABASE_URL 必须指向 SQLite 数据库")
        path = Path(url.database)
        if not path.is_absolute():
            path = Path.cwd() / path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._context = AsyncSqliteSaver.from_conn_string(str(path))
        self._saver = await self._context.__aenter__()
        await setup_checkpointer(self._saver)
        return self._saver

    async def check_ready(self) -> None:
        """校验就绪。

        功能说明：校验就绪。

        返回：
            无返回值（None）。
        """
        async with self.init_lock:
            saver = await self._open_saver()
        async with saver.lock:
            async with saver.conn.execute("SELECT 1") as cursor:
                await cursor.fetchone()

    async def get_graph(self):
        """获取图。

        功能说明：获取图。

        返回：
            返回处理结果。
        """
        if self._graph is not None:
            return self._graph
        async with self.init_lock:
            if self._graph is not None:
                return self._graph
            await self._open_saver()
            from app.agent.workflow import build_agent_graph

            self._graph = build_agent_graph(checkpointer=self._saver)
            return self._graph

    @asynccontextmanager
    async def thread_lock(self, thread_id: str):
        """线程加锁。

        功能说明：线程加锁。

        参数：
            thread_id（str）：记录 ID。

        返回：
            无返回值（None）。
        """
        lock = self._thread_locks.setdefault(thread_id, asyncio.Lock())
        self._lock_users[thread_id] = self._lock_users.get(thread_id, 0) + 1
        try:
            async with lock:
                yield
        finally:
            self._lock_users[thread_id] -= 1
            if self._lock_users[thread_id] == 0 and not lock.locked():
                self._thread_locks.pop(thread_id, None)
                self._lock_users.pop(thread_id, None)

    async def invoke(self, input_data: dict, config: dict, max_messages: int = 20):
        """调用方必须持有同一 thread_id 的 thread_lock，覆盖历史写入。"""
        graph = await self.get_graph()
        snapshot = await graph.aget_state(config)
        old_messages = list(snapshot.values.get("messages", [])) if snapshot.values else []
        if len(old_messages) > max_messages:
            remove = [
                RemoveMessage(id=message.id)
                for message in old_messages[:-max_messages]
                if getattr(message, "id", None)
            ]
            input_data = {**input_data, "messages": remove + input_data["messages"]}
        return await graph.ainvoke(input_data, config)

    async def delete_thread(self, thread_id: str, acquire_lock: bool = True) -> None:
        """删除线程。

        功能说明：删除线程。

        参数：
            thread_id（str）：记录 ID。
            acquire_lock（bool）：获取加锁。

        返回：
            无返回值（None）。
        """
        async with self.init_lock:
            saver = await self._open_saver()
        if acquire_lock:
            async with self.thread_lock(thread_id):
                await saver.adelete_thread(thread_id)
        else:
            await saver.adelete_thread(thread_id)

    async def close(self) -> None:
        """关闭。

        功能说明：关闭。

        返回：
            无返回值（None）。
        """
        if self._context is not None:
            await self._context.__aexit__(None, None, None)
        self._context = None
        self._saver = None
        self._graph = None


persistent_agent = PersistentAgentManager()
