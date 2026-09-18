from enum import IntEnum
from sqlalchemy.ext.asyncio import async_sessionmaker,create_async_engine,AsyncSession
from config.config import settings
from sqlalchemy.orm import DeclarativeBase, Mapped,mapped_column
from sqlalchemy import String, text, select, Integer, CheckConstraint, Text, DateTime
from datetime import datetime
DATABASE_URL = settings.DATABASE_URL
if not DATABASE_URL:
    raise ValueError('数据库连接错误')
engine=create_async_engine(DATABASE_URL,echo=True)
AsyncSessionLocal=async_sessionmaker(engine,expire_on_commit=False,class_=AsyncSession)


class Base(DeclarativeBase):
    pass

class Gender(IntEnum):
    Male=1
    FeMale= 0


class User(Base):
    __tablename__ = 'user'
    id : Mapped[int] = mapped_column(primary_key=True)
    username : Mapped[str] = mapped_column(String(20))
    password : Mapped[str] = mapped_column(String(20))
    age: Mapped[int] = mapped_column(CheckConstraint('age >=0 and age<=120'))
    gender: Mapped[Gender]=mapped_column(Integer)

class UserChat(Base):
    __tablename__ = 'user_chat'
    id : Mapped[int] = mapped_column(primary_key=True)
    username : Mapped[str] = mapped_column(String(20))
    thread_id : Mapped[str] = mapped_column(String(100))
    user_input : Mapped[str] = mapped_column(Text())
    chat_content: Mapped[str] = mapped_column(Text())
    chat_time: Mapped[datetime] = mapped_column(DateTime(),default=datetime.now())







