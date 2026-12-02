"""试卷批改：试卷的创建、列表、详情、改名、删除、汇总（rollback_db + 本地库真实学生）"""
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.core.exceptions import AppException
from app.models.exam import EgPage, EgPaper, EgQuestion, EgTask
from app.services import exam_grading_config, exam_paper, wrong_files

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
JPG = b"\xff\xd8\xff" + b"0" * 32


@pytest.fixture(autouse=True)
def _cleanup_page_files():
    """测试里落盘的页图在结束时删掉（数据库行由回滚夹具撤销）"""
    d = wrong_files.PRIVATE_ROOT / wrong_files.EXAM_DIR
    before = set(d.glob("*")) if d.exists() else set()
    yield
    if d.exists():
        for f in set(d.glob("*")) - before:
            f.unlink()


@pytest.fixture
async def other_student(rollback_db, student):
    """另一个真实学生（eg_papers.student_id 有外键，不能随便造 ID）"""
    from app.models.student import Student
    o = (await rollback_db.execute(select(Student).where(Student.user_type == "STUDENT", Student.id != student.id, Student.deleted_at.is_(None))
                                   .order_by(Student.id).limit(1))).scalar_one_or_none()
    if not o:
        o = Student(user_type="STUDENT", nickname="另一个学生", grade="G8", is_active=True)
        rollback_db.add(o)
        await rollback_db.flush()
    return o


def cfg(**kw):
    async def load(db):
        return {**exam_grading_config.DEFAULTS, **kw}
    return load


async def make_paper(db, student, *, status="graded", title="期中卷", subject_id=1, accuracy=None, created_at=None, deleted=False, **kw):
    p = EgPaper(student_id=student.id, title=title, subject_id=subject_id, status=status, page_count=1, accuracy=accuracy, **kw)
    if created_at:
        p.created_at = created_at
    if deleted:
        p.deleted_at = datetime.now(UTC)
    db.add(p)
    await db.flush()
    return p


async def make_question(db, paper, seq_no, result="wrong", **kw):
    q = EgQuestion(paper_id=paper.id, seq_no=seq_no, page_no=kw.pop("page_no", 1), stem_text=f"第{seq_no}题", question_type=kw.pop("question_type", "SINGLE_CHOICE"),
                   student_answer="B", result=result, ai_result=result, result_source="ai", reference_answer="C", analysis="解析", wrong_reason="错了", **kw)
    db.add(q)
    await db.flush()
    return q


# ── 纯函数 ──
def test_check_images_accepts_known_types():
    assert exam_paper.check_images([PNG, JPG], 8, 8) == ["png", "jpg"]


@pytest.mark.parametrize("images", [[], [PNG] * 9, [b"GIF89a" + b"0" * 30], [PNG + b"0" * (8 * 1024 * 1024)]])
def test_check_images_rejects_bad_input(images):
    with pytest.raises(ValueError):
        exam_paper.check_images(images, 8, 8)


def test_default_title_uses_beijing_date():
    assert exam_paper.default_title("数学", datetime(2026, 12, 1, 17, 0, tzinfo=UTC)) == "数学 12-02 试卷"      # 北京时间已过零点


def test_sort_whitelist():
    assert exam_paper.order_sql("accuracy_asc").startswith("p.accuracy ASC NULLS LAST")
    assert exam_paper.order_sql("accuracy_desc").startswith("p.accuracy DESC NULLS LAST")
    assert exam_paper.order_sql("drop table") == exam_paper.order_sql("created_desc")


# ── 创建 ──
async def test_create_paper_writes_paper_pages_task_and_files(rollback_db, student, monkeypatch):
    monkeypatch.setattr(exam_grading_config, "load", cfg())
    p = await exam_paper.create_paper(rollback_db, student, "MATH", None, None, [PNG, JPG])
    assert p.status == "recognizing" and p.page_count == 2 and p.student_id == student.id
    assert p.title.startswith("数学 ") and p.title.endswith("试卷")
    pages = (await rollback_db.execute(select(EgPage).where(EgPage.paper_id == p.id).order_by(EgPage.page_no))).scalars().all()
    assert [x.page_no for x in pages] == [1, 2]
    assert all(x.image_path.startswith("exam_grading/") and (wrong_files.PRIVATE_ROOT / x.image_path).is_file() for x in pages)
    t = (await rollback_db.execute(select(EgTask).where(EgTask.paper_id == p.id))).scalar_one()
    assert (t.stage, t.status) == ("recognize", "queued")


