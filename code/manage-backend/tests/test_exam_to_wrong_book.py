"""试卷批改：试卷题目入错题本（单题 / 批量），复用错题本的确认入本逻辑"""
import pytest
from sqlalchemy import select, text

from app.core.exceptions import AppException
from app.models.student import WbExternalItem, WrongAnswerRecord
from app.services import exam_paper, exam_to_wrong_book, wrong_actions, wrong_external
from tests.exam_factory import (  # noqa: F401
    _cleanup_page_files,
    add_questions,
    graded,
    make_paper,
    questions,
)


async def graded_paper(db, student, specs=None):
    p = await make_paper(db, student, 2, status="graded", title="期中模拟卷")
    await add_questions(db, p, specs or [graded(1, "wrong", knowledge_point_ids=[], page_no=2), graded(2, "correct"), graded(3, "partial", question_type="APPLICATION"),
                                         (4, {"result": "blank", "ai_result": "blank", "is_blank": True, "student_answer": None}), graded(5, "unjudged")])
    return p


# ── 纯函数 ──
def test_to_ai_solution_shapes_analysis_into_steps():
    sol = exam_to_wrong_book.to_ai_solution("C", "先判断相似\n再由对应边成比例得 x=2\n", "对应边弄反")
    assert sol == {"answer": "C", "steps": ["先判断相似", "再由对应边成比例得 x=2"], "pitfalls": [], "diagnosis": "对应边弄反", "power_view": None}
    assert exam_to_wrong_book.to_ai_solution("C", None, None) is None and exam_to_wrong_book.to_ai_solution(None, "", "x") is None
    assert len(exam_to_wrong_book.to_ai_solution(None, "\n".join(f"步骤{i}" for i in range(30)), None)["steps"]) == 12


# ── 单题 ──
async def test_add_one_rejects_wrong_state_and_ineligible(rollback_db, student):
    p = await graded_paper(rollback_db, student)
    qs = await questions(rollback_db, p)
    with pytest.raises(AppException) as e:
        await exam_to_wrong_book.add_one(rollback_db, student, p.id, qs[1].id)        # 答对的题
    assert e.value.http_status == 400 and e.value.code == "EXAM-007"
    with pytest.raises(AppException) as e:
        await exam_to_wrong_book.add_one(rollback_db, student, p.id, qs[4].id)        # 未自评的无法判定
    assert e.value.code == "EXAM-007"
    with pytest.raises(AppException) as e:
        await exam_to_wrong_book.add_one(rollback_db, student, p.id, "00000000-0000-0000-0000-000000000000")
    assert e.value.code == "EXAM-009"
    t = await make_paper(rollback_db, student, 1, status="to_check")
    await add_questions(rollback_db, t, [(1, {"result": "wrong"})])
    with pytest.raises(AppException) as e:
        await exam_to_wrong_book.add_one(rollback_db, student, t.id, (await questions(rollback_db, t))[0].id)
    assert e.value.code == "EXAM-004"


async def test_add_one_creates_wrong_book_record(rollback_db, student):
    p = await graded_paper(rollback_db, student)
    q = (await questions(rollback_db, p))[0]
    rec_id = await exam_to_wrong_book.add_one(rollback_db, student, p.id, q.id)
    rec = (await rollback_db.execute(select(WrongAnswerRecord).where(WrongAnswerRecord.id == rec_id))).scalar_one()
    item = (await rollback_db.execute(select(WbExternalItem).where(WbExternalItem.id == rec.external_item_id))).scalar_one()
    assert (rec.student_id, rec.source_type, rec.source_module, rec.student_answer, rec.correct_answer) == (student.id, "exam", "external", "B", "C")
    assert rec.error_cause_source == "ai" and rec.error_cause is None            # 「不确定，让 AI 判断」：错因后续由错题本机制补判
    assert (item.status, item.source_type, item.source_note, item.created_by_role, item.error_cause_mode) == ("confirmed", "exam", "期中模拟卷", "STUDENT", "unsure")
    assert item.eg_question_id == q.id and item.stem_text == "第1题" and item.subject_id == p.subject_id
    assert item.image_path == (await _page_path(rollback_db, p, 2))               # 用该题所在页（第 2 页）的原图
    assert item.ai_solution["answer"] == "C" and item.ai_solution["diagnosis"] == "错了" and item.solution == "解析"
    await rollback_db.refresh(q)
    assert q.wrong_record_id == rec_id
    detail = await exam_paper.paper_detail(rollback_db, p)
    d1 = detail["questions"][0]
    assert d1["in_wrong_book"] == {"record_id": rec_id} and d1["can_add_to_wrong_book"] is False
    assert detail["summary"]["in_book_count"] == 1 and detail["summary"]["wrong_total"] == 3


