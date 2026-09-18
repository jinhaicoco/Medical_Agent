import asyncio

from DB.define_db import AsyncSessionLocal, User,Gender




async def add_data():
    async with AsyncSessionLocal() as session:
        add_user_info = User(username='张三',password='12345',age=34,gender=Gender.Male)
        session.add(add_user_info)
        await session.commit()
        await session.refresh(add_user_info)



if __name__ == '__main__':
    asyncio.get_event_loop().run_until_complete(add_data())
