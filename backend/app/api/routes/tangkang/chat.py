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
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from langchain_core.messages import HumanMessage

from app.agent.checkpoint import persistent_agent
from app.agent.user_context import format_tangkang_user_info
from app.api.schemas import ChatFeedback, ChatRequest, ChatSessionRename
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.config.config import settings
from app.config.rate_limit import ai_rate_limiter, enforce_limit
from app.db import tangkang


logger = logging.getLogger(__name__)
router = APIRouter(tags=["TangKang AI 会话"])
DISCLAIMER = "以上内容仅供健康管理参考，不构成诊断或治疗建议；如身体不适，请及时咨询医生。"


def _thread_id(session_id: int) -> str:
    """线程ID。

    功能说明：线程ID。

    参数：
        session_id（int）：数据库会话对象。

    返回：
        str：函数处理结果。
    """
    return f"tk-{session_id}"


def _parse_session_ref(reference: str) -> Optional[int]:
    """解析会话引用。

    功能说明：解析会话引用。

    参数：
        reference（str）：入参 reference。

    返回：
        Optional[int]（int）：函数处理结果。
    """
    value = reference.strip()
    if value.startswith("tk-"):
        value = value[3:]
    return int(value) if value.isdigit() and int(value) > 0 else None


def _message_payload(row: dict) -> dict:
    """消息数据。

    功能说明：消息数据。

    参数：
        row（dict）：行。

    返回：
        dict：函数处理结果。
    """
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
    """已拥有会话。

    功能说明：已拥有会话。

    参数：
        session_id（int）：数据库会话对象。
        user_id（int）：用户 ID。

    返回：
        Optional[dict]（dict）：函数处理结果。
    """
    return await tangkang.fetch_one(
        "SELECT * FROM tk_ai_session WHERE id=%s AND user_id=%s",
        (session_id, user_id),
    )


@router.post("/chat")
async def tangkang_chat(
    req: ChatRequest,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    """糖康聊天（接口 POST /chat）。

    功能说明：后端接口 POST /chat 的处理函数，糖康聊天并返回结果。

    参数：
        req（ChatRequest，聊天请求）：请求对象。
        current_user（TkUserContext，糖康用户上下文）：当前登录用户。

    返回：
        dict：包含 reply、thread_id、session_id、user_message_id、assistant_message_id 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
    """
    await enforce_limit(ai_rate_limiter, f"user:{current_user.id}")
    if req.thread_id:
        session_id = _parse_session_ref(req.thread_id)
        if session_id is None or await _owned_session(session_id, current_user.id) is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        created_new = False
    else:
        title = req.user_query.strip()[:100] or "新对话"
        async with tangkang.connection() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    "INSERT INTO tk_ai_session (user_id, session_title, scene) VALUES (%s, %s, 1)",
                    (current_user.id, title),
                )
                session_id = int(cursor.lastrowid)
        created_new = True

    thread_id = _thread_id(session_id)
    config = {
        "configurable": {
            "thread_id": thread_id,
            "username": current_user.username,
            "user_id": current_user.id,
        }
    }
    input_data = {
        "messages": [HumanMessage(req.user_query)],
        "user_info": format_tangkang_user_info(current_user),
        "username": current_user.username,
        "rewrite_content": "",
        "knowledge_content": "",
    }
    async with persistent_agent.thread_lock(thread_id):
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
                try:
                    await persistent_agent.delete_thread(thread_id, acquire_lock=False)
                    await tangkang.execute(
                        "DELETE FROM tk_ai_session WHERE id=%s AND user_id=%s",
                        (session_id, current_user.id),
                    )
                except Exception:
                    logger.exception("AI 超时后的 TangKang 临时会话清理失败")
            raise HTTPException(status_code=504, detail="AI 响应超时，请稍后重试") from exc
        except Exception as exc:
            if created_new:
                try:
                    await persistent_agent.delete_thread(thread_id, acquire_lock=False)
                    await tangkang.execute(
                        "DELETE FROM tk_ai_session WHERE id=%s AND user_id=%s",
                        (session_id, current_user.id),
                    )
                except Exception:
                    logger.exception("AI 失败后的 TangKang 临时会话清理失败")
            raise HTTPException(status_code=502, detail="AI 服务暂时不可用，请稍后重试") from exc

        if "仅供参考" not in answer:
            answer = answer.rstrip() + "\n\n" + DISCLAIMER
        async with tangkang.connection() as conn:
            try:
                await conn.begin()
                async with conn.cursor() as cursor:
                    await cursor.execute(
                        "INSERT INTO tk_ai_message (session_id, user_id, role, content) VALUES (%s, %s, 1, %s)",
                        (session_id, current_user.id, req.user_query),
                    )
                    user_message_id = int(cursor.lastrowid)
                    await cursor.execute(
                        "INSERT INTO tk_ai_message (session_id, user_id, role, content) VALUES (%s, %s, 2, %s)",
                        (session_id, current_user.id, answer),
                    )
                    assistant_message_id = int(cursor.lastrowid)
                    await cursor.execute(
                        """
                        UPDATE tk_ai_session
                           SET message_count = message_count + 2,
                               last_message_at = NOW()
                         WHERE id=%s AND user_id=%s
                        """,
                        (session_id, current_user.id),
                    )
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise
    return {
        "reply": answer,
        "thread_id": thread_id,
        "session_id": session_id,
        "user_message_id": user_message_id,
        "assistant_message_id": assistant_message_id,
    }


