import fakeredis
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

import app.core.redis as redis_module
from app.main import app


@pytest_asyncio.fixture(scope="session", autouse=True)
async def fake_redis():
    """Replace real Redis with fakeredis for all tests."""
    fake = fakeredis.aioredis.FakeRedis(decode_responses=True)
    redis_module._redis = fake
    yield fake
    await fake.aclose()


@pytest_asyncio.fixture(scope="session")
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


# ── 试卷批改等需要数据库的服务测试：事务回滚，不污染开发库 ──
import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402


@pytest_asyncio.fixture
async def rollback_db():
    """真实库上的一个会话：外层事务在测试结束时回滚，服务里的 commit() 只会释放保存点"""
    from app.core.database import engine
    async with engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()


@pytest.fixture
def session_factory(rollback_db):
    """给 exam_runner 的 run_* 注入：每次「开会话」都拿到同一个回滚会话，退出时不关闭"""
    class _Ctx:
        async def __aenter__(self):
            return rollback_db

        async def __aexit__(self, *exc):
            return False

    return lambda: _Ctx()


@pytest_asyncio.fixture
async def student(rollback_db):
    """本地库里第一个活跃的学生；没有就在回滚事务里临时建一个"""
    from app.models.student import Student
    s = (await rollback_db.execute(select(Student).where(Student.user_type == "STUDENT", Student.is_active.is_(True), Student.deleted_at.is_(None))
                                   .order_by(Student.id).limit(1))).scalar_one_or_none()
    if not s:
        s = Student(user_type="STUDENT", nickname="测试学生", grade="G8", is_active=True)
        rollback_db.add(s)
        await rollback_db.flush()
    return s
