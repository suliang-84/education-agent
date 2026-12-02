from app.core.response import fail, ok
from app.core.security import create_access_token, decode_token, hash_password, verify_password


def test_password_hash_and_verify():
    hashed = hash_password("qwer123#")
    assert verify_password("qwer123#", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_jwt_create_and_decode():
    token = create_access_token(1, "admin", "SUPER_ADMIN")
    payload = decode_token(token)
    assert payload["sub"] == "1"
    assert payload["role"] == "SUPER_ADMIN"
    assert payload["username"] == "admin"


def test_response_ok():
    """统一响应格式：{code: HTTP 状态码, msg, data}（06 接口设计 §1.2，v1.9.0 起 code 为 HTTP 状态码）"""
    r = ok({"id": 1})
    assert r == {"code": 200, "msg": "操作成功", "data": {"id": 1}}


def test_response_fail():
    r = fail(401, "Token 无效")
    assert r == {"code": 401, "msg": "Token 无效", "data": None}
