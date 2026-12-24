"""真实 HTTP 复测：指向运行中的 uvicorn (127.0.0.1:8000)。"""
import asyncio
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

BASE = "http://127.0.0.1:8000"
USERNAME = f"http_{int(time.time())}"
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
    summary = str(body)
    print(f"[{resp.status_code}] {method} {path} -> {summary[:120]}")
    return resp


async def main():
    """程序入口。

    功能说明：程序入口。

    返回：
        无返回值（None）。
    """
    async with httpx.AsyncClient(base_url=BASE, timeout=120) as c:
        await call(c, "POST", "/register",
                   json={"username": USERNAME, "password": PASSWORD,
                         "age": 45, "gender": 0})
        await call(c, "POST", "/register",
                   json={"username": USERNAME, "password": PASSWORD})
        login = await call(c, "POST", "/login",
                           data={"username": USERNAME, "password": PASSWORD},
                           headers={"Content-Type": "application/x-www-form-urlencoded"})
        auth = {"Authorization": f"Bearer {login.json()['access_token']}"}
        await call(c, "GET", "/user/info", headers=auth)
        await call(c, "POST", "/glucose/add", headers=auth,
                   json={"glucose_value": 7.2, "measure_period": "餐后2h",
                         "remark": "午餐后"})
        await call(c, "GET", "/glucose/list", headers=auth)
        await call(c, "POST", "/diet/add", headers=auth,
                   json={"meal_type": "午餐", "food_content": "糙米饭+鸡胸肉",
                         "remark": "控糖"})
        await call(c, "GET", "/diet/list", headers=auth)
        await call(c, "POST", "/medicine/add", headers=auth,
                   json={"medicine_name": "格列美脲", "dosage": "2mg",
                         "is_taken": True, "remark": "早餐前"})
        await call(c, "GET", "/medicine/list", headers=auth)
        await call(c, "POST", "/sport/add", headers=auth,
                   json={"sport_type": "骑行", "duration": 45,
                         "intensity": "中等", "remark": "傍晚"})
        await call(c, "GET", "/sport/list", headers=auth)
        await call(c, "POST", "/chat", headers=auth,
                   json={"user_query": "我最近吃过什么药？"})


if __name__ == "__main__":
    asyncio.run(main())
