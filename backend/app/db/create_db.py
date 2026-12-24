"""数据库初始化脚本：创建数据库及数据表结构，供首次部署时使用。
"""
import argparse
import asyncio
import logging
import sys
from pathlib import Path

# 支持直接执行 python backend/app/db/create_db.py，无需额外设置 PYTHONPATH。
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.db.models import Base, engine
from app.db.migrations import initialize_database
from app.config.config import settings


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


async def create_table():
    """创建数据表。

    返回：
        无返回值。
    """
    if settings.DATABASE_SCHEMA_MODE.strip().lower() == "tangkang":
        from app.db.tangkang import close_pool, open_pool, verify_schema

        await open_pool()
        try:
            counts = await verify_schema()
            logger.info("已验证预置 TangKang schema：%s；未执行任何 DDL", counts)
        finally:
            await close_pool()
        return
    await initialize_database()
    await engine.dispose()


async def drop_table():
    """仅在显式传入 --drop 时执行，防止误删数据。"""
    if settings.DATABASE_SCHEMA_MODE.strip().lower() == "tangkang":
        raise RuntimeError("TangKang schema 由交付 SQL 管理，应用禁止执行 drop_all")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
    logger.warning("全部业务数据表已删除")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="初始化或删除 Medical_Agent 数据库表")
    parser.add_argument("--drop", action="store_true", help="危险操作：删除全部业务表")
    args = parser.parse_args()
    asyncio.run(drop_table() if args.drop else create_table())
