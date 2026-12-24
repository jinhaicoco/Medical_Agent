"""chat 接口测试：普通问答 + 触发工具查询用户记录。"""
import asyncio
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.main import app

BASE = "http://test"
USERNAME = f"chat_{int(time.time())}"
PASSWORD = "123456"


async def call(client, method, path, **kwargs):
    """调用。

    功能说明：调用。

    参数：
        client：客户端。
        method：方法。
        path：路径。
        **kwargs：关键字参数字典。

    返回：
        返回处理结果。
    """
    resp = await client.request(method, f"{BASE}{path}", **kwargs)
    try:
        body = resp.json()
    except Exception:
        body = resp.text
    print(f"[{resp.status_code}] {method} {path} -> {body}")
    return resp


async def main():
    """程序入口。

    功能说明：程序入口。

    返回：
        无返回值（None）。
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=BASE, timeout=120) as c:
        await call(c, "POST", "/register",
                   json={"username": USERNAME, "password": PASSWORD,
                         "age": 30, "gender": 1})
        login = await call(c, "POST", "/login",
                           data={"username": USERNAME, "password": PASSWORD},
                           headers={"Content-Type": "application/x-www-form-urlencoded"})
        token = login.json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        # 先写入运动和用药记录，供工具查询
        await call(c, "POST", "/sport/add", headers=auth,
                   json={"sport_type": "慢跑", "duration": 30,
                         "intensity": "中等", "remark": "晨跑"})
        await call(c, "POST", "/medicine/add", headers=auth,
                   json={"medicine_name": "二甲双胍", "dosage": "0.5g",
                         "is_taken": True, "remark": "餐后"})
        # 1. 普通知识问答
        await call(c, "POST", "/chat", headers=auth,
                   json={"user_query": "糖尿病主要有哪几种类型？"})
        # 2. 触发工具：查询用药记录
        await call(c, "POST", "/chat", headers=auth,
                   json={"user_query": "我最近吃过什么药？"})
        # 3. 触发工具：查询运动记录
        await call(c, "POST", "/chat", headers=auth,
                   json={"user_query": "我最近做过什么运动？"})


if __name__ == "__main__":
    asyncio.run(main())
