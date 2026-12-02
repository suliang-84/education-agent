import pytest


@pytest.mark.asyncio
async def test_login_success(client):
    resp = await client.post(
        "/api/v1/web-auth/login", json={"login_type": "password", "username": "admin", "password": "qwer123#"}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["code"] == 200
    assert "access_token" in data["data"]
    assert data["data"]["role"] == "SUPER_ADMIN"
    assert data["data"]["user"]["username"] == "admin"


@pytest.mark.asyncio
async def test_login_wrong_password(client):
    resp = await client.post(
        "/api/v1/web-auth/login", json={"login_type": "password", "username": "admin", "password": "wrongpassword"}
    )
    assert resp.status_code == 401
    data = resp.json()
    assert data["code"] == 401 and data["data"] is None
    assert "账号或密码错误" in data["msg"]


@pytest.mark.asyncio
async def test_login_wrong_username(client):
    resp = await client.post(
        "/api/v1/web-auth/login", json={"login_type": "password", "username": "notexist", "password": "qwer123#"}
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_logout(client):
    # 先登录拿 token
    login_resp = await client.post(
        "/api/v1/web-auth/login", json={"login_type": "password", "username": "admin", "password": "qwer123#"}
    )
    token = login_resp.json()["data"]["access_token"]

    # 退出
    resp = await client.post(
        "/api/v1/web-auth/logout", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200
    assert resp.json()["code"] == 200

    # 验证 token 已加入黑名单 — 再次使用同一 token 应被拒绝
    resp2 = await client.post(
        "/api/v1/web-auth/logout", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp2.status_code == 401


@pytest.mark.asyncio
async def test_protected_route_without_token(client):
    resp = await client.post("/api/v1/web-auth/logout")
    # HTTPBearer 在没有 token 时返回 403 (旧版) 或 401 (新版 FastAPI)
    assert resp.status_code in (401, 403)
