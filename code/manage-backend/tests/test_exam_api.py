"""试卷批改接口：鉴权、归属，以及用假模型走完整链路（get_db 换成回滚会话，不污染开发库）"""
from functools import partial

import pytest
from sqlalchemy import select, text

from app.core.database import get_db
from app.core.security import create_access_token, create_student_parent_token
from app.main import app
from app.services import exam_runner
from tests.exam_factory import (  # noqa: F401
    PNG,
    Fake,
    _cleanup_page_files,
    add_questions,
    graded,
    make_paper,
    questions,
)

API = "/api/v1/exam-grading"


@pytest.fixture
def use_rollback_db(rollback_db):
    async def override():
        yield rollback_db
    app.dependency_overrides[get_db] = override
    yield
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def fake_runner(monkeypatch, session_factory):
    """路由启动后台任务时用假模型 + 回滚会话；返回假模型便于断言调用"""
    fake = Fake(pages={1: [{"no": "1", "type": "SINGLE_CHOICE", "stem": "1+1=（ ）A.1 B.2", "student_answer": "B", "confidence": 0.9},
                           {"no": "2", "type": "APPLICATION", "stem": "解方程 x+1=3", "student_answer": "", "confidence": 0.9}]},
                rule=lambda s: "wrong")
    real_start = exam_runner.start

    async def start(paper_id, stage, call=None, session_factory=None):        # 无论谁来启动（路由 / 自动交接 / 排队放行），都用假模型 + 回滚会话
        await real_start(paper_id, stage, call=fake, session_factory=session_factory_)
    session_factory_ = session_factory
    monkeypatch.setattr(exam_runner, "start", start)
    return fake


def auth(student, role="STUDENT"):
    return {"Authorization": f"Bearer {create_student_parent_token(student.id, role)}"}


def data(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def upload(client, student, **kw):
    return client.post(f"{API}/papers", headers=auth(student), data={"subject_code": "MATH", "title": "接口测试卷", **kw},
                       files=[("images", ("p1.png", PNG, "image/png"))])


# ── 鉴权 ──
async def test_requires_student_token(client, use_rollback_db, student):
    assert (await client.get(f"{API}/papers")).status_code in (401, 403)
    assert (await client.get(f"{API}/papers", headers=auth(student, "PARENT"))).status_code == 403
    admin = create_access_token(1, "admin", "SUPER_ADMIN")
    assert (await client.get(f"{API}/papers", headers={"Authorization": f"Bearer {admin}"})).status_code == 403
    assert (await client.get(f"{API}/papers", headers=auth(student))).status_code == 200


async def test_cannot_touch_other_students_paper(client, use_rollback_db, rollback_db, student):
    from sqlalchemy import select as sel

    from app.models.student import Student
    other = (await rollback_db.execute(sel(Student).where(Student.user_type == "STUDENT", Student.id != student.id).limit(1))).scalar_one()
    p = await make_paper(rollback_db, other, 1, status="graded")
    for method, path in (("get", ""), ("delete", ""), ("post", "/confirm"), ("post", "/retry")):
        r = await getattr(client, method)(f"{API}/papers/{p.id}{path}", headers=auth(student))
        assert r.status_code == 404, (method, path)
    assert (await client.get(f"{API}/papers/not-a-uuid", headers=auth(student))).status_code == 404


async def test_redraw_figures_endpoint_queues_and_respects_switch(client, use_rollback_db, rollback_db, student, monkeypatch):
    from app.services import exam_figure, exam_grading_config
    from tests.exam_factory import cfg
    ran = []

    async def fake_run(pid, call=None, session_factory=None):
        ran.append(pid)
    monkeypatch.setattr(exam_figure, "run_paper", fake_run)
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [(1, {"has_figure": True}), (2, {"has_figure": False})])
    r = await client.post(f"{API}/papers/{p.id}/figures/redraw", headers=auth(student), json={"question_ids": None})
    assert r.status_code == 200 and data(r) == {"pending": 1} and ran == [p.id]
    monkeypatch.setattr(exam_grading_config, "load", cfg(figure_redraw=False))
    r = await client.post(f"{API}/papers/{p.id}/figures/redraw", headers=auth(student))
    assert r.status_code == 400 and "暂未开放" in r.json()["msg"]


