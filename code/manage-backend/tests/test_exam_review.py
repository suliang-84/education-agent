"""试卷批改：校对、确认、重新批改、重试、改判、AI 重判（rollback_db + 假模型）"""
import pytest
from sqlalchemy import select, text

from app.core.exceptions import AppException
from app.models.exam import EgPage
from app.services import exam_grading_config, exam_review
from tests.exam_factory import (  # noqa: F401
    PNG,
    Fake,
    _cleanup_page_files,
    add_questions,
    cfg,
    graded,
    make_paper,
    questions,
    tasks_of,
)


# ── 纯函数：校对修改的清洗 ──
def test_clean_patch_trims_and_sets_blank_from_answer():
    assert exam_review.clean_question_patch({"stem_text": "  题干 ", "student_answer": " B ", "foo": 1}) == {"stem_text": "题干", "student_answer": "B", "is_blank": False}
    assert exam_review.clean_question_patch({"student_answer": "  "}) == {"student_answer": None, "is_blank": True}
    assert exam_review.clean_question_patch({"is_blank": True}) == {"student_answer": None, "is_blank": True}
    assert exam_review.clean_question_patch({"is_blank": False}) == {"is_blank": False}
    assert exam_review.clean_question_patch({"question_type": None}) == {"question_type": None}


@pytest.mark.parametrize("body", [{"stem_text": "  "}, {"stem_text": "字" * 5001}, {"student_answer": "字" * 5001}, {"question_type": "ESSAY"},
                                  {"stem_text": 1}, {"is_blank": "yes"}])
def test_clean_patch_rejects_bad_values(body):
    with pytest.raises(ValueError):
        exam_review.clean_question_patch(body)


# ── 校对（仅 to_check） ──
async def test_proofreading_requires_to_check(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [(1, {})])
    q = (await questions(rollback_db, p))[0]
    for call in (lambda: exam_review.update_question(rollback_db, p.id, student.id, q.id, {"stem_text": "x"}),
                 lambda: exam_review.add_question(rollback_db, p.id, student.id, {"stem_text": "x"}),
                 lambda: exam_review.delete_question(rollback_db, p.id, student.id, q.id),
                 lambda: exam_review.add_pages(rollback_db, student, p.id, [PNG])):
        with pytest.raises(AppException) as e:
            await call()
        assert e.value.http_status == 409 and e.value.code == "EXAM-004"


async def test_update_question(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="to_check")
    await add_questions(rollback_db, p, [(1, {"needs_check": True})])
    q = (await questions(rollback_db, p))[0]
    out = await exam_review.update_question(rollback_db, p.id, student.id, q.id, {"stem_text": "新题干", "student_answer": ""})
    assert (out.stem_text, out.student_answer, out.is_blank, out.needs_check) == ("新题干", None, True, False)
    with pytest.raises(AppException) as e:
        await exam_review.update_question(rollback_db, p.id, student.id, q.id, {"stem_text": ""})
    assert e.value.http_status == 400
    with pytest.raises(AppException) as e:                    # 不存在的题 / 别的试卷的题
        await exam_review.update_question(rollback_db, p.id, student.id, "00000000-0000-0000-0000-000000000000", {"stem_text": "x"})
    assert e.value.code == "EXAM-009"


async def test_add_question_inserts_and_renumbers(rollback_db, student, monkeypatch):
    monkeypatch.setattr(exam_grading_config, "load", cfg(max_questions=10))
    p = await make_paper(rollback_db, student, 2, status="to_check")
    await add_questions(rollback_db, p, [(1, {}), (2, {}), (3, {})])
    await exam_review.add_question(rollback_db, p.id, student.id, {"stem_text": "插入的", "after_seq_no": 1})
    await exam_review.add_question(rollback_db, p.id, student.id, {"stem_text": "末尾的", "student_answer": "A"})
    await rollback_db.refresh(p)
    assert [(q.seq_no, q.stem_text) for q in await questions(rollback_db, p)] == [(1, "第1题"), (2, "插入的"), (3, "第2题"), (4, "第3题"), (5, "末尾的")]
    assert p.question_count == 5
    last = (await questions(rollback_db, p))[-1]
    assert last.student_answer == "A" and last.is_blank is False
    with pytest.raises(AppException) as e:
        await exam_review.add_question(rollback_db, p.id, student.id, {"stem_text": ""})
    assert e.value.http_status == 400


async def test_add_question_respects_max_questions(rollback_db, student, monkeypatch):
    monkeypatch.setattr(exam_grading_config, "load", cfg(max_questions=10))
    p = await make_paper(rollback_db, student, 1, status="to_check")
    await add_questions(rollback_db, p, [(i, {}) for i in range(1, 11)])
    with pytest.raises(AppException) as e:
        await exam_review.add_question(rollback_db, p.id, student.id, {"stem_text": "第 11 题"})
    assert e.value.code == "EXAM-002"


