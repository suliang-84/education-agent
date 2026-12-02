"""试卷批改：异步识别与判分的编排（rollback_db + 假模型，不调用真实大模型）"""
import json  # noqa: F401
import re  # noqa: F401
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.models.exam import EgPage, EgPaper, EgQuestion, EgTask
from app.services import exam_grading, exam_grading_config, exam_review, exam_runner, wrong_files
from tests.exam_factory import Fake, Seq, Trunc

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


async def make_paper(db, student, n_pages=0, status="recognizing", **kw):
    p = EgPaper(**{"student_id": student.id, "title": "测试卷", "subject_id": 1, "grade_code": "G8", "status": status, "page_count": n_pages, **kw})
    db.add(p)
    await db.flush()
    for i in range(1, n_pages + 1):
        key = wrong_files.new_name("png", wrong_files.EXAM_DIR)
        (wrong_files.PRIVATE_ROOT / key).parent.mkdir(parents=True, exist_ok=True)
        (wrong_files.PRIVATE_ROOT / key).write_bytes(PNG)
        db.add(EgPage(paper_id=p.id, page_no=i, upload_no=i, image_path=key))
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


async def tasks_of_stage(db, paper, stage):
    return (await db.execute(select(EgTask).where(EgTask.paper_id == paper.id, EgTask.stage == stage).order_by(EgTask.id))).scalars().all()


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
    assert exam_runner.fail_reason_of(ValueError("大模型没有返回 JSON")) == ("ai_error", "AI 返回的内容格式异常，请重试")      # 格式错不是「图片不清楚」
    assert exam_runner.fail_reason_of(exam_runner.RecognizeError("other", "页图文件找不到了")) == ("other", "页图文件找不到了")
    assert exam_runner.fail_reason_of(RuntimeError("LLM_API_KEY 未配置")) == ("ai_error", "AI 服务未配置")
    assert exam_runner.fail_reason_of(RuntimeError("x"))[0] == "ai_error"


# ── 大模型调用参数：输出上限 + 失败重试时关闭长思考 ──
def test_call_params_budget_and_fallback():
    """推理模型常把输出上限花在「思考」上、没来得及给答案（返回的是半截思考内容，truncated=True）。
    所以输出上限要给足；第一次失败后的重试一律关闭长思考，更稳也更快"""
    cfg = dict(exam_grading_config.DEFAULTS)
    off = {"thinking": {"type": "disabled"}}
    assert exam_runner.call_params("recognize", 0, cfg) == {"max_tokens": 16000, "extra": None}            # 默认：第一次开长思考（真实照片实测更准）
    assert exam_runner.call_params("recognize", 1, cfg) == {"max_tokens": 16000, "extra": off}            # 重试：关闭
    assert exam_runner.call_params("recognize", 0, {**cfg, "recognize_thinking": False})["extra"] == off   # 后台配置关闭识别长思考
    assert exam_runner.call_params("grade", 0, cfg) == {"max_tokens": 12000, "extra": None}
    assert exam_runner.call_params("grade", 1, cfg) == {"max_tokens": 12000, "extra": off}
    assert exam_runner.call_params("grade", 0, {**cfg, "recognize_thinking": False})["extra"] is None      # 该开关只管识别，不影响判分
    assert exam_runner.call_params("grade_figure", 0, cfg) == {"max_tokens": 12000, "extra": None}          # 带图判题：同判分的预算和降级策略
    assert exam_runner.call_params("grade_figure", 1, cfg) == {"max_tokens": 12000, "extra": off}


@pytest.fixture
def handoffs(monkeypatch):
    """识别完成后会自动进入判分（run_recognition 末尾放行排队任务并启动）。识别相关的测试只关心识别本身，
    这里把「启动任务」换成记录器：试卷停在 grading、判分任务留在 queued，用 handoffs 断言交接发生了"""
    started: list[tuple[str, str]] = []

    async def record(paper_id, stage, call=None, session_factory=None):
        started.append((paper_id, stage))
    monkeypatch.setattr(exam_runner, "start", record)
    return started