async def test_create_paper_rejects_when_disabled_or_over_limit_or_bad_subject(rollback_db, student, monkeypatch):
    monkeypatch.setattr(exam_grading_config, "load", cfg(enabled=False))
    with pytest.raises(AppException) as e:
        await exam_paper.create_paper(rollback_db, student, "MATH", None, None, [PNG])
    assert e.value.http_status == 403 and e.value.code == "EXAM-001"

    monkeypatch.setattr(exam_grading_config, "load", cfg(daily_upload_limit=1))
    await make_paper(rollback_db, student, deleted=True)                 # 已删除的也计入当日份数
    with pytest.raises(AppException) as e:
        await exam_paper.create_paper(rollback_db, student, "MATH", None, None, [PNG])
    assert e.value.http_status == 429 and e.value.code == "EXAM-003"

    monkeypatch.setattr(exam_grading_config, "load", cfg())
    with pytest.raises(AppException) as e:
        await exam_paper.create_paper(rollback_db, student, "NOPE", None, None, [PNG])
    assert e.value.http_status == 400
    with pytest.raises(AppException) as e:
        await exam_paper.create_paper(rollback_db, student, "MATH", None, None, [b"GIF89a" + b"0" * 20])
    assert e.value.code == "EXAM-002"


# ── 归属 ──
async def test_owned_paper_hides_other_students_and_deleted(rollback_db, student):
    mine = await make_paper(rollback_db, student)
    assert (await exam_paper.owned_paper(rollback_db, mine.id, student.id)).id == mine.id
    for pid, sid in ((mine.id, student.id + 9999), (str(uuid.uuid4()), student.id)):
        with pytest.raises(AppException) as e:
            await exam_paper.owned_paper(rollback_db, pid, sid)
        assert e.value.http_status == 404 and e.value.code == "EXAM-009"
    gone = await make_paper(rollback_db, student, deleted=True)
    with pytest.raises(AppException):
        await exam_paper.owned_paper(rollback_db, gone.id, student.id)


# ── 列表 ──
async def test_list_filters_sort_and_paging(rollback_db, student, other_student):
    now = datetime.now(UTC)
    a = await make_paper(rollback_db, student, title="数学期中", subject_id=1, accuracy=0.9, created_at=now - timedelta(days=1))
    b = await make_paper(rollback_db, student, title="物理周测", subject_id=2, accuracy=0.5, created_at=now - timedelta(days=2))
    c = await make_paper(rollback_db, student, title="数学期末", subject_id=1, accuracy=None, status="to_check", created_at=now)
    await make_paper(rollback_db, student, title="已删除", deleted=True)
    await make_paper(rollback_db, student, title="别人的试卷")
    await rollback_db.execute(text("UPDATE eg_papers SET student_id = :o WHERE title = '别人的试卷'"), {"o": other_student.id})

    r = await exam_paper.list_papers(rollback_db, student.id)
    assert [x["title"] for x in r["list"]] == ["数学期末", "数学期中", "物理周测"] and r["total"] == 3 and r["total_pages"] == 1
    assert (await exam_paper.list_papers(rollback_db, student.id, keyword="期中"))["list"][0]["id"] == a.id
    assert [x["id"] for x in (await exam_paper.list_papers(rollback_db, student.id, subject_code="PHYSICS"))["list"]] == [b.id]
    assert [x["id"] for x in (await exam_paper.list_papers(rollback_db, student.id, status="to_check,failed"))["list"]] == [c.id]
    today = now.astimezone(exam_paper.BJ).date()
    assert [x["id"] for x in (await exam_paper.list_papers(rollback_db, student.id, date_from=today))["list"]] == [c.id]
    desc = await exam_paper.list_papers(rollback_db, student.id, sort="accuracy_desc")
    assert [x["id"] for x in desc["list"]] == [a.id, b.id, c.id]             # 空值排最后
    asc = await exam_paper.list_papers(rollback_db, student.id, sort="accuracy_asc")
    assert [x["id"] for x in asc["list"]] == [b.id, a.id, c.id]
    p1 = await exam_paper.list_papers(rollback_db, student.id, page=1, limit=2)
    assert len(p1["list"]) == 2 and p1["total"] == 3 and p1["total_pages"] == 2