async def test_delete_question_renumbers(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="to_check")
    await add_questions(rollback_db, p, [(1, {}), (2, {}), (3, {})])
    mid = (await questions(rollback_db, p))[1]
    await exam_review.delete_question(rollback_db, p.id, student.id, mid.id)
    await rollback_db.refresh(p)
    assert [(q.seq_no, q.stem_text) for q in await questions(rollback_db, p)] == [(1, "第1题"), (2, "第3题")] and p.question_count == 2


async def test_add_pages(rollback_db, student, monkeypatch):
    monkeypatch.setattr(exam_grading_config, "load", cfg(max_pages=3))
    p = await make_paper(rollback_db, student, 2, status="to_check")
    await exam_review.add_pages(rollback_db, student, p.id, [PNG])
    await rollback_db.refresh(p)
    pages = (await rollback_db.execute(select(EgPage).where(EgPage.paper_id == p.id).order_by(EgPage.page_no))).scalars().all()
    assert p.status == "recognizing" and p.page_count == 3 and [g.page_no for g in pages] == [1, 2, 3] and pages[2].recognize_status == "pending"
    assert (await tasks_of(rollback_db, p, "recognize"))[-1].status == "queued"
    p.status = "to_check"
    await rollback_db.flush()
    with pytest.raises(AppException) as e:                       # 已 3 页，再补就超上限
        await exam_review.add_pages(rollback_db, student, p.id, [PNG])
    assert e.value.code == "EXAM-002"


# ── 确认 / 重新批改 / 重试 ──
async def test_confirm(rollback_db, student):
    empty = await make_paper(rollback_db, student, 1, status="to_check")
    with pytest.raises(AppException) as e:
        await exam_review.confirm(rollback_db, empty.id, student.id)
    assert e.value.code == "EXAM-008"
    p = await make_paper(rollback_db, student, 1, status="to_check")
    await add_questions(rollback_db, p, [(1, {})])
    out = await exam_review.confirm(rollback_db, p.id, student.id)
    assert out.status == "grading" and out.confirmed_at is not None
    assert [(t.stage, t.status) for t in await tasks_of(rollback_db, p, "grade")] == [("grade", "queued")]
    with pytest.raises(AppException) as e:
        await exam_review.confirm(rollback_db, p.id, student.id)
    assert e.value.code == "EXAM-004"


async def test_regrade_keep_or_drop_overrides(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "correct", result_source="student", ai_result="wrong"), graded(2, "wrong")])
    out = await exam_review.regrade(rollback_db, p.id, student.id, keep_overrides=True)
    assert out.status == "grading"
    assert [q.result_source for q in await questions(rollback_db, p)] == ["student", "ai"]
    p.status = "graded"
    await rollback_db.flush()
    await exam_review.regrade(rollback_db, p.id, student.id, keep_overrides=False)
    assert [q.result_source for q in await questions(rollback_db, p)] == [None, "ai"]       # 改判标记被清掉，重新批改会覆盖
    with pytest.raises(AppException) as e:
        await exam_review.regrade(rollback_db, p.id, student.id, keep_overrides=True)        # 已在 grading
    assert e.value.code == "EXAM-004"


async def test_retry_by_failed_stage(rollback_db, student):
    g = await make_paper(rollback_db, student, 1, status="failed", fail_stage="grade", fail_reason="timeout")
    await add_questions(rollback_db, g, [(1, {})])
    out = await exam_review.retry(rollback_db, g.id, student.id)
    assert out.status == "grading" and out.fail_reason is None and (await tasks_of(rollback_db, g, "grade"))[-1].status == "queued"

    r = await make_paper(rollback_db, student, 2, status="failed", fail_stage="recognize", fail_reason="no_question")     # 没有任何题：整卷重识别
    rid = r.id
    await rollback_db.execute(text("UPDATE eg_pages SET recognize_status = 'done' WHERE paper_id = CAST(:i AS uuid)"), {"i": rid})
    sid = student.id
    rollback_db.expire_all()                       # 页状态是用原生 SQL 改的，清掉会话缓存再读
    out = await exam_review.retry(rollback_db, rid, sid)
    pages = (await rollback_db.execute(select(EgPage).where(EgPage.paper_id == rid).execution_options(populate_existing=True))).scalars().all()
    assert out.status == "recognizing" and {x.recognize_status for x in pages} == {"pending"}

    await rollback_db.refresh(student)
    ok = await make_paper(rollback_db, student, 1, status="to_check")
    with pytest.raises(AppException) as e:
        await exam_review.retry(rollback_db, ok.id, student.id)
    assert e.value.code == "EXAM-004"


