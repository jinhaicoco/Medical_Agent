"""糖康模式（tangkang schema）AI 问答接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /chat：糖康聊天
- GET /chat/history：糖康聊天历史
- DELETE /chat/history/{session_ref}：删除糖康聊天历史
- PUT /chat/history/{session_ref}：重命名糖康聊天历史
- DELETE /chat/history：清空糖康聊天历史
- POST /chat/messages/{message_id}/feedback：糖康聊天反馈

说明：数据读写通过 app.db.tangkang 调用 MySQL 存储过程完成。
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage

from app.agent.checkpoint import persistent_agent
from app.agent.user_context import format_tangkang_user_info
from app.api.common import like_contains
from app.api.schemas import ChatFeedback, ChatRequest, ChatSessionRename
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.config.config import settings
from app.config.rate_limit import ai_rate_limiter, enforce_limit
from app.db import tangkang


logger = logging.getLogger(__name__)
router = APIRouter(tags=["TangKang AI 会话"])
DISCLAIMER = "以上内容仅供健康管理参考，不构成诊断或治疗建议；如身体不适，请及时咨询医生。"


def _thread_id(session_id: int) -> str:
    """把会话主键转换为 LangGraph checkpoint 的线程 ID（前缀 ``tk-`` 隔离旧版会话）。"""
    return f"tk-{session_id}"


def _parse_session_ref(reference: str) -> Optional[int]:
    """解析前端传入的会话引用：接受 ``tk-12`` 或 ``12``，非法/非正数返回 None。"""
    value = reference.strip()
    if value.startswith("tk-"):
        value = value[3:]
    return int(value) if value.isdigit() and int(value) > 0 else None


def _message_payload(row: dict) -> dict:
    """把 ``tk_ai_message`` 行转换为接口字段；role 1=用户，其余视为助手。"""
    return {
        "id": int(row["id"]),
        "role": "user" if int(row["role"]) == 1 else "assistant",
        "content": row["content"],
        "ref_type": row["ref_type"],
        "ref_id": row["ref_id"],
        "feedback": int(row["feedback"]),
        "created_at": row["created_at"],
    }


async def _owned_session(session_id: int, user_id: int) -> Optional[dict]:
    """按「会话 ID + 用户 ID」查询会话，保证用户只能访问自己的会话。"""
    return await tangkang.fetch_one(
        "SELECT * FROM tk_ai_session WHERE id=%s AND user_id=%s",
        (session_id, user_id),
    )


async def _create_session(user_id: int, user_query: str) -> int:
    """为新对话创建 ``tk_ai_session`` 记录，标题取用户问题的前 100 个字符。"""
    title = user_query.strip()[:100] or "新对话"
    async with tangkang.connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                "INSERT INTO tk_ai_session (user_id, session_title, scene) VALUES (%s, %s, 1)",
                (user_id, title),
            )
            return int(cursor.lastrowid)


async def _cleanup_temp_session(session_id: int, user_id: int, thread_id: str, reason: str) -> None:
    """新建会话在模型调用失败/超时时回滚：删除 checkpoint 线程与刚建的会话行。

    清理本身失败只记录日志，不能覆盖原始的 504/502 业务异常。
    """
    try:
        await persistent_agent.delete_thread(thread_id, acquire_lock=False)
        await tangkang.execute(
            "DELETE FROM tk_ai_session WHERE id=%s AND user_id=%s",
            (session_id, user_id),
        )
    except Exception:
        logger.exception("AI %s后的 TangKang 临时会话清理失败", reason)


def _agent_config(session_id: int, current_user: TkUserContext) -> dict:
    """构造 LangGraph 运行配置：线程与会话绑定，用户身份供工具读取。"""
    return {
        "configurable": {
            "thread_id": _thread_id(session_id),
            "username": current_user.username,
            "user_id": current_user.id,
        }
    }


def _agent_input(req: ChatRequest, current_user: TkUserContext) -> dict:
    """构造本轮对话的初始状态（用户消息与健康上下文）。"""
    return {
        "messages": [HumanMessage(req.user_query)],
        "user_info": format_tangkang_user_info(current_user),
        "username": current_user.username,
        "rewrite_content": "",
        "knowledge_content": "",
        "knowledge_sources": [],
    }


async def _persist_messages(session_id: int, user_id: int, query: str, answer: str) -> tuple[int, int]:
    """在同一事务内写入用户/助手两条消息并更新会话计数与最后活跃时间。

    任一步失败整体回滚，避免出现只有一条消息的半成品会话。
    """
    async with tangkang.connection() as conn:
        try:
            await conn.begin()
            async with conn.cursor() as cursor:
                await cursor.execute(
                    "INSERT INTO tk_ai_message (session_id, user_id, role, content) VALUES (%s, %s, 1, %s)",
                    (session_id, user_id, query),
                )
                user_message_id = int(cursor.lastrowid)
                await cursor.execute(
                    "INSERT INTO tk_ai_message (session_id, user_id, role, content) VALUES (%s, %s, 2, %s)",
                    (session_id, user_id, answer),
                )
                assistant_message_id = int(cursor.lastrowid)
                await cursor.execute(
                    """
                    UPDATE tk_ai_session
                       SET message_count = message_count + 2,
                           last_message_at = NOW()
                     WHERE id=%s AND user_id=%s
                    """,
                    (session_id, user_id),
                )
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise
    return user_message_id, assistant_message_id


def _sse_event(event: str, payload: dict) -> str:
    """把事件编码为 Server-Sent Events 文本帧（event + JSON data）。"""
    data = json.dumps(payload, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {data}\n\n"


def _chunk_text(content) -> str:
    """提取模型流式分片中的纯文本内容，兼容字符串和分段列表两种格式。"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
            elif isinstance(item, str):
                parts.append(item)
        return "".join(parts)
    return ""


