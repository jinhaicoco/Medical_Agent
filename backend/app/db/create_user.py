"""幂等创建用户；用户名、密码通过命令行参数提供。"""
import argparse
import asyncio
import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import select

from app.db.models import AsyncSessionLocal, Gender, User, engine


def _age(value: str) -> int:
    """年龄。

    参数：
        value (str)：字段值。

    返回：
        int：变量 age 的值。

    异常：
        ArgumentTypeError：年龄必须是整数。
        ArgumentTypeError：年龄必须在 1-120 之间；未填写请省略 --age。
    """
    try:
        age = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("年龄必须是整数") from exc
    if not 1 <= age <= 120:
        raise argparse.ArgumentTypeError("年龄必须在 1-120 之间；未填写请省略 --age")
    return age


def _gender(value: str) -> Gender:
    """性别。

    参数：
        value (str)：字段值。

    返回：
        Gender：性别的结果。

    异常：
        ArgumentTypeError：性别请使用 0/female/女 或 1/male/男。
    """
    normalized = value.strip().lower()
    if normalized in {"0", "female", "女"}:
        return Gender.FeMale
    if normalized in {"1", "male", "男"}:
        return Gender.Male
    raise argparse.ArgumentTypeError("性别请使用 0/female/女 或 1/male/男")


def _build_parser() -> argparse.ArgumentParser:
    """构建解析器。

    返回：
        argparse.ArgumentParser：变量 parser 的值。
    """
    parser = argparse.ArgumentParser(description="幂等创建用户")
    parser.add_argument("--username", required=True, help="用户名")
    parser.add_argument("--password", required=True, help="明文密码（仅用于首次创建）")
    parser.add_argument("--age", type=_age, default=None, help="年龄，可选")
    parser.add_argument("--gender", type=_gender, default=None, help="性别，可选")
    return parser


async def add_data(
    username: str,
    password: str,
    age: Optional[int] = None,
    gender: Optional[Gender] = None,
) -> bool:
    """创建用户；用户名已存在时跳过，返回是否实际创建。"""
    try:
        async with AsyncSessionLocal() as session:
            existing_user = await session.scalar(
                select(User).where(User.username == username)
            )
            if existing_user is not None:
                print(f"[跳过] 用户已存在：{username}")
                return False

            user = User(
                username=username,
                hashed_password=User.get_pwd_hash(password),
                age=age or 0,
                age_known=age is not None,
                gender=gender or Gender.Unknown,
                gender_known=gender is not None,
            )
            session.add(user)
            await session.commit()
            print(f"[完成] 用户已创建：{username}")
            return True
    finally:
        await engine.dispose()


def main() -> None:
    """程序入口。

    返回：
        无返回值。
    """
    parser = _build_parser()
    args = parser.parse_args()
    if not re.fullmatch(r"[\w\u4e00-\u9fa5]{3,20}", args.username):
        parser.error("用户名长度必须为3-20位，只能包含字母、数字、下划线或中文")
    if not 6 <= len(args.password) or len(args.password.encode("utf-8")) > 72 or any(character.isspace() for character in args.password):
        parser.error("密码长度必须为6-72字节且不能包含空白字符")
    asyncio.run(add_data(args.username, args.password, args.age, args.gender))


if __name__ == "__main__":
    main()
