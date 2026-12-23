import secrets
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db.models import AsyncSessionLocal, FamilyBinding, FamilyContact


async def add_contact(username: str, relation: str, name: str, phone: str) -> int:
    async with AsyncSessionLocal() as session:
        record = FamilyContact(username=username, relation=relation, name=name, phone=phone)
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return record.id


async def query_contacts(username: str):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(FamilyContact).where(FamilyContact.username == username).order_by(FamilyContact.id)
        )
        return list(result.scalars().all())


async def update_contact(
    username: str,
    contact_id: int,
    relation: Optional[str] = None,
    name: Optional[str] = None,
    phone: Optional[str] = None,
) -> bool:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(FamilyContact).where(
                FamilyContact.id == contact_id,
                FamilyContact.username == username,
            )
        )
        if record is None:
            return False
        if relation is not None:
            record.relation = relation
        if name is not None:
            record.name = name
        if phone is not None:
            record.phone = phone
        record.updated_at = datetime.now()
        await session.commit()
        return True


async def delete_contact(username: str, contact_id: int) -> bool:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(FamilyContact).where(
                FamilyContact.id == contact_id,
                FamilyContact.username == username,
            )
        )
        if record is None:
            return False
        await session.delete(record)
        await session.commit()
        return True


async def create_binding(owner_username: str) -> str:
    async with AsyncSessionLocal() as session:
        now = datetime.now()
        await session.execute(
            delete(FamilyBinding).where(
                FamilyBinding.owner_username == owner_username,
                FamilyBinding.status == "pending",
                FamilyBinding.expires_at.is_not(None),
                FamilyBinding.expires_at <= now,
            )
        )
        existing = await session.scalar(
            select(FamilyBinding)
            .where(
                FamilyBinding.owner_username == owner_username,
                FamilyBinding.status == "pending",
                FamilyBinding.expires_at > now,
            )
            .order_by(FamilyBinding.id)
            .limit(1)
        )
        if existing:
            return existing.invite_code
        code = secrets.token_hex(4).upper()
        session.add(
            FamilyBinding(
                owner_username=owner_username,
                invite_code=code,
                status="pending",
                expires_at=now + timedelta(days=7),
            )
        )
        await session.commit()
        return code


async def accept_binding(family_username: str, invite_code: str) -> str:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(FamilyBinding).where(FamilyBinding.invite_code == invite_code.strip().upper())
        )
        if record is None:
            return "not_found"
        if record.status == "accepted":
            return "already_used"
        if record.expires_at and record.expires_at <= datetime.now():
            return "expired"
        if record.owner_username == family_username:
            return "self_bind"
        duplicate = await session.scalar(
            select(FamilyBinding).where(
                FamilyBinding.owner_username == record.owner_username,
                FamilyBinding.family_username == family_username,
                FamilyBinding.status == "accepted",
            )
        )
        if duplicate:
            return "already_bound"
        record.family_username = family_username
        record.status = "accepted"
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            return "already_bound"
        return "ok"


async def query_owner_bindings(owner_username: str):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(FamilyBinding)
            .where(FamilyBinding.owner_username == owner_username)
            .order_by(FamilyBinding.id)
        )
        return list(result.scalars().all())


async def query_family_bindings(family_username: str):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(FamilyBinding)
            .where(
                FamilyBinding.family_username == family_username,
                FamilyBinding.status == "accepted",
            )
            .order_by(FamilyBinding.id)
        )
        return list(result.scalars().all())


async def check_binding(family_username: str, owner_username: str) -> bool:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(FamilyBinding).where(
                FamilyBinding.family_username == family_username,
                FamilyBinding.owner_username == owner_username,
                FamilyBinding.status == "accepted",
                (FamilyBinding.permission_expires_at.is_(None))
                | (FamilyBinding.permission_expires_at > datetime.now()),
            )
        )
        return record is not None


async def get_binding_permissions(
    family_username: str,
    owner_username: str,
) -> Optional[dict]:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(FamilyBinding).where(
                FamilyBinding.family_username == family_username,
                FamilyBinding.owner_username == owner_username,
                FamilyBinding.status == "accepted",
                (FamilyBinding.permission_expires_at.is_(None))
                | (FamilyBinding.permission_expires_at > datetime.now()),
            )
        )
        if record is None:
            return None
        return {
            "binding_id": record.id,
            "permissions": list(record.permissions_json or []),
            "expires_at": record.permission_expires_at,
        }


async def update_binding_permissions(
    owner_username: str,
    binding_id: int,
    permissions: list[str],
    expires_at: Optional[datetime],
) -> Optional[dict]:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(FamilyBinding).where(
                FamilyBinding.id == binding_id,
                FamilyBinding.owner_username == owner_username,
                FamilyBinding.status == "accepted",
            )
        )
        if record is None:
            return None
        record.permissions_json = sorted(set(permissions))
        record.permission_expires_at = expires_at if permissions else None
        await session.commit()
        await session.refresh(record)
        return {
            "binding_id": record.id,
            "family_username": record.family_username,
            "permissions": list(record.permissions_json or []),
            "expires_at": record.permission_expires_at,
        }


async def delete_binding(username: str, binding_id: int) -> bool:
    async with AsyncSessionLocal() as session:
        record = await session.scalar(select(FamilyBinding).where(FamilyBinding.id == binding_id))
        if record is None:
            return False
        if record.owner_username != username and record.family_username != username:
            return False
        await session.delete(record)
        await session.commit()
        return True
