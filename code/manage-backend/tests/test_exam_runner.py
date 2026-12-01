"""试卷批改：异步识别与判分的编排（rollback_db + 假模型，不调用真实大模型）"""
import json
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.models.exam import EgPage, EgPaper, EgQuestion, EgTask
from app.services import exam_grading_config, exam_runner, wrong_files

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


@pytest.fixture(autouse=True)
def _cleanup_page_files():
    d = wrong_files.PRIVATE_ROOT / wrong_files.EXAM_DIR
    before = set(d.glob("*")) if d.exists() else set()
    yield
    if d.exists():
        for f in set(d.glob("*")) - before:
            f.unlink()


def cfg(**kw):
    async def load(db):
        return {**exam_grading_config.DEFAULTS, **kw}
    return load


def rq(stem, answer="B", **kw):
    return {"no": "1", "type": "SINGLE_CHOICE", "stem": stem, "student_answer": answer, "confidence": 0.9, **kw}


class Fake:
    """假模型：识别按页返回预设（可以是题目列表、原始字符串或异常），判分按 rule(seq_no) 给判定"""

    def __init__(self, pages=None, rule=lambda s: "wrong", fail_grade_calls=0):
        self.pages, self.rule, self.fail_grade_calls = pages or {}, rule, fail_grade_calls
        self.recog_calls: list[int] = []
        self.grade_calls: list[list[int]] = []

    async def __call__(self, messages):
        system = messages[0]["content"]
        if "一页已作答试卷" in system:
            n = int(re.search(r"第 (\d+) 页", system).group(1))
            self.recog_calls.append(n)
            spec = self.pages[n]
            if isinstance(spec, BaseException):
                raise spec
            text_ = spec if isinstance(spec, str) else json.dumps({"questions": spec, "page_note": ""}, ensure_ascii=False)
        else:
            seqs = [x["seq_no"] for x in json.loads(messages[1]["content"])]
            self.grade_calls.append(seqs)
            if self.fail_grade_calls > 0:
                self.fail_grade_calls -= 1
                raise RuntimeError("boom")
            text_ = json.dumps({"results": [{"seq_no": s, "reference_answer": "C", "analysis": "解析", "result": self.rule(s),
                                             "wrong_reason": "错了", "knowledge_points": [], "confidence": 0.9} for s in seqs]}, ensure_ascii=False)
        return {"text": text_, "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "model": "fake-model"}


async def make_paper(db, student, n_pages=0, status="recognizing", **kw):
    p = EgPaper(student_id=student.id, title="测试卷", subject_id=1, grade_code="G8", status=status, page_count=n_pages, **kw)
    db.add(p)
    await db.flush()
    for i in range(1, n_pages + 1):
        key = wrong_files.new_name("png", wrong_files.EXAM_DIR)
        (wrong_files.PRIVATE_ROOT / key).parent.mkdir(parents=True, exist_ok=True)
        (wrong_files.PRIVATE_ROOT / key).write_bytes(PNG)
        db.add(EgPage(paper_id=p.id, page_no=i, image_path=key))
    stage = "recognize" if status == "recognizing" else "grade"
    db.add(EgTask(paper_id=p.id, stage=stage, status="queued"))
    await db.flush()
    return p


async def add_questions(db, paper, specs):
    """specs: [(seq_no, 额外字段)]，默认是有作答的普通单选题"""
    for seq, extra in specs:
        base = {"stem_text": f"第{seq}题", "question_type": "SINGLE_CHOICE", "student_answer": "B", "is_blank": False, "page_no": 1}
        db.add(EgQuestion(paper_id=paper.id, seq_no=seq, **{**base, **extra}))
    paper.question_count = len(specs)
    await db.flush()


async def questions(db, paper):
    return (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper.id).order_by(EgQuestion.seq_no))).scalars().all()


async def task_of(db, paper, stage):
    return (await db.execute(select(EgTask).where(EgTask.paper_id == paper.id, EgTask.stage == stage).order_by(EgTask.id.desc()))).scalars().first()


# ── 纯函数 ──
def test_contiguous_runs():
    assert exam_runner.contiguous_runs([1, 2, 3]) == [[1, 2, 3]]
    assert exam_runner.contiguous_runs([3, 1, 5, 4]) == [[1], [3, 4, 5]]
    assert exam_runner.contiguous_runs([]) == []


def test_fail_reason_of():
    class Resp:
        status_code = 400

    class HttpErr(Exception):
        response = Resp()

    assert exam_runner.fail_reason_of(TimeoutError())[0] == "timeout"
    assert exam_runner.fail_reason_of(HttpErr())[0] == "ai_error"
    assert exam_runner.fail_reason_of(ValueError("大模型没有返回 JSON"))[0] == "image_unclear"
    assert exam_runner.fail_reason_of(RuntimeError("LLM_API_KEY 未配置")) == ("ai_error", "AI 服务未配置")
    assert exam_runner.fail_reason_of(RuntimeError("x"))[0] == "ai_error"


