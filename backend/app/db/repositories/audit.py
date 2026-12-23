import json
from datetime import datetime
from typing import Optional

from sqlalchemy import func, or_, select

from app.db.models import AsyncSessionLocal, AuditLog
from app.db.repositories.common import PageResult, page_payload


async def write_audit(
    actor_username: str,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    owner_username: Optional[str] = None,
    ip_address: Optional[str] = None,
    detail: Optional[dict] = None,
    session=None,
) -> None:
    owns_session = session is None
    if owns_session:
        session = AsyncSessionLocal()
    try:
        session.add(
            AuditLog(
                actor_username=actor_username,
                action=action,
                resource_type=resource_type,
                resource_id=str(resource_id) if resource_id is not None else None,
                owner_username=owner_username,
                ip_address=ip_address,
                detail=json.dumps(detail, ensure_ascii=False) if detail else None,
                created_at=datetime.now(),
            )
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        if owns_session:
            await session.close()


async def list_audit_logs(username: str, page: int = 1, page_size: int = 20) -> dict:
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    async with AsyncSessionLocal() as session:
        condition = or_(AuditLog.actor_username == username, AuditLog.owner_username == username)
        total = await session.scalar(select(func.count()).select_from(AuditLog).where(condition))
        result = await session.execute(
            select(AuditLog)
            .where(condition)
            .order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(result.scalars().all())
    return page_payload(PageResult(items, int(total or 0), page, page_size))
