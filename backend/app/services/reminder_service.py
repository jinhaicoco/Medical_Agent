"""微信订阅消息提醒调度。

发送前原子占用幂等键并预留订阅次数，避免并发重复发送；失败/跳过在租约到期后
允许有限重试。微信接口不支持幂等，因此极端进程崩溃仍遵循至少一次投递语义。
"""

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError

from app.config.config import settings
from app.db.models import AsyncSessionLocal, ReminderLog, ReminderSubscription, User
from app.db.repositories.medicine_plan import due_reminders
from app.services.notification_service import can_send_wechat
from app.services.wechat_token import get_wechat_access_token


MAX_ATTEMPTS = 3
CLAIM_LEASE = timedelta(minutes=2)


async def _claim_reminder(base_log: dict) -> Optional[dict]:
    """领取提醒。

    参数：
        base_log (dict)：基础日志。

    返回：
        dict：包含 key、claim_id 字段的字典。
    """
    now = datetime.now()
    claim_id = str(uuid.uuid4())
    async with AsyncSessionLocal() as session:
        session.add(
            ReminderLog(
                **base_log,
                status="processing",
                attempts=1,
                lease_until=now + CLAIM_LEASE,
                claim_id=claim_id,
                send_time=now,
            )
        )
        try:
            await session.commit()
            return {"key": base_log["idempotency_key"], "claim_id": claim_id}
        except IntegrityError:
            await session.rollback()
        result = await session.execute(
            update(ReminderLog)
            .where(
                ReminderLog.idempotency_key == base_log["idempotency_key"],
                ReminderLog.status != "sent",
                ReminderLog.attempts < MAX_ATTEMPTS,
                or_(ReminderLog.lease_until.is_(None), ReminderLog.lease_until <= now),
            )
            .values(
                status="processing",
                attempts=ReminderLog.attempts + 1,
                lease_until=now + CLAIM_LEASE,
                claim_id=claim_id,
                error=None,
                send_time=now,
            )
        )
        if result.rowcount != 1:
            return None
        await session.commit()
        return {"key": base_log["idempotency_key"], "claim_id": claim_id}


async def _reserve_subscription(username: str, template_id: str) -> Optional[dict]:
    """预占订阅。

    参数：
        username (str)：用户名。
        template_id (str)：记录 ID。

    返回：
        dict：包含 id、remaining_count、status、updated_at 字段的字典。
    """
    for _ in range(3):
        async with AsyncSessionLocal() as session:
            subscription = await session.scalar(
                select(ReminderSubscription).where(
                    ReminderSubscription.username == username,
                    ReminderSubscription.template_id == template_id,
                    ReminderSubscription.status == "active",
                    ReminderSubscription.remaining_count > 0,
                )
            )
            if subscription is None:
                return None
            remaining = subscription.remaining_count - 1
            status = "disabled" if remaining == 0 else "active"
            result = await session.execute(
                update(ReminderSubscription)
                .where(
                    ReminderSubscription.id == subscription.id,
                    ReminderSubscription.status == "active",
                    ReminderSubscription.remaining_count == subscription.remaining_count,
                )
                .values(remaining_count=remaining, status=status, updated_at=datetime.now())
            )
            if result.rowcount == 1:
                await session.commit()
                refreshed = await session.scalar(
                    select(ReminderSubscription).where(ReminderSubscription.id == subscription.id)
                )
                return {
                    "id": refreshed.id,
                    "remaining_count": refreshed.remaining_count,
                    "status": refreshed.status,
                    "updated_at": refreshed.updated_at,
                }
            await session.rollback()
    return None


async def _restore_subscription_sql(session, snapshot: dict) -> None:
    """恢复订阅SQL。

    参数：
        session：数据库会话对象。
        snapshot (dict)：参数 snapshot。

    返回：
        无返回值。
    """
    await session.execute(
        update(ReminderSubscription)
        .where(
            ReminderSubscription.id == snapshot["id"],
            ReminderSubscription.remaining_count == snapshot["remaining_count"],
            ReminderSubscription.status == snapshot["status"],
            ReminderSubscription.updated_at == snapshot["updated_at"],
        )
        .values(
            remaining_count=ReminderSubscription.remaining_count + 1,
            status="active",
            updated_at=datetime.now(),
        )
    )


