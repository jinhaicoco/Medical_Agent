"""用户上下文模块：根据当前用户加载其健康档案等上下文信息，供智能体回答时参考。
"""
from datetime import date

from app.db.models import Gender, User


def format_user_info(user: User) -> str:
    """格式化用户信息。

    参数：
        user (User)：当前用户对象。

    返回：
        str：格式化用户信息的结果。
    """
    age = str(user.age) if getattr(user, "age_known", False) and user.age else "未知"
    if getattr(user, "gender_known", False):
        gender = {Gender.Male: "男", Gender.FeMale: "女"}.get(user.gender, "未知")
    else:
        gender = "未知"
    diabetes_type = user.diabetes_type or "未填写"
    return (
        f"用户姓名:{user.username}，年龄:{age}，性别:{gender}，"
        f"糖尿病类型:{diabetes_type}，身高:{user.height or '未知'}cm，"
        f"体重:{user.weight or '未知'}kg"
    )


def format_tangkang_user_info(user) -> str:
    """Format TkUserContext without importing TangKang modules into the Agent."""
    age = "未知"
    if user.birthday:
        today = date.today()
        age = str(
            today.year
            - user.birthday.year
            - ((today.month, today.day) < (user.birthday.month, user.birthday.day))
        )
    gender = {0: "未知", 1: "男", 2: "女"}.get(user.gender, "未知")
    diabetes_type = {
        1: "1型糖尿病",
        2: "2型糖尿病",
        3: "妊娠糖尿病",
        4: "糖尿病前期",
        5: "其他类型",
    }.get(user.diabetes_type, "未填写")
    return (
        f"用户姓名:{user.nickname or user.username}，年龄:{age}，性别:{gender}，"
        f"糖尿病类型:{diabetes_type}，身高:{user.height_cm or '未知'}cm，"
        f"体重:{user.weight_kg or '未知'}kg"
    )
