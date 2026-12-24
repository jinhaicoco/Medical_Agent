"""AI 问答接口路由模块（FastAPI APIRouter）。

包含以下接口：
- POST /chat：聊天端点
- GET /chat/history：聊天历史
- DELETE /chat/history/{session_ref}：删除聊天历史
"""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from langchain_core.messages import HumanMessage

from app.agent.checkpoint import persistent_agent
from app.agent.user_context import format_user_info
from app.api.dependencies import get_current_user
from app.api.schemas import ChatRequest
from app.config.config import settings
from app.config.rate_limit import ai_rate_limiter, enforce_limit
from app.db.models import User
from app.db.repositories.chat import (
    append_exchange,
    delete_session,
    get_or_create_session,
    list_messages,
    list_sessions,
    resolve_session,
)


logger = logging.getLogger(__name__)
router = APIRouter(tags=["AI 会话"])
DISCLAIMER = "以上内容仅供健康管理参考，不构成诊断或治疗建议；如身体不适，请及时咨询医生。"


@router.post("/chat")
async def chat_endpoint(req: ChatRequest, current_user: User = Depends(get_current_user)):
    """聊天端点（POST /chat）。

    参数：
        req (ChatRequest)：请求对象。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 reply、thread_id、session_id 字段的字典。

    异常：
        HTTPException(404)：会话不存在或无权访问。
        HTTPException(504)：AI 响应超时，请稍后重试。
        HTTPException(502)：AI 服务暂时不可用，请稍后重试。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    await enforce_limit(ai_rate_limiter, f"user:{current_user.username}")
    chat_session = await get_or_create_session(current_user.username, req.thread_id, req.user_query)
    if chat_session is None:
        raise HTTPException(status_code=404, detail="会话不存在或无权访问")
    thread_id = chat_session["thread_id"]
    config = {
        "configurable": {
            "thread_id": thread_id,
            "username": current_user.username,
        }
    }
    input_data = {
        "messages": [HumanMessage(req.user_query)],
        "user_info": format_user_info(current_user),
        "username": current_user.username,
        "rewrite_content": "",
        "knowledge_content": "",
    }
    async with persistent_agent.thread_lock(thread_id):
        if await resolve_session(current_user.username, thread_id) is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        try:
            graph_result = await asyncio.wait_for(
                persistent_agent.invoke(input_data, config),
                timeout=settings.AI_REQUEST_TIMEOUT_SECONDS,
            )
            response = graph_result["messages"][-1].content
            if not isinstance(response, str):
                response = str(response)
        except asyncio.TimeoutError as exc:
            if req.thread_id is None:
                try:
                    await persistent_agent.delete_thread(thread_id, acquire_lock=False)
                    await delete_session(current_user.username, str(chat_session["id"]))
                except Exception:
                    logger.exception("AI 超时后的临时数据清理失败")
            raise HTTPException(status_code=504, detail="AI 响应超时，请稍后重试") from exc
        except Exception as exc:
            if req.thread_id is None:
                try:
                    await persistent_agent.delete_thread(thread_id, acquire_lock=False)
                    await delete_session(current_user.username, str(chat_session["id"]))
                except Exception:
                    logger.exception("新会话失败后的临时数据清理失败")
            raise HTTPException(status_code=502, detail="AI 服务暂时不可用，请稍后重试") from exc
        if "仅供参考" not in response:
            response = response.rstrip() + "\n\n" + DISCLAIMER
        await append_exchange(current_user.username, thread_id, req.user_query, response)
    return {
        "reply": response,
        "thread_id": thread_id,
        "session_id": chat_session["id"],
    }


@router.get("/chat/history")
async def chat_history(
    current_user: User = Depends(get_current_user),
    thread_id: Optional[str] = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """聊天历史（GET /chat/history）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        thread_id (Optional[str])：记录 ID。
        page (int)：页码。
        page_size (int)：每页数量。

    返回：
        结果：处理后的 result（聊天历史（GET /chat/history） 的结果）。

    异常：
        HTTPException(404)：会话不存在或无权访问。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if thread_id:
        result = await list_messages(current_user.username, thread_id, page, page_size)
        if result is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        return result
    return await list_sessions(current_user.username, page, page_size)


@router.delete("/chat/history/{session_ref}")
async def delete_chat_history(session_ref: str, current_user: User = Depends(get_current_user)):
    """删除聊天历史（DELETE /chat/history/{session_ref}）。

    参数：
        session_ref (str)：数据库会话对象。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：会话不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    session = await resolve_session(current_user.username, session_ref)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在或无权删除")
    thread_id = session["thread_id"]
    async with persistent_agent.thread_lock(thread_id):
        # 先清 checkpoint，再删数据库；任一步失败都可凭仍存在的会话记录重试。
        await persistent_agent.delete_thread(thread_id, acquire_lock=False)
        deleted_thread = await delete_session(current_user.username, session_ref)
        if deleted_thread is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权删除")
    return {"msg": "会话及聊天记录已删除"}