# ── 识别 ──
async def test_recognition_success_merges_and_numbers_questions(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 2)
    fake = Fake(pages={1: [rq("第一题"), rq("第二题")], 2: [rq("第三题"), rq("第四题")]})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert p.status == "grading" and p.question_count == 4 and p.recognized_at is not None and p.fail_reason is None      # 识别完直接进入 AI 批改
    assert handoffs == [(p.id, "grade")]
    qs = await questions(rollback_db, p)
    assert [(q.seq_no, q.page_no, q.stem_text) for q in qs] == [(1, 1, "第一题"), (2, 1, "第二题"), (3, 2, "第三题"), (4, 2, "第四题")]
    pages = (await rollback_db.execute(select(EgPage).where(EgPage.paper_id == p.id))).scalars().all()
    assert {x.recognize_status for x in pages} == {"done"}
    t = await task_of(rollback_db, p, "recognize")
    assert t.status == "done" and t.model == "fake-model" and t.prompt_tokens == 20 and t.completion_tokens == 10 and t.cost_ms is not None


async def test_recognition_cross_page_question_is_merged(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 2)
    fake = Fake(pages={1: [rq("如图，在△ABC 中，", answer="", continues_to_next=True)], 2: [rq("求证：AB=AC", answer="证明略", continues_from_prev=True)]})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    qs = await questions(rollback_db, p)
    assert len(qs) == 1 and qs[0].stem_text == "如图，在△ABC 中，\n求证：AB=AC" and qs[0].page_no == 1


async def test_recognition_failures_are_classified(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 1)
    await exam_runner.run_recognition(p.id, call=Fake(pages={1: []}), session_factory=session_factory)
    await rollback_db.refresh(p)
    assert (p.status, p.fail_stage, p.fail_reason) == ("failed", "recognize", "no_question")

    p2 = await make_paper(rollback_db, student, 1)
    bad = Fake(pages={1: "不是 JSON"})
    await exam_runner.run_recognition(p2.id, call=bad, session_factory=session_factory)
    await rollback_db.refresh(p2)
    assert (p2.status, p2.fail_reason) == ("failed", "ai_error")             # 格式异常归为 AI 问题，不再误报「图片不清楚」
    assert bad.recog_calls == [1, 1]                                        # 自动重试了一次

    p3 = await make_paper(rollback_db, student, 1)
    slow = Fake(pages={1: TimeoutError()})
    await exam_runner.run_recognition(p3.id, call=slow, session_factory=session_factory)
    await rollback_db.refresh(p3)
    assert (p3.status, p3.fail_reason) == ("failed", "timeout")
    assert slow.recog_calls == [1]                                          # 超时不重试（避免等太久）
    assert (await task_of(rollback_db, p3, "recognize")).status == "failed"


async def pages_of(db, paper):
    return {x.page_no: x for x in (await db.execute(select(EgPage).where(EgPage.paper_id == paper.id).execution_options(populate_existing=True))).scalars().all()}


async def test_one_failed_page_does_not_stop_the_others(rollback_db, student, session_factory, handoffs):
    """真实场景：7 页里第 2 页模型一直返回坏格式，其它 6 页照常识别，整份试卷仍可校对"""
    p = await make_paper(rollback_db, student, 7)
    pages = {n: [rq(f"第{n}页的题")] for n in range(1, 8)}
    pages[2] = "{坏格式"
    fake = Fake(pages=pages)
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert (p.status, p.fail_reason, p.question_count) == ("grading", None, 6)          # 有页失败不阻塞：其余题目照常进入 AI 批改
    pg = await pages_of(rollback_db, p)
    assert {n: x.recognize_status for n, x in pg.items()} == {1: "done", 2: "failed", 3: "done", 4: "done", 5: "done", 6: "done", 7: "done"}
    assert (pg[2].fail_reason, pg[2].fail_detail) == ("ai_error", "AI 返回的内容格式异常，请重试") and pg[1].fail_reason is None
    assert [(q.seq_no, q.page_no) for q in await questions(rollback_db, p)] == [(1, 1), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7)]
    t = await task_of(rollback_db, p, "recognize")
    assert t.status == "done" and t.model == "fake-model"


async def test_bad_output_is_retried_once_per_page(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 1)
    fake = Fake(pages={1: Seq("{坏格式", [rq("好了")])})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert fake.recog_calls == [1, 1] and p.status == "grading" and p.question_count == 1