# ── 识别 ──
async def test_recognition_success_merges_and_numbers_questions(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 2)
    fake = Fake(pages={1: [rq("第一题"), rq("第二题")], 2: [rq("第三题"), rq("第四题")]})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert p.status == "to_check" and p.question_count == 4 and p.recognized_at is not None and p.fail_reason is None
    qs = await questions(rollback_db, p)
    assert [(q.seq_no, q.page_no, q.stem_text) for q in qs] == [(1, 1, "第一题"), (2, 1, "第二题"), (3, 2, "第三题"), (4, 2, "第四题")]
    pages = (await rollback_db.execute(select(EgPage).where(EgPage.paper_id == p.id))).scalars().all()
    assert {x.recognize_status for x in pages} == {"done"}
    t = await task_of(rollback_db, p, "recognize")
    assert t.status == "done" and t.model == "fake-model" and t.prompt_tokens == 20 and t.completion_tokens == 10 and t.cost_ms is not None


async def test_recognition_cross_page_question_is_merged(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 2)
    fake = Fake(pages={1: [rq("如图，在△ABC 中，", answer="", continues_to_next=True)], 2: [rq("求证：AB=AC", answer="证明略", continues_from_prev=True)]})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    qs = await questions(rollback_db, p)
    assert len(qs) == 1 and qs[0].stem_text == "如图，在△ABC 中，\n求证：AB=AC" and qs[0].page_no == 1


async def test_recognition_failures_are_classified(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 1)
    await exam_runner.run_recognition(p.id, call=Fake(pages={1: []}), session_factory=session_factory)
    await rollback_db.refresh(p)
    assert (p.status, p.fail_stage, p.fail_reason) == ("failed", "recognize", "no_question")

    p2 = await make_paper(rollback_db, student, 1)
    await exam_runner.run_recognition(p2.id, call=Fake(pages={1: "不是 JSON"}), session_factory=session_factory)
    await rollback_db.refresh(p2)
    assert (p2.status, p2.fail_reason) == ("failed", "image_unclear")

    p3 = await make_paper(rollback_db, student, 1)
    await exam_runner.run_recognition(p3.id, call=Fake(pages={1: TimeoutError()}), session_factory=session_factory)
    await rollback_db.refresh(p3)
    assert (p3.status, p3.fail_reason) == ("failed", "timeout")
    assert (await task_of(rollback_db, p3, "recognize")).status == "failed"


