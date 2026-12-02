"""试卷批改：校对、确认、重新批改、重试、改判、AI 重判（rollback_db + 假模型）"""
import pytest
from sqlalchemy import select, text

from app.core.exceptions import AppException
from app.models.exam import EgPage
from app.services import exam_grading, exam_grading_config, exam_review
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
    monkeypatch.setattr(exam_grading_config, "load", cfg(figure_grading=False))
    with pytest.raises(AppException) as e:
        await exam_review.rejudge(rollback_db, p.id, student.id, q3.id, "说明", call=Fake())       # 含图题：后台关闭「带图判题」时 AI 看不到图，不能重判
    assert e.value.http_status == 400 and "带图判题" in e.value.msg


async def test_rejudge_model_failure_does_not_consume_a_try(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong")])
    q = (await questions(rollback_db, p))[0]
    with pytest.raises(AppException) as e:
        await exam_review.rejudge(rollback_db, p.id, student.id, q.id, "说明", call=Fake(fail_grade_calls=1))
    assert e.value.http_status == 502 and e.value.code == "EXAM-011"
    await rollback_db.refresh(q)
    assert q.rejudge_count == 0 and q.result == "wrong"


# ── 单页重试（待校对时，只重新识别失败的页） ──
async def failed_pages_paper(db, student) -> str:
    """3 页的待校对试卷：第 1 页已识别，第 2、3 页识别失败；返回试卷 ID（顺便清掉会话缓存，后面读库拿最新状态）"""
    p = await make_paper(db, student, 3, status="to_check")
    pid = p.id
    await db.execute(text("""UPDATE eg_pages SET recognize_status = CASE WHEN page_no = 1 THEN 'done' ELSE 'failed' END,
                             fail_reason = CASE WHEN page_no = 1 THEN NULL ELSE 'ai_error' END,
                             fail_detail = CASE WHEN page_no = 1 THEN NULL ELSE 'AI 返回的内容格式异常，请重试' END WHERE paper_id = CAST(:p AS uuid)"""), {"p": pid})
    db.expire_all()
    await db.refresh(student)
    return pid


async def page_states(db, pid):
    rows = (await db.execute(select(EgPage).where(EgPage.paper_id == pid).execution_options(populate_existing=True))).scalars().all()
    return {x.page_no: (x.recognize_status, x.fail_reason) for x in rows}


async def test_retry_pages_resets_only_selected_failed_pages(rollback_db, student):
    pid = await failed_pages_paper(rollback_db, student)
    out = await exam_review.retry_pages(rollback_db, pid, student.id, [2])
    assert out.status == "recognizing"
    assert await page_states(rollback_db, pid) == {1: ("done", None), 2: ("pending", None), 3: ("failed", "ai_error")}
    assert (await tasks_of(rollback_db, out, "recognize"))[-1].status == "queued"


async def test_retry_pages_defaults_to_all_failed_pages(rollback_db, student):
    pid = await failed_pages_paper(rollback_db, student)
    await exam_review.retry_pages(rollback_db, pid, student.id, None)
    assert await page_states(rollback_db, pid) == {1: ("done", None), 2: ("pending", None), 3: ("pending", None)}


async def test_retry_pages_guards(rollback_db, student):
    ok = await make_paper(rollback_db, student, 2, status="to_check")                 # 没有失败的页
    with pytest.raises(AppException) as e:
        await exam_review.retry_pages(rollback_db, ok.id, student.id, None)
    assert e.value.http_status == 400
    busy = await make_paper(rollback_db, student, 1, status="recognizing")           # 正在识别：不能同时再重试
    with pytest.raises(AppException) as e:
        await exam_review.retry_pages(rollback_db, busy.id, student.id, None)
    assert e.value.code == "EXAM-004"


async def test_retry_pages_works_after_the_paper_was_graded(rollback_db, student):
    """识别完自动批改，所以失败页多半是批改完成之后才重试：已批改的试卷也能重试失败页，其它页和已判分的题不动"""
    p = await make_paper(rollback_db, student, 2, status="graded")
    pid = p.id
    await rollback_db.execute(text("UPDATE eg_pages SET recognize_status = CASE WHEN page_no = 1 THEN 'done' ELSE 'failed' END WHERE paper_id = CAST(:p AS uuid)"), {"p": pid})
    rollback_db.expire_all()
    await rollback_db.refresh(student)
    out = await exam_review.retry_pages(rollback_db, pid, student.id, None)
    assert out.status == "recognizing"
    assert await page_states(rollback_db, pid) == {1: ("done", None), 2: ("pending", None)}


async def test_regrade_clears_results_that_will_be_rejudged_so_progress_starts_at_zero(rollback_db, student):
    """判分进度 = 已有判定的题数 / 总数；重新批改时旧判定不清掉，进度条一开始就是 100%。学生改判过且保留的题不清"""
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "correct", result_source="student", ai_result="wrong"), graded(2, "wrong"), graded(3, "partial")])
    qs = await questions(rollback_db, p)
    await exam_review.regrade(rollback_db, p.id, student.id, keep_overrides=True)
    for q in qs:
        await rollback_db.refresh(q)                  # 清空是原生 SQL 做的，刷新会话里的对象再读
    assert [q.result for q in qs] == ["correct", None, None]


# ── 含图题的 AI 重判（后台开着「带图判题」时，连同页图一起重判） ──
async def figure_graded(db, student, **extra):
    p = await make_paper(db, student, 1, status="graded")              # 带 1 页真实存在的页图文件
    await add_questions(db, p, [graded(1, "unjudged", has_figure=True, **extra)])
    return p, (await questions(db, p))[0]