# ── 改判 ──
async def test_override_updates_summary_and_keeps_ai_result(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong"), graded(2, "correct"), graded(3, "unjudged")])
    out = await exam_review.override(rollback_db, p.id, student.id, (await questions(rollback_db, p))[0].id, "correct")
    q = (await questions(rollback_db, p))[0]
    assert (q.result, q.ai_result, q.result_source) == ("correct", "wrong", "student")
    assert out["summary"]["correct_count"] == 2 and out["summary"]["wrong_count"] == 0 and out["question"]["result"] == "correct" and out["warning"] is None
    # 无法判定的题自评为错 → 可入本
    out = await exam_review.override(rollback_db, p.id, student.id, (await questions(rollback_db, p))[2].id, "wrong")
    assert out["question"]["can_add_to_wrong_book"] is True


async def test_override_rules(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong"), graded(2, "wrong", question_type="APPLICATION")])
    q1, q2 = await questions(rollback_db, p)
    with pytest.raises(AppException) as e:
        await exam_review.override(rollback_db, p.id, student.id, q1.id, "partial")          # 客观题不能部分对
    assert e.value.code == "EXAM-012"
    assert (await exam_review.override(rollback_db, p.id, student.id, q2.id, "partial"))["question"]["result"] == "partial"
    for bad in ("blank", "unjudged", "great"):
        with pytest.raises(AppException) as e:
            await exam_review.override(rollback_db, p.id, student.id, q1.id, bad)
        assert e.value.http_status == 400
    g = await make_paper(rollback_db, student, 1, status="grading")
    await add_questions(rollback_db, g, [(1, {})])
    with pytest.raises(AppException) as e:
        await exam_review.override(rollback_db, g.id, student.id, (await questions(rollback_db, g))[0].id, "wrong")
    assert e.value.code == "EXAM-004"


async def test_override_to_correct_warns_when_already_in_book(rollback_db, student, monkeypatch):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong")])
    q = (await questions(rollback_db, p))[0]

    async def fake_in_book(db, ids):
        return {q.id: "rec-1"}
    monkeypatch.setattr(exam_review.exam_paper, "in_book_map", fake_in_book)
    out = await exam_review.override(rollback_db, p.id, student.id, q.id, "correct")
    assert "已在错题本" in out["warning"]


# ── AI 重判 ──
async def test_rejudge_success_updates_ai_fields_and_counts(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong")])
    q = (await questions(rollback_db, p))[0]
    fake = Fake(rule=lambda s: "correct")
    out = await exam_review.rejudge(rollback_db, p.id, student.id, q.id, "答案写在草稿区", call=fake)
    await rollback_db.refresh(q)
    assert (q.result, q.ai_result, q.result_source, q.rejudge_count, q.student_note) == ("correct", "correct", "ai", 1, "答案写在草稿区")
    assert "答案写在草稿区" in fake.grade_messages[0][1]["content"]                # 补充说明送给了模型
    assert out["summary"]["correct_count"] == 1 and out["question"]["rejudge_left"] == 2


async def test_rejudge_keeps_student_choice_but_updates_ai_result(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "correct", result_source="student", ai_result="wrong")])
    q = (await questions(rollback_db, p))[0]
    await exam_review.rejudge(rollback_db, p.id, student.id, q.id, "再看看", call=Fake(rule=lambda s: "wrong"))
    await rollback_db.refresh(q)
    assert (q.result, q.result_source, q.ai_result) == ("correct", "student", "wrong")


async def test_rejudge_guards(rollback_db, student, monkeypatch):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong", rejudge_count=3), graded(2, "wrong"), graded(3, "unjudged", has_figure=True)])
    q1, q2, q3 = await questions(rollback_db, p)
    with pytest.raises(AppException) as e:
        await exam_review.rejudge(rollback_db, p.id, student.id, q2.id, "  ", call=Fake())
    assert e.value.code == "EXAM-010"
    with pytest.raises(AppException) as e:
        await exam_review.rejudge(rollback_db, p.id, student.id, q1.id, "说明", call=Fake())
    assert e.value.http_status == 429 and e.value.code == "EXAM-005"
    with pytest.raises(AppException) as e:
        await exam_review.rejudge(rollback_db, p.id, student.id, q3.id, "说明", call=Fake())       # 含图题 AI 看不到图
    assert e.value.http_status == 400


async def test_rejudge_model_failure_does_not_consume_a_try(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong")])
    q = (await questions(rollback_db, p))[0]
    with pytest.raises(AppException) as e:
        await exam_review.rejudge(rollback_db, p.id, student.id, q.id, "说明", call=Fake(fail_grade_calls=1))
    assert e.value.http_status == 502 and e.value.code == "EXAM-011"
    await rollback_db.refresh(q)
    assert q.rejudge_count == 0 and q.result == "wrong"
