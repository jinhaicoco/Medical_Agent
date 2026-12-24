"""家庭数据访问层（Repository）：封装数据库查询与写入操作，供路由层与服务层调用，隔离 SQL / ORM 细节。
"""
import secrets
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db.models import AsyncSessionLocal, FamilyBinding, FamilyContact


async def add_contact(username: str, relation: str, name: str, phone: str) -> int:
    """新增联系人。

    参数：
        username (str)：用户名。
        relation (str)：参数 relation。
        name (str)：名称。
        phone (str)：手机号。

    返回：
        int：新建或目标记录的主键 ID。
    """
    async with AsyncSessionLocal() as session:
        record = FamilyContact(username=username, relation=relation, name=name, phone=phone)
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return record.id


async def query_contacts(username: str):
    """查询联系人。

    参数：
        username (str)：用户名。

    返回：
        list：由可迭代对象转换得到的列表。
    """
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
    """更新联系人。

    参数：
        username (str)：用户名。
        contact_id (int)：记录 ID。
        relation (Optional[str])：参数 relation。
        name (Optional[str])：名称。
        phone (Optional[str])：手机号。

    返回：
        bool：固定返回的布尔结果。
    """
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
    """删除联系人。

    参数：
        username (str)：用户名。
        contact_id (int)：记录 ID。

    返回：
        bool：固定返回的布尔结果。
    """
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
    """创建绑定。

    参数：
        owner_username (str)：所有者用户名。

    返回：
        str：变量 code 的值。
    """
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
    """接受绑定。

    参数：
        family_username (str)：家庭用户名。
        invite_code (str)：验证码/授权码。

    返回：
        str：状态标识（取值为 'not_found' / 'already_used' / 'expired' / 'self_bind' / 'already_bound' / 'ok' 之一）。
    """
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
    """查询所有者绑定。

    参数：
        owner_username (str)：所有者用户名。

    返回：
        list：由可迭代对象转换得到的列表。
    """
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(FamilyBinding)
            .where(FamilyBinding.owner_username == owner_username)
            .order_by(FamilyBinding.id)
        )
        return list(result.scalars().all())


async def query_family_bindings(family_username: str):
    """查询家庭绑定。

    参数：
        family_username (str)：家庭用户名。

    返回：
        list：由可迭代对象转换得到的列表。
    """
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
    """校验绑定。

    参数：
        family_username (str)：家庭用户名。
        owner_username (str)：所有者用户名。

    返回：
        bool：条件成立返回 True，否则返回 False。
    """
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
    """获取绑定权限。

    参数：
        family_username (str)：家庭用户名。
        owner_username (str)：所有者用户名。

    返回：
        dict：包含 binding_id、permissions、expires_at 字段的字典。
    """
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
    """更新绑定权限。

    参数：
        owner_username (str)：所有者用户名。
        binding_id (int)：记录 ID。
        permissions (list[str])：权限。
        expires_at (Optional[datetime])：过期时间at。

    返回：
        dict：包含 binding_id、family_username、permissions、expires_at 字段的字典。
    """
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
    """删除绑定。

    参数：
        username (str)：用户名。
        binding_id (int)：记录 ID。

    返回：
        bool：固定返回的布尔结果。
    """
    async with AsyncSessionLocal() as session:
        record = await session.scalar(select(FamilyBinding).where(FamilyBinding.id == binding_id))
        if record is None:
            return False
        if record.owner_username != username and record.family_username != username:
            return False
        await session.delete(record)
        await session.commit()
        return True