async def test_truncated_output_counts_as_failure_and_is_retried(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 1)
    half = '{"questions": [{"stem": "没写完'                                    # 被截断的半截 JSON
    fake = Fake(pages={1: Seq(Trunc(half), [rq("重试成功")])})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert fake.recog_calls == [1, 1] and p.status == "grading"
    stuck = await make_paper(rollback_db, student, 1)
    await exam_runner.run_recognition(stuck.id, call=Fake(pages={1: Trunc(half)}), session_factory=session_factory)
    await rollback_db.refresh(stuck)
    pg = await pages_of(rollback_db, stuck)
    assert stuck.status == "failed" and pg[1].recognize_status == "failed" and "太多" in pg[1].fail_detail


async def test_retry_only_recognizes_failed_pages_and_keeps_page_order(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 3)
    first = Fake(pages={1: [rq("p1")], 2: "坏输出", 3: [rq("p3")]})
    await exam_runner.run_recognition(p.id, call=first, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert p.status == "grading" and p.question_count == 2           # 成功的页已保留并进入 AI 批改
    assert {n: x.recognize_status for n, x in (await pages_of(rollback_db, p)).items()} == {1: "done", 2: "failed", 3: "done"}

    p.status = "graded"                                              # 识别完自动批改，批改完成后学生才会看到失败页并点重试
    await rollback_db.flush()
    await exam_review.retry_pages(rollback_db, p.id, student.id, None)
    await rollback_db.refresh(p)
    assert p.status == "recognizing"
    assert (await pages_of(rollback_db, p))[2].recognize_status == "pending"
    second = Fake(pages={2: [rq("p2")]})
    await exam_runner.run_recognition(p.id, call=second, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert second.recog_calls == [2]                               # 只重跑失败的页
    assert p.status == "grading" and p.question_count == 3
    assert [(q.seq_no, q.stem_text) for q in await questions(rollback_db, p)] == [(1, "p1"), (2, "p2"), (3, "p3")]     # 按页序重新编号
    assert (await pages_of(rollback_db, p))[2].fail_reason is None


async def test_recognition_truncates_to_max_questions(rollback_db, student, session_factory, monkeypatch, handoffs):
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


# ── 页序判别、题目整理、识别后自动判分 ──
def pdict(printed, questions, total=3):
    return {"page_number": printed, "page_total": total, "questions": questions}


async def test_scrambled_pages_are_reordered_by_printed_page_number(rollback_db, student, session_factory, handoffs):
    """上传顺序乱了（印着第 3、1、2 页）：识别后按页上印的页码调整，页和题的页号一起改，并记下「原来是第几张」"""
    p = await make_paper(rollback_db, student, 3)
    fake = Fake(pages={1: pdict(3, [rq("第三页的题", no="5")]), 2: pdict(1, [rq("第一页的题", no="1")]), 3: pdict(2, [rq("第二页的题", no="3")])})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    pg = await pages_of(rollback_db, p)
    assert {n: (x.upload_no, x.printed_no, x.printed_total) for n, x in pg.items()} == {1: (2, 1, 3), 2: (3, 2, 3), 3: (1, 3, 3)}
    assert [(q.seq_no, q.page_no, q.stem_text) for q in await questions(rollback_db, p)] == [(1, 1, "第一页的题"), (2, 2, "第二页的题"), (3, 3, "第三页的题")]


async def test_failed_page_keeps_its_slot_when_the_others_are_reordered(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 3)
    fake = Fake(pages={1: pdict(3, [rq("c")]), 2: "坏格式", 3: pdict(1, [rq("a")])})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    pg = await pages_of(rollback_db, p)
    assert {n: (x.upload_no, x.recognize_status) for n, x in pg.items()} == {1: (3, "done"), 2: (2, "failed"), 3: (1, "done")}      # 失败的第 2 张留在原位
    assert [(q.page_no, q.stem_text) for q in await questions(rollback_db, p)] == [(1, "a"), (3, "c")]


async def test_pages_without_printed_numbers_are_ordered_by_question_numbers(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 2)
    fake = Fake(pages={1: pdict(None, [rq("后面的题", no="6"), rq("再后面", no="7")], None), 2: pdict(None, [rq("前面的题", no="1"), rq("第二题", no="2")], None)})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    assert [(q.page_no, q.stem_text) for q in await questions(rollback_db, p)] == [(1, "前面的题"), (1, "第二题"), (2, "后面的题"), (2, "再后面")]
    assert [x.upload_no for x in (await pages_of(rollback_db, p)).values()] == [2, 1]


async def test_reordered_pages_still_merge_cross_page_questions(rollback_db, student, session_factory, handoffs):
    """上传顺序是 [第 2 页, 第 1 页]：跨页的题要在页序调整之后才相邻，合并要在调整之后做"""
    p = await make_paper(rollback_db, student, 2)
    fake = Fake(pages={1: pdict(2, [rq("A. 1 B. 2", answer="B", no="", continues_from_prev=True)], 2),
                       2: pdict(1, [rq("下列各数中，最小的是（ ）", answer="", no="1", continues_to_next=True)], 2)})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    qs = await questions(rollback_db, p)
    assert len(qs) == 1 and qs[0].page_no == 1 and qs[0].stem_text == "下列各数中，最小的是（ ）\nA. 1 B. 2" and qs[0].student_answer == "B"


async def test_sections_are_filled_in_and_questions_follow_the_papers_order(rollback_db, student, session_factory, handoffs):
    """归类：没读出大题标题的题沿用上一题的；排序：大题和题号都齐全时按「大题序号 → 题号」排，展示和试卷一致"""
    p = await make_paper(rollback_db, student, 1)
    items = [rq("填空 9", no="9", section="二、填空题"), rq("选择 2", no="2", section="一、选择题"), rq("选择 1", no="1", section=""), rq("解答 10", no="10", section="三、解答题")]
    # 阅读顺序里第三项没写标题：沿用上一项（选择 2 所在的「一、选择题」）
    await exam_runner.run_recognition(p.id, call=Fake(pages={1: pdict(1, items, 1)}), session_factory=session_factory)
    qs = await questions(rollback_db, p)
    assert [(q.seq_no, q.section_title[:1], q.paper_no) for q in qs] == [(1, "一", "1"), (2, "一", "2"), (3, "二", "9"), (4, "三", "10")]


async def test_recognition_hands_off_to_grading_automatically(rollback_db, student, session_factory):
    """不需要手动点「确认并批改」：识别完成后自动进入判分，并一路跑到已批改"""
    p = await make_paper(rollback_db, student, 1)
    fake = Fake(pages={1: [rq("1+1=（ ）A.1 B.2", no="1"), rq("2+2=（ ）A.3 B.4", no="2")]}, rule=lambda s: "correct")
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert p.status == "graded" and (p.correct_count, p.question_count) == (2, 2) and p.confirmed_at is not None and p.graded_at is not None
    assert fake.grade_calls == [[1, 2]]
    assert [t.status for t in await tasks_of_stage(rollback_db, p, "grade")] == ["done"]


async def test_all_pages_failed_does_not_hand_off(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 1)
    await exam_runner.run_recognition(p.id, call=Fake(pages={1: []}), session_factory=session_factory)
    await rollback_db.refresh(p)
    assert p.status == "failed" and handoffs == []


async def test_grading_only_judges_questions_that_have_no_result_yet(rollback_db, student, session_factory):
    """重试失败页识别出新题后再进入判分：已经判过的题不重判，只判新增的"""
    p = await make_paper(rollback_db, student, 1, status="grading")
    await add_questions(rollback_db, p, [(1, {"result": "correct", "ai_result": "correct", "result_source": "ai"}), (2, {})])
    fake = Fake(rule=lambda s: "wrong")
    await exam_runner.run_grading(p.id, call=fake, session_factory=session_factory)
    assert fake.grade_calls == [[2]]
    assert [q.result for q in await questions(rollback_db, p)] == ["correct", "wrong"]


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


# ── 带图判题（后台开关 figure_grading） ──
async def figure_paper(db, student, specs):
    """2 页待判分试卷：specs 是 [(seq_no, 额外字段)]，字段里可带 page_no / has_figure / stem_text / is_blank"""
    p = await make_paper(db, student, 2, status="grading")
    await add_questions(db, p, specs)
    return p


async def test_figure_questions_are_graded_with_the_page_image(rollback_db, student, session_factory):
    p = await figure_paper(rollback_db, student, [(1, {}), (2, {"has_figure": True}), (3, {"has_figure": True, "page_no": 2}),
                                                  (4, {"is_blank": True, "student_answer": None, "has_figure": True})])
    fake = Fake(rule=lambda s: "correct")
    await exam_runner.run_grading(p.id, call=fake, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert fake.grade_calls == [[1]]                                 # 普通题走纯文本
    assert sorted(fake.figure_calls) == [[2], [3]]                   # 含图题按页各发一次（带该页原图），未作答的含图题不送模型
    assert [q.result for q in await questions(rollback_db, p)] == ["correct", "correct", "correct", "blank"]
    assert p.status == "graded" and p.unjudged_count == 0
    img = [m for m in fake.grade_messages if isinstance(m[1]["content"], list)][0][1]["content"][0]
    assert img["image_url"]["url"].startswith("data:image/")


async def test_figure_grading_switch_off_keeps_self_judging(rollback_db, student, session_factory, monkeypatch):
    monkeypatch.setattr(exam_grading_config, "load", cfg(figure_grading=False))
    p = await figure_paper(rollback_db, student, [(1, {}), (2, {"has_figure": True})])
    fake = Fake(rule=lambda s: "correct")
    await exam_runner.run_grading(p.id, call=fake, session_factory=session_factory)
    qs = await questions(rollback_db, p)
    assert fake.figure_calls == [] and [q.result for q in qs] == ["correct", "unjudged"]
    assert qs[1].wrong_reason == exam_grading.FIGURE_NOTE


async def test_figure_questions_on_one_page_are_split_into_batches(rollback_db, student, session_factory):
    p = await figure_paper(rollback_db, student, [(i, {"has_figure": True}) for i in range(1, 15)])
    fake = Fake()
    await exam_runner.run_grading(p.id, call=fake, session_factory=session_factory)
    assert sorted(len(c) for c in fake.figure_calls) == [2, 6, 6]    # 每批最多 6 题，同一页的图每批各发一次


async def test_drawing_questions_never_become_correct(rollback_db, student, session_factory):
    p = await figure_paper(rollback_db, student, [(1, {"has_figure": True, "stem_text": "画图题：请画出△ABC关于直线x=-1对称的图形", "question_type": "APPLICATION"})])
    await exam_runner.run_grading(p.id, call=Fake(rule=lambda s: "correct"), session_factory=session_factory)
    q = (await questions(rollback_db, p))[0]
    assert q.result == "unjudged" and q.wrong_reason == exam_grading.DRAWING_NOTE and q.reference_answer == "C"


async def test_missing_page_image_falls_back_to_self_judging(rollback_db, student, session_factory):
    p = await figure_paper(rollback_db, student, [(1, {"has_figure": True}), (2, {"has_figure": True, "page_no": 2})])
    pid = p.id
    await rollback_db.execute(text("UPDATE eg_pages SET image_path = 'exam_grading/00000000000000000000000000000000.jpg' WHERE paper_id = CAST(:p AS uuid) AND page_no = 2"), {"p": pid})
    rollback_db.expire_all()
    fake = Fake(rule=lambda s: "correct")
    await exam_runner.run_grading(pid, call=fake, session_factory=session_factory)
    qs = await questions(rollback_db, p)
    assert fake.figure_calls == [[1]]                                # 第 2 页的图找不到：那页的含图题不送模型
    assert [q.result for q in qs] == ["correct", "unjudged"] and qs[1].wrong_reason == exam_grading.FIGURE_NOTE


async def test_figure_judgments_need_higher_confidence_than_text_ones(rollback_db, student, session_factory):
    """真实卷子：几何图题同一道题两次运行判定会翻转，一次「错（0.9）」一次「对（0.7）」；低把握的「对」最危险。
    含图题要求把握度 ≥ 0.85，否则降为无法判定；纯文本题仍按后台配置的阈值（默认 0.7）"""
    p = await figure_paper(rollback_db, student, [(1, {}), (2, {"has_figure": True})])
    await exam_runner.run_grading(p.id, call=Fake(rule=lambda s: "correct", confidence=0.8), session_factory=session_factory)
    qs = await questions(rollback_db, p)
    assert qs[0].result == "correct"                                                # 文本题 0.8 ≥ 0.7，保留
    assert qs[1].result == "unjudged" and "把握不足" in qs[1].wrong_reason and "AI 原判：正确" in qs[1].wrong_reason

    ok = await figure_paper(rollback_db, student, [(1, {"has_figure": True})])
    await exam_runner.run_grading(ok.id, call=Fake(rule=lambda s: "correct", confidence=0.9), session_factory=session_factory)
    assert (await questions(rollback_db, ok))[0].result == "correct"                # 0.9 ≥ 0.85，保留


async def test_failed_figure_batch_becomes_unjudged_without_failing_the_paper(rollback_db, student, session_factory):
    p = await figure_paper(rollback_db, student, [(1, {}), (2, {"has_figure": True})])
    fake = Fake(rule=lambda s: "wrong")
    original = fake.__call__

    async def flaky(messages):
        if isinstance(messages[1]["content"], list):
            raise RuntimeError("boom")                              # 带图的请求一直失败
        return await original(messages)
    await exam_runner.run_grading(p.id, call=flaky, session_factory=session_factory)
    await rollback_db.refresh(p)
    qs = await questions(rollback_db, p)
    assert p.status == "graded" and [q.result for q in qs] == ["wrong", "unjudged"] and qs[1].wrong_reason == exam_grading.FAILED_NOTE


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


async def test_sweep_releases_orphaned_queued_task(rollback_db, student, session_factory):
    """识别刚完成就遇到服务重启：grade 任务一直 queued、没人放行。巡检应把它放行并跑完"""
    p = await make_paper(rollback_db, student, 1, status="grading")
    pid = p.id
    await rollback_db.execute(text("DELETE FROM eg_tasks WHERE paper_id = CAST(:i AS uuid)"), {"i": pid})
    rollback_db.add(exam_runner.EgTask(paper_id=p.id, stage="grade", status="queued"))
    await rollback_db.flush()
    await rollback_db.execute(text("UPDATE eg_tasks SET created_at = :t WHERE paper_id = CAST(:i AS uuid)"), {"t": datetime.now(UTC) - timedelta(minutes=5), "i": p.id})
    rollback_db.expire_all()
    started = []

    async def fake_start(pid, stage, call=None, session_factory=None):
        started.append((pid, stage))
    import app.services.exam_runner as er
    orig, er.start = er.start, fake_start
    try:
        await er.sweep_stuck(session_factory=session_factory)
    finally:
        er.start = orig
    assert started == [(pid, "grade")]


# ── 试卷名称 ──
async def test_recognition_fills_empty_title_from_printed_name(rollback_db, student, session_factory, handoffs):
    p = await make_paper(rollback_db, student, 2, title="")
    fake = Fake(pages={1: {"questions": [rq("第一题")], "paper_title": " 八年级数学期中试卷 "}, 2: {"questions": [rq("第二题")], "paper_title": "别的标题"}})
    await exam_runner.run_recognition(p.id, call=fake, session_factory=session_factory)
    await rollback_db.refresh(p)
    assert p.title == "八年级数学期中试卷"


async def test_recognition_keeps_title_when_not_printed_or_student_named(rollback_db, student, session_factory, handoffs):
    blank = await make_paper(rollback_db, student, 1, title="")
    named = await make_paper(rollback_db, student, 1, title="我的卷子")
    fake = Fake(pages={1: {"questions": [rq("第一题")], "paper_title": "印着的名称"}})
    await exam_runner.run_recognition(named.id, call=fake, session_factory=session_factory)
    await exam_runner.run_recognition(blank.id, call=Fake(pages={1: [rq("第一题")]}), session_factory=session_factory)
    await rollback_db.refresh(blank)
    await rollback_db.refresh(named)
    assert (named.title, blank.title) == ("我的卷子", "")


async def test_figure_questions_also_get_the_next_page_image(rollback_db, student, session_factory):
    """图形常统一印在题目后面（如 T5 排在下一页顶部）：含图题除所在页外还要带上下一页的图"""
    p = await make_paper(rollback_db, student, 2, status="grading")
    await add_questions(rollback_db, p, [(1, {"has_figure": True, "page_no": 1, "result": None}), (2, {"page_no": 2, "result": None})])
    fake = Fake()
    await exam_runner.run_grading(p.id, call=fake, session_factory=session_factory)
    img_msgs = [m for m in fake.grade_messages if isinstance(m[1]["content"], list)]
    assert img_msgs and [x["type"] for x in img_msgs[0][1]["content"]] == ["image_url", "image_url", "text"]


async def test_figure_on_last_page_gets_only_its_own_image(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 1, status="grading")
    await add_questions(rollback_db, p, [(1, {"has_figure": True, "page_no": 1, "result": None})])
    fake = Fake()
    await exam_runner.run_grading(p.id, call=fake, session_factory=session_factory)
    img_msgs = [m for m in fake.grade_messages if isinstance(m[1]["content"], list)]
    assert [x["type"] for x in img_msgs[0][1]["content"]] == ["image_url", "text"]