async def test_list_item_summary_counts_in_book_and_queued(rollback_db, student):
    p = await make_paper(rollback_db, student, status="graded", question_count=3, wrong_count=2, correct_count=1)
    await make_question(rollback_db, p, 1, "wrong")
    await make_question(rollback_db, p, 2, "blank")
    await make_question(rollback_db, p, 3, "correct")
    t = await make_paper(rollback_db, student, status="recognizing", title="处理中")
    rollback_db.add(EgTask(paper_id=t.id, stage="recognize", status="queued"))
    await rollback_db.flush()
    items = {x["title"]: x for x in (await exam_paper.list_papers(rollback_db, student.id))["list"]}
    g = items["期中卷"]
    assert g["wrong_total"] == 2 and g["in_book_count"] == 0 and g["queued"] is False
    assert g["subject"] == {"code": "MATH", "name": "数学"}
    r = items["处理中"]
    assert r["queued"] is True and r["accuracy"] is None and r["correct_count"] is None and r["wrong_total"] is None


# ── 详情 ──
async def test_detail_hides_judgement_before_graded(rollback_db, student):
    p = await make_paper(rollback_db, student, status="grading", question_count=2)
    await make_question(rollback_db, p, 1, "wrong")
    await make_question(rollback_db, p, 2, None)
    d = await exam_paper.paper_detail(rollback_db, p)
    assert d["progress"] == {"done": 1, "total": 2} and d["summary"]["accuracy"] is None and d["summary"]["correct_count"] is None
    assert all(q["result"] is None and q["reference_answer"] is None and q["can_add_to_wrong_book"] is False for q in d["questions"])
    p.status = "to_check"
    d = await exam_paper.paper_detail(rollback_db, p)
    assert d["questions"][0]["stem_text"] == "第1题" and d["questions"][0]["result"] is None


async def test_detail_graded_shape_and_page_urls(rollback_db, student):
    p = await make_paper(rollback_db, student, status="graded", question_count=2, wrong_count=1, correct_count=1, accuracy=0.5)
    rollback_db.add(EgPage(paper_id=p.id, page_no=1, image_path=wrong_files.new_name("jpg", wrong_files.EXAM_DIR), recognize_status="done"))
    await make_question(rollback_db, p, 1, "wrong", rejudge_count=1, knowledge_point_ids=[])
    await make_question(rollback_db, p, 2, "correct")
    d = await exam_paper.paper_detail(rollback_db, p)
    assert d["subject"] == {"code": "MATH", "name": "数学"} and d["pages"][0]["image_url"].startswith("/api/v1/files/exam_grading/")
    q1, q2 = d["questions"]
    assert q1["result"] == "wrong" and q1["reference_answer"] == "C" and q1["can_add_to_wrong_book"] is True and q1["in_wrong_book"] is None
    assert q1["rejudge_left"] == 2 and q2["can_add_to_wrong_book"] is False
    assert d["summary"]["wrong_total"] == 1 and d["summary"]["in_book_count"] == 0


# ── 改名 / 删除 / 汇总 ──
async def test_rename_paper(rollback_db, student):
    p = await make_paper(rollback_db, student)
    assert (await exam_paper.rename_paper(rollback_db, p.id, student.id, "  新名字 ")).title == "新名字"
    for bad in ("", "   ", "字" * 101):
        with pytest.raises(AppException):
            await exam_paper.rename_paper(rollback_db, p.id, student.id, bad)


