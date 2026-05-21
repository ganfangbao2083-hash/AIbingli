"""认证 API 测试"""

import pytest
from httpx import AsyncClient


class TestRegister:
    async def test_register_success(self, client: AsyncClient):
        resp = await client.post("/api/auth/register", json={
            "phone": "13800000001",
            "name": "张三",
            "password": "password123",
            "hospital": "测试医院",
            "department": "心内科",
            "title": "主任医师",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert "access_token" in data
        assert data["user"]["name"] == "张三"
        assert data["user"]["phone"] == "13800000001"
        assert data["user"]["hospital"] == "测试医院"

    async def test_register_duplicate_phone(self, client: AsyncClient):
        payload = {
            "phone": "13800000002",
            "name": "李四",
            "password": "password123",
        }
        r1 = await client.post("/api/auth/register", json=payload)
        assert r1.status_code == 201
        r2 = await client.post("/api/auth/register", json=payload)
        assert r2.status_code == 409
        assert "已注册" in r2.json()["detail"]

    async def test_register_invalid_phone(self, client: AsyncClient):
        resp = await client.post("/api/auth/register", json={
            "phone": "12345",
            "name": "测试",
            "password": "password123",
        })
        assert resp.status_code == 422  # Pydantic validation error

    async def test_register_short_password(self, client: AsyncClient):
        resp = await client.post("/api/auth/register", json={
            "phone": "13800000003",
            "name": "测试",
            "password": "123",
        })
        assert resp.status_code == 422


class TestLogin:
    async def test_login_success(self, client: AsyncClient):
        # 先注册
        await client.post("/api/auth/register", json={
            "phone": "13800000004",
            "name": "王五",
            "password": "login123",
        })
        # 再登录
        resp = await client.post("/api/auth/login", json={
            "phone": "13800000004",
            "password": "login123",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["user"]["phone"] == "13800000004"

    async def test_login_wrong_password(self, client: AsyncClient):
        await client.post("/api/auth/register", json={
            "phone": "13800000005",
            "name": "测试",
            "password": "correct",
        })
        resp = await client.post("/api/auth/login", json={
            "phone": "13800000005",
            "password": "wrong",
        })
        assert resp.status_code == 401
        assert "错误" in resp.json()["detail"]

    async def test_login_nonexistent_user(self, client: AsyncClient):
        resp = await client.post("/api/auth/login", json={
            "phone": "13900000000",
            "password": "password",
        })
        assert resp.status_code == 401


class TestSmsLogin:
    async def test_sms_send_returns_message_only(self, client: AsyncClient):
        """发送短信后只返回提示，不在响应中暴露验证码"""
        resp = await client.post("/api/auth/sms/send", json={
            "phone": "13800000006",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data
        assert "code" not in data  # 安全：验证码不在响应中

    async def test_sms_login_wrong_code(self, client: AsyncClient):
        """错误的验证码应返回 401"""
        resp = await client.post("/api/auth/sms/login", json={
            "phone": "13800000008",
            "code": "000000",
        })
        assert resp.status_code == 401


class TestMe:
    async def test_get_me_authenticated(self, registered_user):
        client, user_id, token = registered_user
        resp = await client.get("/api/auth/me")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == user_id

    async def test_get_me_unauthenticated(self, client: AsyncClient):
        resp = await client.get("/api/auth/me")
        assert resp.status_code == 401  # No auth header → 401 Unauthorized

    async def test_update_me(self, registered_user):
        client, _, _ = registered_user
        resp = await client.put("/api/auth/me", json={
            "name": "改名为测试",
            "department": "外科",
        })
        assert resp.status_code == 200
        assert resp.json()["department"] == "外科"
        assert resp.json()["name"] == "改名为测试"

    async def test_update_me_partial(self, registered_user):
        client, _, _ = registered_user
        resp = await client.put("/api/auth/me", json={"title": "副主任"})
        assert resp.status_code == 200
        assert resp.json()["title"] == "副主任"