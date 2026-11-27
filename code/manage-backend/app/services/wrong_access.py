"""错题本学习者端：谁能操作哪个学生（纯函数）。

学生只能操作本人；家长只能操作已绑定的子女，且必须指明是哪个子女（07 §17.1）。管理员不走学习者端。
"""


def account_role(user_type: str) -> str:
    if user_type not in ("STUDENT", "PARENT"):
        raise PermissionError("该账号不能使用学习者端")
    return user_type


def resolve_student(role: str, user_id: int, student_id: int | None, bound_ids: set[int]) -> int:
    """返回本次操作的目标学生 id；越权抛 PermissionError，家长没选子女抛 ValueError"""
    if role == "STUDENT":
        if student_id is not None and student_id != user_id:
            raise PermissionError("只能操作本人的错题")
        return user_id
    if role == "PARENT":
        if student_id is None:
            raise ValueError("请先选择子女")
        if student_id not in bound_ids:
            raise PermissionError("没有权限操作该学生")
        return student_id
    raise PermissionError("该账号不能使用学习者端")
