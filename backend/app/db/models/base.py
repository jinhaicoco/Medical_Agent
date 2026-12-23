"""Database engine, session factory, and declarative base."""

from datetime import date, datetime
from datetime import date as DateType
from datetime import time as TimeType
from enum import IntEnum
from typing import Optional

from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine, AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.config.config import settings


DATABASE_URL = settings.DATABASE_URL
if not DATABASE_URL:
    raise ValueError("DATABASE_URL 不能为空")

engine = create_async_engine(DATABASE_URL, echo=settings.DB_ECHO, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_constraints(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


class Base(DeclarativeBase):
    pass


class Gender(IntEnum):
    Male = 1
    FeMale = 0
    Unknown = 2


def _timestamp_kwargs():
    return {
        "created_at": mapped_column(DateTime(), default=datetime.now, nullable=False),
        "updated_at": mapped_column(DateTime(), default=datetime.now, onupdate=datetime.now, nullable=False),
    }


async def create_all_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
