from DB.define_db import engine,Base
import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
async def create_table():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        logger.info('全部数据表成功建立')
        await engine.dispose()

async def drop_table():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        logger.info('全部数据表已删除完毕')
        await engine.dispose()

if __name__ == '__main__':
    import asyncio
    asyncio.get_event_loop().run_until_complete(create_table())
    # asyncio.get_event_loop().run_until_complete(drop_table())


