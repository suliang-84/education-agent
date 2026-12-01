"""试卷批改：只给学生用的依赖 + 事务回滚夹具"""
import pytest
from sqlalchemy import text

from app.core.exceptions import AppException
from app.dependencies import get_current_web_student


async def test_student_role_passes(student):
    assert await get_current_web_student((student, "STUDENT")) is student


async def test_parent_role_is_rejected(student):
    with pytest.raises(AppException) as e:
        await get_current_web_student((student, "PARENT"))
    assert e.value.http_status == 403 and "仅学生" in e.value.msg


async def test_rollback_db_leaves_no_rows(rollback_db, student):
    from app.core.database import engine
    async with engine.connect() as c:
        before = (await c.execute(text("SELECT count(*) FROM eg_papers"))).scalar_one()
    await rollback_db.execute(text("INSERT INTO eg_papers (student_id, title, subject_id) VALUES (:s, '回滚测试', 1)"), {"s": student.id})
    await rollback_db.commit()      # 服务里的 commit 在这里只是释放保存点
    inside = (await rollback_db.execute(text("SELECT count(*) FROM eg_papers"))).scalar_one()
    assert inside == before + 1
    # 此时另一个连接看不到（外层事务还没提交）；夹具结束后行也不会留下，由下一个测试校验
    async with engine.connect() as c:
        assert (await c.execute(text("SELECT count(*) FROM eg_papers"))).scalar_one() == before


async def test_previous_test_left_nothing_behind():
    from app.core.database import engine
    async with engine.connect() as c:
        assert (await c.execute(text("SELECT count(*) FROM eg_papers WHERE title = '回滚测试'"))).scalar_one() == 0
