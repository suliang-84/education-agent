"""后台管理系统统一登录：管理员、学生、家长共用一个登录入口，按账号类型返回角色，菜单和接口权限都靠角色区分。

- 管理员：login_type=password，账号 + 密码（沿用原有的锁定 / 停用规则），角色 SUPER_ADMIN / ADMIN；
- 学生 / 家长：login_type=sms，手机号 + 短信验证码（开发阶段固定 123456），角色 STUDENT / PARENT；
- 两类账号仍存放在各自的表里（admin_users、students），只是登录入口和令牌格式统一。
"""
import hashlib
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, Request
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.response import ok_response
from app.core.redis import get_redis
from app.core.security import create_student_parent_token, decode_token
from app.dependencies import security
from app.models.student import SmsCode, Student
from app.schemas.auth import SmsSendReq, WebLoginReq
from app.services import audit_service, auth_service, wrong_access, wrong_book_query

router = APIRouter()
settings = get_settings()
DEV_SMS_CODE = "123456"      # 开发阶段固定验证码，与小程序端一致
MAX_FAIL = 5
SMS_PURPOSE = "WEB_LOGIN"


def _hash(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()


async def _login_admin(db: AsyncSession, body: WebLoginReq, ip: str) -> dict:
    token, admin = await auth_service.login(db, body.username or "", body.password or "", ip)
    await audit_service.log(db, admin.id, "ADMIN_LOGIN", "admin_users", str(admin.id), ip_address=ip)
    await db.commit()
    return {"access_token": token, "expires_in": settings.JWT_EXPIRE_HOURS * 3600, "role": admin.role,
            "user": {"id": admin.id, "username": admin.username, "display_name": admin.display_name}, "students": []}


async def _login_sms(db: AsyncSession, body: WebLoginReq) -> dict:
    h = _hash(body.phone or "")
    sms = (await db.execute(select(SmsCode).where(SmsCode.phone_hash == h, SmsCode.purpose == SMS_PURPOSE, SmsCode.is_used == False,       # noqa: E712
                                                  SmsCode.expires_at > datetime.now(UTC)).order_by(SmsCode.created_at.desc()).limit(1))).scalar_one_or_none()
    if not sms or sms.fail_count >= MAX_FAIL:
        raise AppException("验证码错误或已过期", 400)
    if sms.code != body.code:
        sms.fail_count += 1
        await db.commit()
        raise AppException("验证码错误或已过期", 400)
    user = (await db.execute(select(Student).where(or_(Student.phone_hash == h, Student.phone == body.phone), Student.deleted_at.is_(None)))).scalar_one_or_none()
    if not user:
        raise AppException("该手机号还没有注册，请先在小程序完成注册", 404)
    if not user.is_active:
        raise AppException("账号已停用", 403)
    try:
        role = wrong_access.account_role(user.user_type)
    except PermissionError as e:
        raise AppException(str(e), 403)
    sms.is_used = True
    user.last_login_at = datetime.now(UTC)
    students = [{"student_id": user.id, "nickname": user.nickname, "grade": user.grade, "semester": user.semester}] if role == "STUDENT" \
        else await wrong_book_query.bound_children(db, user.id)
    token = create_student_parent_token(user.id, role)
    await db.commit()
    return {"access_token": token, "expires_in": 8 * 3600, "role": role,
            "user": {"id": user.id, "username": user.nickname or user.phone_masked or "用户", "display_name": user.nickname or user.phone_masked or "用户"}, "students": students}


@router.post("/login", summary="统一登录（管理员 / 学生 / 家长）")
async def login(body: WebLoginReq, request: Request, db: AsyncSession = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    data = await (_login_admin(db, body, ip) if body.login_type == "password" else _login_sms(db, body))
    return ok_response(data, "登录成功")


@router.post("/sms/send", summary="发送登录验证码（学生 / 家长）")
async def send_sms(body: SmsSendReq, db: AsyncSession = Depends(get_db)):
    """开发阶段固定验证码 123456，不实际发送短信。同一手机号 60 秒内只能发一次"""
    h = _hash(body.phone)
    last = (await db.execute(select(SmsCode).where(SmsCode.phone_hash == h, SmsCode.purpose == SMS_PURPOSE).order_by(SmsCode.created_at.desc()).limit(1))).scalar_one_or_none()
    if last and (datetime.now(UTC) - last.created_at).total_seconds() < 60:
        raise AppException("发送太频繁，请 60 秒后再试", 429)
    db.add(SmsCode(phone_hash=h, code=DEV_SMS_CODE, purpose=SMS_PURPOSE, expires_at=datetime.now(UTC) + timedelta(minutes=5), created_at=datetime.now(UTC)))
    await db.commit()
    return ok_response({"expire_seconds": 300}, "验证码已发送（开发模式：123456）")


@router.post("/logout", summary="退出登录（所有角色）")
async def logout(request: Request, credentials=Depends(security), db: AsyncSession = Depends(get_db)):
    # 先确认令牌有效且没被作废（与其它受保护接口一致：已退出的令牌再退出一次返回 401）
    try:
        payload = decode_token(credentials.credentials)
    except jwt.PyJWTError:
        raise AppException("登录无效，请重新登录", 401)
    if await (await get_redis()).get(f"blacklist:{payload.get('jti', '')}"):
        raise AppException("登录已失效，请重新登录", 401)
    await auth_service.logout(credentials.credentials)
    return ok_response(None, "已退出登录")