async def test_retry_only_recognizes_failed_pages_and_keeps_page_order(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 3)
    first = Fake(pages={1: [rq("p1")], 2: "坏输出", 3: [rq("p3")]})
    await exam_runner.run_recognition(p.id, call=first, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert p.status == "failed" and p.question_count == 2          # 成功的页已保留
    pages = {x.page_no: x.recognize_status for x in (await rollback_db.execute(select(EgPage).where(EgPage.paper_id == p.id))).scalars().all()}
    assert pages == {1: "done", 2: "failed", 3: "done"}

    p.status = "recognizing"
    rollback_db.add(EgTask(paper_id=p.id, stage="recognize", status="queued"))
    await rollback_db.flush()
    second = Fake(pages={2: [rq("p2")]})
    await exam_runner.run_recognition(p.id, call=second, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert second.recog_calls == [2]                               # 只重跑失败的页
    assert p.status == "to_check"
    assert [(q.seq_no, q.stem_text) for q in await questions(rollback_db, p)] == [(1, "p1"), (2, "p2"), (3, "p3")]     # 按页序重新编号


async def test_recognition_truncates_to_max_questions(rollback_db, student, session_factory, monkeypatch):
    monkeypatch.setattr(exam_grading_config, "load", cfg(max_questions=10))
    p = await make_paper(rollback_db, student, 2)
    fake = Fake(pages={1: [rq(f"a{i}") for i in range(8)], 2: [rq(f"b{i}") for i in range(8)]})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    assert len(await questions(rollback_db, p)) == 10


async def test_runs_do_nothing_for_wrong_status_or_deleted(rollback_db, student, session_factory):
    fake = Fake(pages={1: [rq("x")]})
    graded = await make_paper(rollback_db, student, 1, status="graded")
    await exam_runner.run_recognition(graded.id, call=fake, session_factory=session_factory)
    deleted = await make_paper(rollback_db, student, 1)
    deleted.deleted_at = datetime.now(UTC)
    await rollback_db.flush()
    await exam_runner.run_recognition(deleted.id, call=fake, session_factory=session_factory)
    await exam_runner.run_grading(graded.id, call=fake, session_factory=session_factory)
    assert fake.recog_calls == [] and fake.grade_calls == []


# ── 判分 ──
async def test_grading_presettles_blank_and_figure_without_calling_model(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 0, status="grading")
    await add_questions(rollback_db, p, [(1, {"is_blank": True, "student_answer": None}), (2, {"has_figure": True}), (3, {}), (4, {})])
    fake = Fake(rule=lambda s: "correct" if s == 3 else "wrong")
    await exam_runner.run_grading(p.id, call=fake, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert fake.grade_calls == [[3, 4]]
    assert [q.result for q in await questions(rollback_db, p)] == ["blank", "unjudged", "correct", "wrong"]
    assert (p.status, p.correct_count, p.wrong_count, p.blank_count, p.unjudged_count, p.question_count) == ("graded", 1, 1, 1, 1, 4)
    assert float(p.accuracy) == round(1 / 3, 3) and p.graded_at is not None      # 分母 = 4 题 − 1 道无法判定，未作答仍算错
    q3 = (await questions(rollback_db, p))[2]
    assert (q3.reference_answer, q3.analysis, q3.result_source, q3.ai_result) == ("C", "解析", "ai", "correct")
    t = await task_of(rollback_db, p, "grade")
    assert t.status == "done" and t.model == "fake-model"


async def test_grading_splits_into_batches_of_eight(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 0, status="grading")
    await add_questions(rollback_db, p, [(i, {}) for i in range(1, 20)])
    fake = Fake()
    await exam_runner.run_grading(p.id, call=fake, session_factory=session_factory)
    assert sorted(len(c) for c in fake.grade_calls) == [3, 8, 8]


async def test_grading_batch_retries_once_then_falls_back_to_unjudged(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 0, status="grading")
    await add_questions(rollback_db, p, [(1, {}), (2, {})])
    ok = Fake(fail_grade_calls=1)                      # 第一次失败，第二次成功
    await exam_runner.run_grading(p.id, call=ok, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert len(ok.grade_calls) == 2 and p.status == "graded" and [q.result for q in await questions(rollback_db, p)] == ["wrong", "wrong"]

    p2 = await make_paper(rollback_db, student, 0, status="grading")
    await add_questions(rollback_db, p2, [(1, {}), (2, {})])
    bad = Fake(fail_grade_calls=2)                     # 两次都失败
    await exam_runner.run_grading(p2.id, call=bad, session_factory=session_factory)
    await rollback_db.refresh(p2)
    assert p2.status == "graded" and p2.unjudged_count == 2 and p2.accuracy is None
    assert all(q.result == "unjudged" and "自评" in q.wrong_reason for q in await questions(rollback_db, p2))


async def test_grading_keeps_student_overrides(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 0, status="grading")
    await add_questions(rollback_db, p, [(1, {"result": "correct", "ai_result": "wrong", "result_source": "student"}), (2, {})])
    fake = Fake(rule=lambda s: "wrong")
    await exam_runner.run_grading(p.id, call=fake, session_factory=session_factory)
    qs = await questions(rollback_db, p)
    assert fake.grade_calls == [[2]]
    assert (qs[0].result, qs[0].result_source, qs[1].result) == ("correct", "student", "wrong")
    await rollback_db.refresh(p)
    assert p.correct_count == 1 and p.wrong_count == 1


# ── 排队与超时恢复 ──
async def test_release_queue_allows_two_at_a_time(rollback_db, student):
    ps = [await make_paper(rollback_db, student, 0) for _ in range(3)]
    started = await exam_runner.release_queue(rollback_db, student.id)
    assert [pid for pid, _ in started] == [ps[0].id, ps[1].id] and {s for _, s in started} == {"recognize"}
    assert (await task_of(rollback_db, ps[2], "recognize")).status == "queued"
    assert await exam_runner.release_queue(rollback_db, student.id) == []          # 已满 2 个
    t0 = await task_of(rollback_db, ps[0], "recognize")
    t0.status = "done"
    await rollback_db.flush()
    assert [pid for pid, _ in await exam_runner.release_queue(rollback_db, student.id)] == [ps[2].id]


async def test_sweep_stuck_fails_old_processing_papers_only(rollback_db, student, session_factory):
    old = await make_paper(rollback_db, student, 0, status="grading")
    fresh = await make_paper(rollback_db, student, 0, status="recognizing")
    waiting = await make_paper(rollback_db, student, 0, status="recognizing")          # 排队中，任务还是 queued，不算卡住
    for p, mins in ((old, 11), (fresh, 9), (waiting, 30)):
        await rollback_db.execute(text("UPDATE eg_papers SET updated_at = :t WHERE id = CAST(:i AS uuid)"), {"t": datetime.now(UTC) - timedelta(minutes=mins), "i": p.id})
    await rollback_db.execute(text("UPDATE eg_tasks SET status = 'running' WHERE paper_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": old.id, "b": fresh.id})
    rollback_db.expire_all()
    n = await exam_runner.sweep_stuck(session_factory=session_factory)
    assert n == 1
    await rollback_db.refresh(old)
    await rollback_db.refresh(fresh)
    await rollback_db.refresh(waiting)
    assert (old.status, old.fail_stage, old.fail_reason) == ("failed", "grade", "timeout")
    assert fresh.status == "recognizing"
    assert waiting.fail_reason != "timeout"            # 排队中的不会被当成卡住；old 失败后腾出名额，它会被放行（这里没有页图，放行后因「未识别到题目」失败，与超时无关）
    assert (await task_of(rollback_db, old, "grade")).status == "failed"