async def _page_path(db, paper, page_no):
    return (await db.execute(text("SELECT image_path FROM eg_pages WHERE paper_id = CAST(:p AS uuid) AND page_no = :n"), {"p": paper.id, "n": page_no})).scalar_one()


async def test_add_one_twice_conflicts_until_removed_from_wrong_book(rollback_db, student):
    p = await graded_paper(rollback_db, student)
    q = (await questions(rollback_db, p))[0]
    first = await exam_to_wrong_book.add_one(rollback_db, student, p.id, q.id)
    with pytest.raises(AppException) as e:
        await exam_to_wrong_book.add_one(rollback_db, student, p.id, q.id)
    assert e.value.http_status == 409 and e.value.code == "EXAM-006"
    await wrong_actions.remove_item(rollback_db, student.id, first)               # 学生在错题本里移出
    detail = await exam_paper.paper_detail(rollback_db, p)
    assert detail["questions"][0]["in_wrong_book"] is None and detail["questions"][0]["can_add_to_wrong_book"] is True
    second = await exam_to_wrong_book.add_one(rollback_db, student, p.id, q.id)
    assert second != first
    await rollback_db.refresh(q)
    assert q.wrong_record_id == second


async def test_unjudged_question_can_be_added_after_self_judging(rollback_db, student):
    p = await graded_paper(rollback_db, student)
    q = (await questions(rollback_db, p))[4]
    q.result, q.result_source = "wrong", "student"                                # 学生自评为错
    await rollback_db.flush()
    assert await exam_to_wrong_book.add_one(rollback_db, student, p.id, q.id)


# ── 批量 ──
async def test_add_many_defaults_to_all_wrong_and_skips_existing(rollback_db, student):
    p = await graded_paper(rollback_db, student)
    out = await exam_to_wrong_book.add_many(rollback_db, student, p.id, None)
    assert out == {"added": 3, "skipped": 0, "failed": []}                        # 错、部分对、未作答
    again = await exam_to_wrong_book.add_many(rollback_db, student, p.id, None)
    assert again == {"added": 0, "skipped": 0, "failed": []}                      # 默认只处理「可入本且未入本」的题
    qs = await questions(rollback_db, p)
    explicit = await exam_to_wrong_book.add_many(rollback_db, student, p.id, [qs[0].id, qs[1].id, "00000000-0000-0000-0000-000000000000"])
    assert explicit["added"] == 0 and explicit["skipped"] == 1
    assert {f["question_id"] for f in explicit["failed"]} == {qs[1].id, "00000000-0000-0000-0000-000000000000"}


async def test_add_many_one_failure_does_not_affect_others(rollback_db, student, monkeypatch):
    p = await graded_paper(rollback_db, student)
    real, calls = wrong_external.confirm, {"n": 0}

    async def flaky(db, item_id, student_id):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("错题本写入失败")
        return await real(db, item_id, student_id)
    monkeypatch.setattr(wrong_external, "confirm", flaky)
    out = await exam_to_wrong_book.add_many(rollback_db, student, p.id, None)
    assert out["added"] == 2 and out["skipped"] == 0 and len(out["failed"]) == 1 and "稍后重试" in out["failed"][0]["reason"]
    leftover = (await rollback_db.execute(text("SELECT count(*) FROM wb_external_items WHERE source_type = 'exam' AND student_id = :s AND status = 'to_confirm'"), {"s": student.id})).scalar_one()
    assert leftover == 0                                                           # 失败那题的半成品外部题被保存点回滚，没有残留
    recs = (await rollback_db.execute(select(WrongAnswerRecord).where(WrongAnswerRecord.student_id == student.id, WrongAnswerRecord.source_type == "exam"))).scalars().all()
    assert len(recs) == 2


async def test_add_many_requires_graded(rollback_db, student):
    t = await make_paper(rollback_db, student, 1, status="grading")
    with pytest.raises(AppException) as e:
        await exam_to_wrong_book.add_many(rollback_db, student, t.id, None)
    assert e.value.code == "EXAM-004"