async def test_rejudge_figure_question_sends_the_page_image(rollback_db, student):
    p, q = await figure_graded(rollback_db, student)
    fake = Fake(rule=lambda s: "wrong", confidence=0.92)
    out = await exam_review.rejudge(rollback_db, p.id, student.id, q.id, "D 是 BC 的中点", call=fake)
    await rollback_db.refresh(q)
    assert fake.figure_calls == [[1]] and fake.grade_calls == []        # 带页图的请求，不是纯文本
    img_msg = fake.grade_messages[0][1]["content"]
    assert img_msg[0]["image_url"]["url"].startswith("data:image/") and "D 是 BC 的中点" in img_msg[1]["text"]
    assert (q.result, q.rejudge_count) == ("wrong", 1) and out["summary"]["wrong_count"] == 1


async def test_rejudge_figure_question_needs_higher_confidence(rollback_db, student):
    p, q = await figure_graded(rollback_db, student)
    await exam_review.rejudge(rollback_db, p.id, student.id, q.id, "说明", call=Fake(rule=lambda s: "correct", confidence=0.8))
    await rollback_db.refresh(q)
    assert q.result == "unjudged" and "AI 原判：正确" in q.wrong_reason and q.rejudge_count == 1      # 把握不足仍是无法判定，但这次重判算数


async def test_rejudge_drawing_question_is_never_correct(rollback_db, student):
    p, q = await figure_graded(rollback_db, student, stem_text="画图题：请画出△ABC关于直线x=-1对称的图形", question_type="APPLICATION")
    await exam_review.rejudge(rollback_db, p.id, student.id, q.id, "我已经画好了", call=Fake(rule=lambda s: "correct"))
    await rollback_db.refresh(q)
    assert q.result == "unjudged" and q.wrong_reason == exam_grading.DRAWING_NOTE


async def test_rejudge_figure_question_without_page_image_is_refused_without_using_a_try(rollback_db, student):
    p, q = await figure_graded(rollback_db, student)
    pid, qid = p.id, q.id
    await rollback_db.execute(text("UPDATE eg_pages SET image_path = 'exam_grading/00000000000000000000000000000000.jpg' WHERE paper_id = CAST(:p AS uuid)"), {"p": pid})
    rollback_db.expire_all()
    await rollback_db.refresh(student)
    with pytest.raises(AppException) as e:
        await exam_review.rejudge(rollback_db, pid, student.id, qid, "说明", call=Fake())
    assert e.value.http_status == 400 and "图片" in e.value.msg
    q2 = (await questions(rollback_db, await exam_paper_owned(rollback_db, pid, student)))[0]
    assert q2.rejudge_count == 0


async def exam_paper_owned(db, pid, student):
    from app.services import exam_paper
    return await exam_paper.owned_paper(db, pid, student.id)


# ── 修正识别内容并重判 ──
async def test_correct_updates_content_and_rejudges(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong", result_source="student", ai_result="wrong")])
    q = (await questions(rollback_db, p))[0]
    fake = Fake(rule=lambda s: "correct")
    out = await exam_review.correct(rollback_db, p.id, student.id, q.id, {"student_answer": "B"}, call=fake)
    await rollback_db.refresh(q)
    assert (q.student_answer, q.result, q.result_source, q.ai_result, q.rejudge_count) == ("B", "correct", "ai", "correct", 1)
    assert out["summary"]["correct_count"] == 1


async def test_correct_blank_skips_ai(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong")])
    q = (await questions(rollback_db, p))[0]
    await exam_review.correct(rollback_db, p.id, student.id, q.id, {"is_blank": True}, call=Fake(rule=lambda s: "correct"))
    await rollback_db.refresh(q)
    assert (q.is_blank, q.student_answer, q.result) == (True, None, "blank")


async def test_correct_failure_changes_nothing(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong")])
    q = (await questions(rollback_db, p))[0]
    old = q.student_answer

    async def boom(*a, **k):
        raise RuntimeError("x")
    with pytest.raises(AppException) as e:
        await exam_review.correct(rollback_db, p.id, student.id, q.id, {"student_answer": "Z"}, call=boom)
    await rollback_db.refresh(q)
    assert e.value.code == "EXAM-011" and q.student_answer == old and (q.rejudge_count or 0) == 0


async def test_correct_guards(rollback_db, student):
    p = await make_paper(rollback_db, student, 1, status="graded")
    await add_questions(rollback_db, p, [graded(1, "wrong", rejudge_count=3), graded(2, "wrong")])
    q1, q2 = await questions(rollback_db, p)
    with pytest.raises(AppException) as e:
        await exam_review.correct(rollback_db, p.id, student.id, q1.id, {"student_answer": "A"}, call=Fake())
    assert e.value.code == "EXAM-005"
    with pytest.raises(AppException):
        await exam_review.correct(rollback_db, p.id, student.id, q2.id, {}, call=Fake())
    with pytest.raises(AppException):
        await exam_review.correct(rollback_db, p.id, student.id, q2.id, {"stem_text": ""}, call=Fake())
    p2 = await make_paper(rollback_db, student, 1, status="to_check")
    await add_questions(rollback_db, p2, [graded(1, "wrong")])
    q3 = (await questions(rollback_db, p2))[0]
    with pytest.raises(AppException) as e:
        await exam_review.correct(rollback_db, p2.id, student.id, q3.id, {"student_answer": "A"}, call=Fake())
    assert e.value.code == "EXAM-004"
