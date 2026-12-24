"""接口冒烟测试：通过 ASGITransport 直接调用 app，不占用端口。"""
import asyncio
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.main import app

BASE = "http://test"
USERNAME = f"tester_{int(time.time())}"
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
    async with httpx.AsyncClient(transport=transport, base_url=BASE) as c:
        # 1. 注册
        await call(c, "POST", "/register",
                   json={"username": USERNAME, "password": PASSWORD,
                         "age": 30, "gender": 1})
        # 2. 重复注册，期望 400
        await call(c, "POST", "/register",
                   json={"username": USERNAME, "password": PASSWORD})
        # 3. 登录（表单）
        login = await call(c, "POST", "/login",
                           data={"username": USERNAME, "password": PASSWORD},
                           headers={"Content-Type": "application/x-www-form-urlencoded"})
        token = login.json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        # 4. 用户信息
        await call(c, "GET", "/user/info", headers=auth)
        # 5. 血糖
        await call(c, "POST", "/glucose/add", headers=auth,
                   json={"glucose_value": 6.5, "measure_period": "空腹",
                         "remark": "晨起"})
        await call(c, "GET", "/glucose/list", headers=auth)
        # 6. 饮食
        await call(c, "POST", "/diet/add", headers=auth,
                   json={"meal_type": "早餐", "food_content": "牛奶+鸡蛋",
                         "remark": "清淡"})
        await call(c, "GET", "/diet/list", headers=auth)
        # 7. 用药
        await call(c, "POST", "/medicine/add", headers=auth,
                   json={"medicine_name": "二甲双胍", "dosage": "0.5g",
                         "is_taken": True, "remark": "餐后"})
        await call(c, "GET", "/medicine/list", headers=auth)
        # 8. 运动
        await call(c, "POST", "/sport/add", headers=auth,
                   json={"sport_type": "快走", "duration": 40,
                         "intensity": "中等", "remark": "饭后"})
        await call(c, "GET", "/sport/list", headers=auth)


if __name__ == "__main__":
    asyncio.run(main())
