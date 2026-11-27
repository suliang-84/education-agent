"""统一登录接口：请求体校验（账号密码 / 手机号验证码二选一）"""
import pytest
from pydantic import ValidationError

from app.schemas.auth import WebLoginReq


def test_password_login_needs_username_and_password():
    r = WebLoginReq(login_type="password", username="admin", password="123456")
    assert r.login_type == "password"
    with pytest.raises(ValidationError):
        WebLoginReq(login_type="password", username="admin")
    with pytest.raises(ValidationError):
        WebLoginReq(login_type="password", password="123456")


def test_sms_login_needs_valid_phone_and_code():
    r = WebLoginReq(login_type="sms", phone="13800138000", code="123456")
    assert r.phone == "13800138000"
    for bad in ({"phone": "1380013800", "code": "123456"}, {"phone": "13800138000"}, {"code": "123456"}, {"phone": "abcdefghijk", "code": "123456"}):
        with pytest.raises(ValidationError):
            WebLoginReq(login_type="sms", **bad)


def test_unknown_login_type_is_rejected():
    with pytest.raises(ValidationError):
        WebLoginReq(login_type="wechat", username="a", password="123456")