async def test_delete_papers_is_soft_and_scoped_to_owner(rollback_db, student, other_student):
    p1, p2 = await make_paper(rollback_db, student), await make_paper(rollback_db, student)
    other = await make_paper(rollback_db, student)
    await rollback_db.execute(text("UPDATE eg_papers SET student_id = :o WHERE id = CAST(:i AS uuid)"), {"o": other_student.id, "i": other.id})
    n = await exam_paper.delete_papers(rollback_db, student.id, [p1.id, p2.id, other.id, str(uuid.uuid4())])
    assert n == 2
    row = (await rollback_db.execute(text("SELECT deleted_at FROM eg_papers WHERE id = CAST(:i AS uuid)"), {"i": p1.id})).scalar_one()
    assert row is not None
    still = (await rollback_db.execute(text("SELECT deleted_at FROM eg_papers WHERE id = CAST(:i AS uuid)"), {"i": other.id})).scalar_one()
    assert still is None


async def test_recompute_summary(rollback_db, student):
    p = await make_paper(rollback_db, student, status="graded")
    for i, r in enumerate(["correct"] * 6 + ["partial", "wrong", "blank", "unjudged"], start=1):
        await make_question(rollback_db, p, i, r)
    await exam_paper.recompute_summary(rollback_db, p)
    assert (p.question_count, p.correct_count, p.partial_count, p.wrong_count, p.blank_count, p.unjudged_count) == (10, 6, 1, 1, 1, 1)
    assert float(p.accuracy) == round(6.5 / 9, 3)


async def test_detail_pages_carry_recognition_status_and_question_counts(rollback_db, student):
    p = await make_paper(rollback_db, student, status="recognizing", question_count=2)
    for no, st, reason in ((1, "done", None), (2, "running", None), (3, "failed", "ai_error"), (4, "pending", None)):
        rollback_db.add(EgPage(paper_id=p.id, page_no=no, image_path=wrong_files.new_name("jpg", wrong_files.EXAM_DIR), recognize_status=st, fail_reason=reason,
                               fail_detail="AI 返回的内容格式异常，请重试" if reason else None))
    await make_question(rollback_db, p, 1, None, page_no=1)
    await make_question(rollback_db, p, 2, None, page_no=1)
    await rollback_db.flush()
    d = await exam_paper.paper_detail(rollback_db, p)
    got = {x["page_no"]: (x["recognize_status"], x["fail_reason"], x["question_count"]) for x in d["pages"]}
    assert got == {1: ("done", None, 2), 2: ("running", None, 0), 3: ("failed", "ai_error", 0), 4: ("pending", None, 0)}
    assert d["pages"][2]["fail_detail"] == "AI 返回的内容格式异常，请重试" and d["pages"][0]["image_url"]


async def test_detail_tells_the_page_whether_figure_questions_can_be_rejudged(rollback_db, student, monkeypatch):
    p = await make_paper(rollback_db, student, status="graded")
    monkeypatch.setattr(exam_grading_config, "load", cfg())
    assert (await exam_paper.paper_detail(rollback_db, p))["figure_grading"] is True
    monkeypatch.setattr(exam_grading_config, "load", cfg(figure_grading=False))
    assert (await exam_paper.paper_detail(rollback_db, p))["figure_grading"] is False


async def test_detail_exposes_original_upload_position_and_papers_own_question_number(rollback_db, student):
    """页序按页码调整后，界面要能标出「原第 N 张」；题目要能显示试卷上印的原题号（不是整卷重新编的序号）"""
    p = await make_paper(rollback_db, student, status="graded", question_count=1)
    rollback_db.add(EgPage(paper_id=p.id, page_no=1, upload_no=3, image_path=wrong_files.new_name("jpg", wrong_files.EXAM_DIR), recognize_status="done"))
    q = await make_question(rollback_db, p, 7, "correct")
    q.paper_no, q.section_title = "2", "二、填空题"
    await rollback_db.flush()
    d = await exam_paper.paper_detail(rollback_db, p)
    assert d["pages"][0]["upload_no"] == 3
    assert (d["questions"][0]["seq_no"], d["questions"][0]["paper_no"], d["questions"][0]["section_title"]) == (7, "2", "二、填空题")
