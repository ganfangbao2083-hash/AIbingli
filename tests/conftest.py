"""pytest 全局 fixtures"""

import asyncio
import pytest
import pytest_asyncio
from sqlalchemy import text
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.main import app
from app.database import Base, get_db
from app.models import User
from app.services.ai_engine import AIEngine, get_ai_engine
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ─── Mock AI Engine ─────────────────────────────────────────────

class MockAIEngine:
    """Mock AIEngine that returns configured responses or raises errors."""

    def __init__(self, response: dict | None = None, raise_error: Exception | None = None):
        self.response = response or {}
        self.raise_error = raise_error
        self.model = "mock/deepseek"

    async def generate_emergency_record(self, **kwargs) -> dict:
        if self.raise_error:
            return {
                "_meta": {
                    "model": self.model,
                    "success": False,
                    "error_message": str(self.raise_error),
                    "prompt": "",
                    "system_prompt": "",
                    "duration_ms": 100,
                }
            }
        return {
            **self.response,
            "_meta": {
                "model": self.model,
                "success": True,
                "prompt": "",
                "system_prompt": "",
                "prompt_tokens": 100,
                "completion_tokens": 200,
                "total_tokens": 300,
            },
        }

    async def generate_inpatient_record(self, **kwargs) -> dict:
        if self.raise_error:
            return {
                "_meta": {
                    "model": self.model,
                    "success": False,
                    "error_message": str(self.raise_error),
                    "prompt": "",
                    "system_prompt": "",
                    "duration_ms": 100,
                }
            }
        return {
            **self.response,
            "_meta": {
                "model": self.model,
                "success": True,
                "prompt": "",
                "system_prompt": "",
                "prompt_tokens": 100,
                "completion_tokens": 200,
                "total_tokens": 300,
            },
        }

    async def generate_daily_progress(self, **kwargs) -> dict:
        if self.raise_error:
            return {
                "_meta": {
                    "model": self.model,
                    "success": False,
                    "error_message": str(self.raise_error),
                    "prompt": "",
                    "system_prompt": "",
                    "duration_ms": 100,
                }
            }
        return {
            **self.response,
            "_meta": {
                "model": self.model,
                "success": True,
                "prompt": "",
                "system_prompt": "",
                "prompt_tokens": 100,
                "completion_tokens": 200,
                "total_tokens": 300,
            },
        }

    async def generate_rescue_record(self, **kwargs) -> dict:
        if self.raise_error:
            return {
                "_meta": {
                    "model": self.model,
                    "success": False,
                    "error_message": str(self.raise_error),
                    "prompt": "",
                    "system_prompt": "",
                    "duration_ms": 100,
                }
            }
        return {
            **self.response,
            "_meta": {
                "model": self.model,
                "success": True,
                "prompt": "",
                "system_prompt": "",
                "prompt_tokens": 100,
                "completion_tokens": 200,
                "total_tokens": 300,
            },
        }

    async def generate_discharge_summary(self, **kwargs) -> dict:
        if self.raise_error:
            return {
                "_meta": {
                    "model": self.model,
                    "success": False,
                    "error_message": str(self.raise_error),
                    "prompt": "",
                    "system_prompt": "",
                    "duration_ms": 100,
                }
            }
        return {
            **self.response,
            "_meta": {
                "model": self.model,
                "success": True,
                "prompt": "",
                "system_prompt": "",
                "prompt_tokens": 100,
                "completion_tokens": 200,
                "total_tokens": 300,
            },
        }

    async def analyze_diagnosis(self, **kwargs) -> dict:
        if self.raise_error:
            return {
                "_meta": {
                    "model": self.model,
                    "success": False,
                    "error_message": str(self.raise_error),
                    "prompt": "",
                    "system_prompt": "",
                    "duration_ms": 100,
                }
            }
        return {
            **self.response,
            "_meta": {
                "model": self.model,
                "success": True,
                "prompt": "",
                "system_prompt": "",
                "prompt_tokens": 100,
                "completion_tokens": 200,
                "total_tokens": 300,
            },
        }


def create_mock_ai_engine(response: dict | None = None, raise_error: Exception | None = None) -> MockAIEngine:
    """Factory function compatible with get_ai_engine dependency."""
    return MockAIEngine(response=response, raise_error=raise_error)


# ─── Test DB Setup ──────────────────────────────────────────────
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

_engine = create_async_engine(
    TEST_DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False},
)

_test_session = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)


async def _init_fk(conn):
    """启用 SQLite 外键约束（默认关闭）"""
    from sqlalchemy import text
    await conn.execute(text("PRAGMA foreign_keys = ON"))


async def override_get_db():
    async with _test_session() as session:
        try:
            yield session
        finally:
            await session.close()


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    """每个测试前重建表结构，启用外键约束"""
    from sqlalchemy import text
    # Reset AI engine singleton before each test to allow fresh mock injection
    from app.services import ai_engine as ai_mod
    ai_mod._ai_engine = None
    async with _engine.begin() as conn:
        await conn.execute(text("PRAGMA foreign_keys = ON"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest_asyncio.fixture
async def db_session():
    """数据库会话"""
    async with _test_session() as session:
        yield session


@pytest_asyncio.fixture
async def client():
    """HTTP 客户端（绕过真实数据库，注入测试 session）"""
    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac
    app.dependency_overrides.clear()
    # Reset the AI engine singleton between tests so new mock can be injected
    from app.services import ai_engine as ai_mod
    ai_mod._ai_engine = None


@pytest_asyncio.fixture
async def registered_user(client: AsyncClient, db_session: AsyncSession):
    """注册并登录一个测试用户，返回 (client, user_id, token)"""
    # 注册
    resp = await client.post("/api/auth/register", json={
        "phone": "13800138000",
        "name": "测试医生",
        "password": "test123456",
        "hospital": "测试医院",
        "department": "内科",
        "title": "主治医师",
    })
    assert resp.status_code == 201
    data = resp.json()
    token = data["access_token"]
    user_id = data["user"]["id"]
    # 更新 client 的 token
    client.headers["Authorization"] = f"Bearer {token}"
    return client, user_id, token


@pytest_asyncio.fixture
async def another_user(client: AsyncClient):
    """另一个已登录用户"""
    resp = await client.post("/api/auth/register", json={
        "phone": "13900139000",
        "name": "另一位医生",
        "password": "test123456",
    })
    assert resp.status_code == 201
    data = resp.json()
    token = data["access_token"]
    user_id = data["user"]["id"]
    another_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    )
    another_client.headers["Authorization"] = f"Bearer {token}"
    app.dependency_overrides[get_db] = override_get_db
    yield another_client, user_id, token
    await another_client.aclose()