async def _stream_agent_events(input_data: dict, config: dict):
    """带总超时的 Agent 流式事件迭代器，超时抛出 asyncio.TimeoutError。"""
    loop = asyncio.get_event_loop()
    deadline = loop.time() + settings.AI_REQUEST_TIMEOUT_SECONDS
    agen = persistent_agent.astream(input_data, config)
    try:
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise asyncio.TimeoutError
            try:
                item = await asyncio.wait_for(agen.__anext__(), timeout=remaining)
            except StopAsyncIteration:
                break
            yield item
    finally:
        try:
            await agen.aclose()
        except Exception:
            pass


@router.post("/chat")
async def tangkang_chat(
    req: ChatRequest,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康 AI 对话（POST /chat）：复用已有会话或自动新建会话，返回助手回复。

    处理流程：
    1. 按用户限流；
    2. 有 ``thread_id`` 时校验归属，否则插入新会话记录；
    3. 在线程锁内二次校验归属并调用 Agent（带超时）；新建会话失败时回滚清理；
    4. 回复缺少声明时追加免责声明，事务内写入两条消息并更新会话计数。

    异常：
        HTTPException(404)：会话不存在或无权访问。
        HTTPException(504)：AI 响应超时，请稍后重试。
        HTTPException(502)：AI 服务暂时不可用，请稍后重试。
        HTTPException(429)：超过 AI 对话配额。
        HTTPException(401)：未登录、令牌无效或账号失效（由鉴权依赖抛出）。
    """
    await enforce_limit(ai_rate_limiter, f"user:{current_user.id}")

    # 已有会话直接校验归属；没有 thread_id 则开启新会话。
    if req.thread_id:
        session_id = _parse_session_ref(req.thread_id)
        if session_id is None or await _owned_session(session_id, current_user.id) is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        created_new = False
    else:
        session_id = await _create_session(current_user.id, req.user_query)
        created_new = True

    thread_id = _thread_id(session_id)
    config = _agent_config(session_id, current_user)
    input_data = _agent_input(req, current_user)

    # 同一线程串行执行，避免并发请求打乱同一会话的消息顺序。
    async with persistent_agent.thread_lock(thread_id):
        # 加锁期间会话可能已被其他请求删除，进入模型调用前再校验一次。
        if not created_new and await _owned_session(session_id, current_user.id) is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        try:
            graph_result = await asyncio.wait_for(
                persistent_agent.invoke(input_data, config),
                timeout=settings.AI_REQUEST_TIMEOUT_SECONDS,
            )
            answer = graph_result["messages"][-1].content
            if not isinstance(answer, str):
                answer = str(answer)
        except asyncio.TimeoutError as exc:
            if created_new:
                await _cleanup_temp_session(session_id, current_user.id, thread_id, "超时")
            raise HTTPException(status_code=504, detail="AI 响应超时，请稍后重试") from exc
        except Exception as exc:
            if created_new:
                await _cleanup_temp_session(session_id, current_user.id, thread_id, "失败")
            raise HTTPException(status_code=502, detail="AI 服务暂时不可用，请稍后重试") from exc

        # 模型回复未自带声明时补上固定免责声明，满足医疗内容合规要求。
        if "仅供参考" not in answer:
            answer = answer.rstrip() + "\n\n" + DISCLAIMER
        user_message_id, assistant_message_id = await _persist_messages(
            session_id, current_user.id, req.user_query, answer
        )

    return {
        "reply": answer,
        "thread_id": thread_id,
        "session_id": session_id,
        "user_message_id": user_message_id,
        "assistant_message_id": assistant_message_id,
        "sources": graph_result.get("knowledge_sources", []),
    }


@router.post("/chat/stream")
async def tangkang_chat_stream(
    req: ChatRequest,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康 AI 流式对话（POST /chat/stream），通过 SSE 推送生成过程。

    事件类型：
        meta：会话信息（thread_id、session_id）；
        delta：模型生成的一小段文本；
        done：生成结束，包含完整回复、会话信息与命中的参考资料列表；
        error：生成失败或超时，包含 status 与 message。

    参数：
        req (ChatRequest)：用户问题及可选的会话 thread_id。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        StreamingResponse：text/event-stream 流式响应。

    异常：
        HTTPException(404)：会话不存在或无权访问（流开始前校验）。
        HTTPException(429)：超过 AI 对话配额（流开始前校验）。
        HTTPException(401)：未登录、令牌无效或账号失效（由鉴权依赖抛出）。
    """
    await enforce_limit(ai_rate_limiter, f"user:{current_user.id}")

    if req.thread_id:
        session_id = _parse_session_ref(req.thread_id)
        if session_id is None or await _owned_session(session_id, current_user.id) is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        created_new = False
    else:
        session_id = await _create_session(current_user.id, req.user_query)
        created_new = True

    thread_id = _thread_id(session_id)
    config = _agent_config(session_id, current_user)
    input_data = _agent_input(req, current_user)

    async def event_generator():
        async with persistent_agent.thread_lock(thread_id):
            if not created_new and await _owned_session(session_id, current_user.id) is None:
                yield _sse_event("error", {"status": 404, "message": "会话不存在或无权访问"})
                return

            yield _sse_event(
                "meta", {"thread_id": thread_id, "session_id": session_id}
            )
            latest_state = {}
            streamed_parts = []
            try:
                async for mode, data in _stream_agent_events(input_data, config):
                    if mode == "messages":
                        chunk, metadata = data
                        if (metadata or {}).get("langgraph_node") != "llm_call":
                            continue
                        text = _chunk_text(getattr(chunk, "content", ""))
                        if text:
                            streamed_parts.append(text)
                            yield _sse_event("delta", {"content": text})
                    elif mode == "values" and isinstance(data, dict):
                        latest_state = data

                messages = latest_state.get("messages") or []
                answer = messages[-1].content if messages else ""
                if not isinstance(answer, str):
                    answer = str(answer)
                if not answer:
                    answer = "".join(streamed_parts)
                if not answer:
                    raise RuntimeError("模型返回空回复")

                if "仅供参考" not in answer:
                    answer = answer.rstrip() + "\n\n" + DISCLAIMER
                user_message_id, assistant_message_id = await _persist_messages(
                    session_id, current_user.id, req.user_query, answer
                )
                sources = latest_state.get("knowledge_sources") or []
                yield _sse_event(
                    "done",
                    {
                        "reply": answer,
                        "thread_id": thread_id,
                        "session_id": session_id,
                        "user_message_id": user_message_id,
                        "assistant_message_id": assistant_message_id,
                        "sources": sources,
                    },
                )
            except asyncio.TimeoutError:
                if created_new:
                    await _cleanup_temp_session(session_id, current_user.id, thread_id, "超时")
                yield _sse_event(
                    "error", {"status": 504, "message": "AI 响应超时，请稍后重试"}
                )
            except asyncio.CancelledError:
                if created_new:
                    await _cleanup_temp_session(session_id, current_user.id, thread_id, "中断")
                raise
            except Exception:
                logger.exception("糖康 AI 流式回复失败")
                if created_new:
                    await _cleanup_temp_session(session_id, current_user.id, thread_id, "失败")
                yield _sse_event(
                    "error", {"status": 502, "message": "AI 服务暂时不可用，请稍后重试"}
                )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/chat/history")
async def tangkang_chat_history(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    thread_id: Optional[str] = Query(None, max_length=100),
    keyword: Optional[str] = Query(None, max_length=50),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """糖康聊天历史（GET /chat/history）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。
        thread_id (Optional[str])：记录 ID。
        keyword (Optional[str])：搜索关键词。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        dict：包含 session、items、total、page、page_size、keyword 字段的字典。

    异常：
        HTTPException(404)：会话不存在或无权访问。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if thread_id:
        session_id = _parse_session_ref(thread_id)
        if session_id is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        chat_session = await _owned_session(session_id, current_user.id)
        if chat_session is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        total_row = await tangkang.fetch_one(
            "SELECT COUNT(*) AS total FROM tk_ai_message WHERE session_id=%s AND user_id=%s",
            (session_id, current_user.id),
        )
        rows = await tangkang.fetch_all(
            """
            SELECT id, role, content, ref_type, ref_id, feedback, created_at
              FROM tk_ai_message
             WHERE session_id=%s AND user_id=%s
             ORDER BY id ASC LIMIT %s OFFSET %s
            """,
            (session_id, current_user.id, page_size, (page - 1) * page_size),
        )
        return {
            "session": {
                "id": session_id,
                "thread_id": _thread_id(session_id),
                "title": chat_session["session_title"],
            },
            "items": [_message_payload(row) for row in rows],
            "total": int(total_row["total"]) if total_row else 0,
            "page": page,
            "page_size": page_size,
        }

    where_sql = "s.user_id=%s"
    count_params: tuple = (current_user.id,)
    keyword_text = (keyword or "").strip()
    if keyword_text:
        like = like_contains(keyword_text)
        where_sql += (
            " AND (s.session_title LIKE %s OR EXISTS ("
            "SELECT 1 FROM tk_ai_message m WHERE m.session_id=s.id AND m.user_id=%s AND m.content LIKE %s))"
        )
        count_params = (current_user.id, like, current_user.id, like)

    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM tk_ai_session s WHERE {where_sql}",
        count_params,
    )
    rows = await tangkang.fetch_all(
        f"""
        SELECT s.id, s.session_title, s.scene, s.message_count, s.last_message_at, s.created_at,
               (SELECT LEFT(m.content, 60)
                  FROM tk_ai_message m
                 WHERE m.session_id = s.id
                 ORDER BY m.id DESC LIMIT 1) AS last_message
          FROM tk_ai_session s
         WHERE {where_sql}
         ORDER BY s.last_message_at DESC, s.id DESC LIMIT %s OFFSET %s
        """,
        count_params + (page_size, (page - 1) * page_size),
    )
    return {
        "items": [
            {**row, "thread_id": _thread_id(int(row["id"]))}
            for row in rows
        ],
        "total": int(total_row["total"]) if total_row else 0,
        "page": page,
        "page_size": page_size,
        "keyword": keyword_text,
    }


@router.delete("/chat/history/{session_ref}")
async def delete_tangkang_chat_history(
    session_ref: str,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """删除糖康聊天历史（DELETE /chat/history/{session_ref}）。

    参数：
        session_ref (str)：数据库会话对象。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：会话不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    session_id = _parse_session_ref(session_ref)
    if session_id is None or await _owned_session(session_id, current_user.id) is None:
        raise HTTPException(status_code=404, detail="会话不存在或无权删除")
    thread_id = _thread_id(session_id)
    async with persistent_agent.thread_lock(thread_id):
        # 先删 checkpoint 再删业务会话，失败时用户可凭会话记录重试。
        await persistent_agent.delete_thread(thread_id, acquire_lock=False)
        await tangkang.execute(
            "DELETE FROM tk_ai_session WHERE id=%s AND user_id=%s",
            (session_id, current_user.id),
        )
    return {"msg": "会话及聊天记录已删除"}


@router.put("/chat/history/{session_ref}")
async def rename_tangkang_chat_history(
    session_ref: str,
    req: ChatSessionRename,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """重命名糖康聊天历史（PUT /chat/history/{session_ref}）。

    参数：
        session_ref (str)：数据库会话对象。
        req (ChatSessionRename)：请求对象。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、id、thread_id、session_title 字段的字典。

    异常：
        HTTPException(404)：会话不存在或无权修改。
        HTTPException(422)：会话标题不能为空。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    session_id = _parse_session_ref(session_ref)
    if session_id is None or await _owned_session(session_id, current_user.id) is None:
        raise HTTPException(status_code=404, detail="会话不存在或无权修改")
    title = req.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="会话标题不能为空")
    await tangkang.execute(
        "UPDATE tk_ai_session SET session_title=%s WHERE id=%s AND user_id=%s",
        (title, session_id, current_user.id),
    )
    return {
        "msg": "会话已重命名",
        "id": session_id,
        "thread_id": _thread_id(session_id),
        "session_title": title,
    }


@router.delete("/chat/history")
async def clear_tangkang_chat_history(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """清空糖康聊天历史（DELETE /chat/history）。

    参数：
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、deleted 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    rows = await tangkang.fetch_all(
        "SELECT id FROM tk_ai_session WHERE user_id=%s ORDER BY id ASC",
        (current_user.id,),
    )
    for row in rows:
        session_id = int(row["id"])
        thread_id = _thread_id(session_id)
        async with persistent_agent.thread_lock(thread_id):
            await persistent_agent.delete_thread(thread_id, acquire_lock=False)
            await tangkang.execute(
                "DELETE FROM tk_ai_session WHERE id=%s AND user_id=%s",
                (session_id, current_user.id),
            )
    return {"msg": "全部会话已清空", "deleted": len(rows)}


@router.post("/chat/messages/{message_id}/feedback")
async def tangkang_chat_feedback(
    message_id: int,
    item: ChatFeedback,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康聊天反馈（POST /chat/messages/{message_id}/feedback）。

    参数：
        message_id (int)：记录 ID。
        item (ChatFeedback)：已通过 Pydantic 校验的请求体。
        current_user (TkUserContext)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg、feedback 字段的字典。

    异常：
        HTTPException(404)：助手消息不存在或无权反馈。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    owned = await tangkang.fetch_one(
        """
        SELECT m.id, m.feedback
          FROM tk_ai_message m
          JOIN tk_ai_session s ON s.id = m.session_id
         WHERE m.id=%s AND m.role=2 AND s.user_id=%s
        """,
        (message_id, current_user.id),
    )
    if owned is None:
        raise HTTPException(status_code=404, detail="助手消息不存在或无权反馈")
    if int(owned["feedback"]) != item.feedback:
        await tangkang.execute(
            "UPDATE tk_ai_message SET feedback=%s WHERE id=%s",
            (item.feedback, message_id),
        )
    return {"msg": "反馈已记录", "feedback": item.feedback}