# ── 完整链路 ──
async def test_full_flow_upload_auto_grade_override_and_add_to_wrong_book(client, use_rollback_db, rollback_db, student, fake_runner):
    h = auth(student)
    created = data(await upload(client, student))
    pid = created["paper_id"]
    assert created["status"] == "recognizing"

    # 不需要手动确认：后台识别完自动进入 AI 批改，并一路跑到已批改（ASGI 传输会等后台任务）
    detail = data(await client.get(f"{API}/papers/{pid}", headers=h))
    assert detail["status"] == "graded" and len(detail["questions"]) == 2
    q1, q2 = detail["questions"]
    assert q2["is_blank"] is True and q2["result"] == "blank" and q1["result"] == "wrong"
    assert all(pg["recognize_status"] == "done" and pg["upload_no"] == pg["page_no"] for pg in detail["pages"])
    s = detail["summary"]
    assert (s["question_count"], s["wrong_count"], s["blank_count"], s["wrong_total"], s["in_book_count"]) == (2, 1, 1, 2, 0)

    # 改判 → 正确率变化
    out = data(await client.post(f"{API}/papers/{pid}/questions/{q1['id']}/override", headers=h, json={"result": "correct"}))
    assert out["summary"]["correct_count"] == 1 and out["question"]["result_source"] == "student"
    bad = await client.post(f"{API}/papers/{pid}/questions/{q1['id']}/override", headers=h, json={"result": "partial"})
    assert bad.status_code == 400

    # 已批改后不能再改题干 / 作答（校对只对旧的待校对试卷开放）
    assert (await client.patch(f"{API}/papers/{pid}/questions/{q1['id']}", headers=h, json={"stem_text": "x"})).status_code == 409

    # 入错题本：单题 + 批量
    one = data(await client.post(f"{API}/papers/{pid}/questions/{q2['id']}/to-wrong-book", headers=h))
    assert one["wrong_record_id"]
    dup = await client.post(f"{API}/papers/{pid}/questions/{q2['id']}/to-wrong-book", headers=h)
    assert dup.status_code == 409
    batch = data(await client.post(f"{API}/papers/{pid}/to-wrong-book", headers=h, json={}))
    assert batch == {"added": 0, "skipped": 0, "failed": []}                    # q1 已被改判为正确，q2 已入本

    # 列表、改名、删除
    listing = data(await client.get(f"{API}/papers", headers=h, params={"keyword": "接口测试"}))
    assert listing["total"] == 1 and listing["list"][0]["in_book_count"] == 1 and listing["list"][0]["wrong_total"] == 1
    assert data(await client.patch(f"{API}/papers/{pid}", headers=h, json={"title": "新名字"}))["title"] == "新名字"
    assert data(await client.delete(f"{API}/papers/{pid}", headers=h))["deleted"] == 1
    assert (await client.get(f"{API}/papers/{pid}", headers=h)).status_code == 404


async def test_upload_validation_errors(client, use_rollback_db, student, fake_runner):
    h = auth(student)
    r = await client.post(f"{API}/papers", headers=h, data={"subject_code": "MATH"}, files=[("images", ("x.gif", b"GIF89a" + b"0" * 20, "image/gif"))])
    assert r.status_code == 400 and "JPG" in r.json()["msg"]
    r = await client.post(f"{API}/papers", headers=h, data={"subject_code": "NOPE"}, files=[("images", ("x.png", PNG, "image/png"))])
    assert r.status_code == 400
    assert (await client.post(f"{API}/papers", headers=h, data={"subject_code": "MATH"})).status_code == 422          # 没有图片


async def test_regrade_retry_and_rejudge_routes(client, use_rollback_db, rollback_db, student, fake_runner, monkeypatch):
    h = auth(student)
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong")])
    q = (await questions(rollback_db, p))[0]
    from app.services import exam_review
    monkeypatch.setattr(exam_review, "rejudge", partial(exam_review.rejudge, call=Fake(rule=lambda s: "correct")))
    r = data(await client.post(f"{API}/papers/{p.id}/questions/{q.id}/rejudge", headers=h, json={"student_note": "答案在草稿区"}))
    assert r["question"]["result"] == "correct" and r["question"]["rejudge_left"] == 2
    assert (await client.post(f"{API}/papers/{p.id}/questions/{q.id}/rejudge", headers=h, json={"student_note": ""})).status_code == 400
    assert data(await client.post(f"{API}/papers/{p.id}/regrade", headers=h, json={"keep_overrides": False}))["status"] == "grading"
    # 后台任务已把它重新判完
    assert data(await client.get(f"{API}/papers/{p.id}", headers=h))["status"] == "graded"
    assert (await client.post(f"{API}/papers/{p.id}/retry", headers=h)).status_code == 409                  # 不是 failed