async def _finish_claim(claim: dict, status: str, error: Optional[str], subscription: Optional[dict] = None) -> bool:
    """完成领取。

    参数：
        claim (dict)：领取。
        status (str)：状态值。
        error (Optional[str])：错误信息。
        subscription (Optional[dict])：订阅。

    返回：
        bool：固定返回的布尔结果。
    """
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            update(ReminderLog)
            .where(
                ReminderLog.idempotency_key == claim["key"],
                ReminderLog.claim_id == claim["claim_id"],
                ReminderLog.status == "processing",
            )
            .values(status=status, error=error, lease_until=None, send_time=datetime.now())
        )
        if result.rowcount != 1:
            await session.rollback()
            return False
        if subscription is not None and status != "sent":
            await _restore_subscription_sql(session, subscription)
        await session.commit()
        return True


async def _send_one(reminder: dict, access_token: str) -> str:
    """发送单个。

    参数：
        reminder (dict)：提醒。
        access_token (str)：访问令牌。

    返回：
        str：状态标识（取值为 'skipped' / 'failed' / 'sent' 之一）。

    异常：
        ValueError：微信返回格式无效。
    """
    username = reminder["username"]
    if not await can_send_wechat(username):
        return "skipped"
    plan_id = reminder["plan_id"]
    scheduled = reminder["scheduled_time"]
    template_id = settings.WECHAT_REMINDER_TEMPLATE_ID
    base_log = {
        "username": username,
        "plan_id": plan_id,
        "template_id": template_id,
        "scheduled_time": scheduled,
        "idempotency_key": f"{plan_id}:{scheduled.isoformat(timespec='minutes')}:{template_id}",
    }
    claim = await _claim_reminder(base_log)
    if claim is None:
        return "skipped"
    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.username == username))
    if not user or not user.wx_openid:
        await _finish_claim(claim, "skipped", "用户未绑定微信或未授权")
        return "skipped"
    subscription = await _reserve_subscription(username, template_id)
    if subscription is None:
        await _finish_claim(claim, "skipped", "无有效订阅授权")
        return "skipped"
    payload = {
        "touser": user.wx_openid,
        "template_id": template_id,
        "page": "pages/medicine/today",
        "data": {
            "thing1": {"value": reminder["medicine_name"][:20]},
            "time2": {"value": scheduled.strftime("%Y-%m-%d %H:%M")},
            "thing3": {"value": (reminder.get("dosage") or "请按时服药")[:20]},
        },
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                "https://api.weixin.qq.com/cgi-bin/message/subscribe/send",
                params={"access_token": access_token},
                json=payload,
            )
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError("微信返回格式无效")
        if result.get("errcode", 0) != 0:
            await _finish_claim(claim, "failed", f"微信返回 errcode={result.get('errcode')}", subscription)
            return "failed"
    except (httpx.HTTPError, ValueError, TypeError):
        await _finish_claim(claim, "failed", "微信提醒服务网络异常", subscription)
        return "failed"
    await _finish_claim(claim, "sent", None)
    return "sent"


async def dispatch_due_reminders() -> dict:
    """派发到期提醒。

    返回：
        dict：包含 due、sent、failed、skipped、error 字段的字典。

    异常：
        RuntimeError：微信提醒未启用或未配置模板ID。
        RuntimeError：运行环境或状态异常时抛出。
    """
    if not settings.WECHAT_REMINDER_ENABLED or not settings.WECHAT_REMINDER_TEMPLATE_ID:
        raise RuntimeError("微信提醒未启用或未配置模板ID")
    reminders = await due_reminders()
    if not reminders:
        return {"due": 0, "sent": 0, "failed": 0, "skipped": 0}
    try:
        access_token = await get_wechat_access_token()
    except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError):
        return {"due": len(reminders), "sent": 0, "failed": 0, "skipped": 0, "error": "微信服务暂不可用"}
    statuses = []
    for reminder in reminders:
        statuses.append(await _send_one(reminder, access_token))
    return {
        "due": len(reminders),
        "sent": statuses.count("sent"),
        "failed": statuses.count("failed"),
        "skipped": statuses.count("skipped"),
    }
