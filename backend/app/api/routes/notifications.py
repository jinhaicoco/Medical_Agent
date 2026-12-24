"""通知接口路由模块（FastAPI APIRouter）。

包含以下接口：
- GET /notifications：通知
- GET /notifications/unread-count：通知未读统计
- POST /notifications/read-all：读取全部通知
- POST /notifications/{notification_id}/read：读取通知
- DELETE /notifications/{notification_id}：移除通知
- GET /notifications/preferences：通知偏好设置
- PUT /notifications/preferences：更新通知偏好设置
"""
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_current_user
from app.api.schemas import NotificationPreferencesUpdate
from app.db.models import User
from app.services.notification_service import (
    dismiss_notification,
    get_preferences,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    update_preferences,
)


router = APIRouter(tags=["通知中心"])


@router.get("/notifications")
async def notifications(
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    unread_only: bool = Query(False),
):
    """通知（GET /notifications）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。
        page (int)：页码。
        page_size (int)：每页数量。
        unread_only (bool)：未读仅。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return await list_notifications(
        current_user.username,
        page,
        page_size,
        unread_only,
    )


@router.get("/notifications/unread-count")
async def notification_unread_count(current_user: User = Depends(get_current_user)):
    """通知未读统计（GET /notifications/unread-count）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 unread_count 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    result = await list_notifications(
        current_user.username,
        page=1,
        page_size=1,
        unread_only=True,
    )
    return {"unread_count": result["total"]}


@router.post("/notifications/read-all")
async def read_all_notifications(current_user: User = Depends(get_current_user)):
    """读取全部通知（POST /notifications/read-all）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 marked_read 字段的字典。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    count = await mark_all_notifications_read(current_user.username)
    return {"marked_read": count}


@router.post("/notifications/{notification_id}/read")
async def read_notification(
    notification_id: int,
    current_user: User = Depends(get_current_user),
):
    """读取通知（POST /notifications/{notification_id}/read）。

    参数：
        notification_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：通知不存在或无权访问。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await mark_notification_read(current_user.username, notification_id):
        raise HTTPException(status_code=404, detail="通知不存在或无权访问")
    return {"msg": "通知已标记为已读"}


@router.delete("/notifications/{notification_id}")
async def remove_notification(
    notification_id: int,
    current_user: User = Depends(get_current_user),
):
    """移除通知（DELETE /notifications/{notification_id}）。

    参数：
        notification_id (int)：记录 ID。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        dict：包含 msg 字段的字典。

    异常：
        HTTPException(404)：通知不存在或无权删除。
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    if not await dismiss_notification(current_user.username, notification_id):
        raise HTTPException(status_code=404, detail="通知不存在或无权删除")
    return {"msg": "通知已从收件箱移除"}


@router.get("/notifications/preferences")
async def notification_preferences(current_user: User = Depends(get_current_user)):
    """通知偏好设置（GET /notifications/preferences）。

    参数：
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return await get_preferences(current_user.username)


@router.put("/notifications/preferences")
async def update_notification_preferences(
    item: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
):
    """更新通知偏好设置（PUT /notifications/preferences）。

    参数：
        item (NotificationPreferencesUpdate)：已通过 Pydantic 校验的请求体。
        current_user (User)：当前登录用户（由鉴权依赖解析）。

    返回：
        返回函数处理后的结果。

    异常：
        HTTPException(401)：未登录、令牌无效/过期或账号已被禁用（由鉴权依赖抛出）。
    """
    return await update_preferences(
        current_user.username,
        item.model_dump(exclude_unset=True),
    )
