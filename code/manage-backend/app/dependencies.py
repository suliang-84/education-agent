import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.redis import get_redis
from app.core.security import decode_token, decode_student_token
from app.models.admin import AdminUser
from app.models.student import Student

security = HTTPBearer()

VALID_ROLES = {"SUPER_ADMIN", "ADMIN"}


async def get_current_admin(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> AdminUser:
    """允许所有有效管理员角色（SUPER_ADMIN / ADMIN）访问。"""
    token = credentials.credentials
    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError:
        raise AppException("Token 已过期，请重新登录", 401)
    except jwt.PyJWTError:
        raise AppException("Token 无效，请重新登录", 401)

    # 检查 Redis 黑名单
    redis = await get_redis()
    jti = payload.get("jti", "")
    if await redis.get(f"blacklist:{jti}"):
        raise AppException("Token 已撤销，请重新登录", 401)

    # 检查角色是否合法
    if payload.get("role") not in VALID_ROLES:
        raise AppException("权限不足", 403)

    # 查询管理员
    admin_id = int(payload["sub"])
    result = await db.execute(select(AdminUser).where(AdminUser.id == admin_id))
    admin = result.scalar_one_or_none()

    if not admin:
        raise AppException("管理员不存在", 401)
    if admin.is_active == 0:
        raise AppException("账号已停用", 403)

    return admin


async def require_super_admin(
    current_admin: AdminUser = Depends(get_current_admin),
) -> AdminUser:
    """仅允许 SUPER_ADMIN 访问。"""
    if current_admin.role != "SUPER_ADMIN":
        raise AppException("该操作仅超级管理员可执行", 403)
    return current_admin


async def get_current_student(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> Student:
    """小程序端学生/家长身份验证"""
    token = credentials.credentials
    try:
        payload = decode_student_token(token)
    except jwt.ExpiredSignatureError:
        raise AppException("Token 已过期，请重新登录", 401)
    except jwt.PyJWTError:
        raise AppException("Token 无效", 401)

    # 黑名单检查
    redis = await get_redis()
    jti = payload.get("jti", "")
    if await redis.get(f"blacklist:{jti}"):
        raise AppException("Token 已撤销", 401)

    # token_type=refresh 不能访问业务接口
    if payload.get("token_type") == "refresh":
        raise AppException("请使用 access_token", 401)

    student_id = int(payload["sub"])
    result = await db.execute(select(Student).where(Student.id == student_id))
    student = result.scalar_one_or_none()
    if not student or not student.is_active or student.deleted_at:
        raise AppException("账号不存在或已停用", 401)
    return student


async def get_current_student_or_parent(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> tuple[Student, str]:
    """学生 / 家长身份验证（登录后台使用错题本），返回 (账号, 角色)。只认角色为 STUDENT / PARENT 的令牌，管理员令牌和小程序令牌都进不来"""
    try:
        payload = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise AppException("登录已过期，请重新登录", 401)
    except jwt.PyJWTError:
        raise AppException("登录无效，请重新登录", 401)
    redis = await get_redis()
    if await redis.get(f"blacklist:{payload.get('jti', '')}"):
        raise AppException("登录已失效，请重新登录", 401)
    if payload.get("role") not in ("STUDENT", "PARENT"):
        raise AppException("权限不足", 403)
    user = (await db.execute(select(Student).where(Student.id == int(payload["sub"])))).scalar_one_or_none()
    if not user or not user.is_active or user.deleted_at:
        raise AppException("账号不存在或已停用", 401)
    return user, payload["role"]


async def get_current_web_student(who: tuple[Student, str] = Depends(get_current_student_or_parent)) -> Student:
    """试卷批改只给学生用：后台学习者端令牌里角色必须是 STUDENT（家长暂不支持）。
    注意不是 get_current_student——那个认的是小程序令牌"""
    user, role = who
    if role != "STUDENT":
        raise AppException("试卷批改仅学生使用", 403)
    return user