@router.get("/chat/history")
async def tangkang_chat_history(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    thread_id: Optional[str] = Query(None, max_length=100),
    keyword: Optional[str] = Query(None, max_length=50),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """糖康聊天历史（接口 GET /chat/history）。

    功能说明：后端接口 GET /chat/history 的处理函数，糖康聊天历史并返回结果。

    参数：
        current_user（TkUserContext，糖康用户上下文）：当前登录用户。
        thread_id（Optional[str]，str）：记录 ID。
        keyword（Optional[str]，str）：搜索关键词。
        page（int）：页码。
        page_size（int）：每页数量。

    返回：
        dict：包含 items、total、page、page_size、keyword 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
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
        escaped = (
            keyword_text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        like = f"%{escaped}%"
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
    """删除糖康聊天历史（接口 DELETE /chat/history/{session_ref}）。

    功能说明：后端接口 DELETE /chat/history/{session_ref} 的处理函数，删除糖康聊天历史并返回结果。

    参数：
        session_ref（str）：数据库会话对象。
        current_user（TkUserContext，糖康用户上下文）：当前登录用户。

    返回：
        dict：包含 msg 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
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
    """重命名糖康聊天历史（接口 PUT /chat/history/{session_ref}）。

    功能说明：后端接口 PUT /chat/history/{session_ref} 的处理函数，重命名糖康聊天历史并返回结果。

    参数：
        session_ref（str）：数据库会话对象。
        req（ChatSessionRename，聊天会话Rename）：请求对象。
        current_user（TkUserContext，糖康用户上下文）：当前登录用户。

    返回：
        dict：包含 msg、id、thread_id、session_title 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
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
    """清空糖康聊天历史（接口 DELETE /chat/history）。

    功能说明：后端接口 DELETE /chat/history 的处理函数，清空糖康聊天历史并返回结果。

    参数：
        current_user（TkUserContext，糖康用户上下文）：当前登录用户。

    返回：
        dict：包含 msg、deleted 字段的响应字典。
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
    """糖康聊天反馈（接口 POST /chat/messages/{message_id}/feedback）。

    功能说明：后端接口 POST /chat/messages/{message_id}/feedback 的处理函数，糖康聊天反馈并返回结果。

    参数：
        message_id（int）：记录 ID。
        item（ChatFeedback，聊天Feedback）：单条数据对象。
        current_user（TkUserContext，糖康用户上下文）：当前登录用户。

    返回：
        dict：包含 msg、feedback 字段的响应字典。

    异常：
        HTTPException：业务校验不通过、参数非法或资源不存在时抛出，携带对应的 HTTP 状态码与错误说明。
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
