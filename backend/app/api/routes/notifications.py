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
    return await list_notifications(
        current_user.username,
        page,
        page_size,
        unread_only,
    )


@router.get("/notifications/unread-count")
async def notification_unread_count(current_user: User = Depends(get_current_user)):
    result = await list_notifications(
        current_user.username,
        page=1,
        page_size=1,
        unread_only=True,
    )
    return {"unread_count": result["total"]}


@router.post("/notifications/read-all")
async def read_all_notifications(current_user: User = Depends(get_current_user)):
    count = await mark_all_notifications_read(current_user.username)
    return {"marked_read": count}


@router.post("/notifications/{notification_id}/read")
async def read_notification(
    notification_id: int,
    current_user: User = Depends(get_current_user),
):
    if not await mark_notification_read(current_user.username, notification_id):
        raise HTTPException(status_code=404, detail="通知不存在或无权访问")
    return {"msg": "通知已标记为已读"}


@router.delete("/notifications/{notification_id}")
async def remove_notification(
    notification_id: int,
    current_user: User = Depends(get_current_user),
):
    if not await dismiss_notification(current_user.username, notification_id):
        raise HTTPException(status_code=404, detail="通知不存在或无权删除")
    return {"msg": "通知已从收件箱移除"}


@router.get("/notifications/preferences")
async def notification_preferences(current_user: User = Depends(get_current_user)):
    return await get_preferences(current_user.username)


@router.put("/notifications/preferences")
async def update_notification_preferences(
    item: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
):
    return await update_preferences(
        current_user.username,
        item.model_dump(exclude_unset=True),
    )