# ── 后台配置 ──
async def test_admin_config_get_put_and_audit(client, use_rollback_db, rollback_db):
    from app.models.audit import AdminAuditLog
    sup = {"Authorization": f"Bearer {create_access_token(1, 'admin', 'SUPER_ADMIN')}"}
    normal = {"Authorization": f"Bearer {create_access_token(7, 'admin_01', 'ADMIN')}"}
    got = data(await client.get("/api/v1/admin/exam-grading/config", headers=normal))
    assert got["config"]["max_pages"] == 8 and got["config"]["enabled"] is True and got["config"]["recognize_thinking"] is True and got["config"]["figure_grading"] is True
    assert got["defaults"]["max_pages"] == 8                                                              # 一并返回默认值，给页面「恢复默认」用
    assert (await client.put("/api/v1/admin/exam-grading/config", headers=normal, json={"max_pages": 3})).status_code == 403
    assert (await client.put("/api/v1/admin/exam-grading/config", headers=sup, json={"max_pages": 99})).status_code == 400
    saved = data(await client.put("/api/v1/admin/exam-grading/config", headers=sup, json={"max_pages": 3}))
    assert saved["max_pages"] == 3 and saved["daily_upload_limit"] == 5                                   # 只改传入的项
    assert data(await client.get("/api/v1/admin/exam-grading/config", headers=normal))["config"]["max_pages"] == 3
    off = data(await client.put("/api/v1/admin/exam-grading/config", headers=sup, json={"recognize_thinking": False}))
    assert off["recognize_thinking"] is False and off["max_pages"] == 3
    logs = (await rollback_db.execute(select(AdminAuditLog).where(AdminAuditLog.action == "EXAM_UPDATE_CONFIG").order_by(AdminAuditLog.id.desc()).limit(2))).scalars().all()
    assert logs[0].detail["before"]["recognize_thinking"] is True and logs[0].detail["after"]["recognize_thinking"] is False     # 最近一次：关闭识别长思考
    assert logs[1].detail["before"]["max_pages"] == 8 and logs[1].detail["after"]["max_pages"] == 3                            # 上一次：页数 8 → 3


async def test_upload_blocked_when_disabled(client, use_rollback_db, rollback_db, student, fake_runner):
    from app.services import exam_grading_config
    await exam_grading_config.save(rollback_db, {**exam_grading_config.DEFAULTS, "enabled": False}, admin_id=1)
    before = (await rollback_db.execute(text("SELECT count(*) FROM eg_papers"))).scalar_one()
    r = await upload(client, student)
    assert r.status_code == 403
    assert (await client.get(f"{API}/papers", headers=auth(student))).status_code == 200                   # 查询不受开关影响
    assert (await rollback_db.execute(text("SELECT count(*) FROM eg_papers"))).scalar_one() == before          # 没有新建试卷


async def test_retry_failed_pages_route(client, use_rollback_db, rollback_db, student, fake_runner):
    h = auth(student)
    fake_runner.pages[2] = [{"no": "2", "type": "SINGLE_CHOICE", "stem": "第二页的题", "student_answer": "A", "confidence": 0.9}]       # 重试时第 2 页识别成功
    p = await make_paper(rollback_db, student, 3, status="to_check")
    await add_questions(rollback_db, p, [(1, {})])
    await rollback_db.execute(text("UPDATE eg_pages SET recognize_status = CASE WHEN page_no = 2 THEN 'failed' ELSE 'done' END, fail_reason = CASE WHEN page_no = 2 THEN 'ai_error' END WHERE paper_id = CAST(:p AS uuid)"), {"p": p.id})
    pid = p.id
    rollback_db.expire_all()
    detail = data(await client.get(f"{API}/papers/{pid}", headers=h))
    assert {x["page_no"]: x["recognize_status"] for x in detail["pages"]} == {1: "done", 2: "failed", 3: "done"}
    r = data(await client.post(f"{API}/papers/{pid}/pages/retry", headers=h, json={"page_nos": [2]}))
    assert r["status"] in ("recognizing", "to_check")                               # 假模型在后台任务里已把它识别完
    assert (await client.post(f"{API}/papers/{pid}/pages/retry", headers=h, json={})).status_code == 400   # 已经没有失败的页了
