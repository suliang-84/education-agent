"""试卷批改：校对、确认、重新批改、重试、改判、AI 重判（06 §6.6.4 ~ §6.6.6，13 号设计书 §7）。

状态规则：校对（改 / 增 / 删题、补传页）和确认只在 to_check；改判、重判、重新批改只在 graded；重试只在 failed。
判分完成后不允许再改题干和作答——发现识别有误只能改判、带说明重判，或删除试卷重传。
写操作只 flush，由路由 commit；这里不启动后台任务（路由在 commit 后调用 exam_runner.release_queue + start）。
"""
import asyncio
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.exam import EgPage, EgPaper, EgQuestion, EgTask
from app.models.student import Student
from app.services import (
    exam_grading,
    exam_grading_config,
    exam_paper,
    exam_recognition,
    exam_runner,
)
from app.services.wrong_external import kp_candidates

STEM_MAX = ANSWER_MAX = 5000
NOTE_MAX = 200
REJUDGE_TIMEOUT = 30
REJUDGE_FIGURE_TIMEOUT = 90     # 含图题要看图推理，比纯文本慢；每次尝试的超时
OVERRIDE_RESULTS = ("correct", "wrong", "partial")


# ── 纯函数 ──
def _text(v, name: str, limit: int) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError(f"{name}必须是文字")
    v = v.strip()
    if len(v) > limit:
        raise ValueError(f"{name}不能超过 {limit} 字")
    return v or None


def clean_question_patch(body: dict) -> dict:
    """校对修改只认 stem_text / student_answer / question_type / is_blank；作答和「未作答」保持一致：
    写了作答就不是未作答，标了未作答就清掉作答。不合规抛 ValueError"""
    out: dict = {}
    if "stem_text" in body:
        stem = _text(body["stem_text"], "题干", STEM_MAX)
        if not stem:
            raise ValueError("题干不能为空")
        out["stem_text"] = stem
    if "question_type" in body:
        qt = body["question_type"]
        if qt is not None and qt not in exam_recognition.QUESTION_TYPES:
            raise ValueError("题型不正确")
        out["question_type"] = qt
    if "is_blank" in body and not isinstance(body["is_blank"], bool):
        raise ValueError("「未作答」必须是 true / false")
    if "student_answer" in body:
        out["student_answer"] = _text(body["student_answer"], "作答", ANSWER_MAX)
        out["is_blank"] = out["student_answer"] is None
    if body.get("is_blank") is True:
        out["student_answer"], out["is_blank"] = None, True
    elif body.get("is_blank") is False and "is_blank" not in out:
        out["is_blank"] = False
    return out


def _bad(e: ValueError) -> AppException:
    return AppException(str(e))


def _require(paper: EgPaper, *statuses: str) -> None:
    if paper.status not in statuses:
        raise AppException(f"当前状态不能执行此操作（当前：{paper.status}）", 409, "EXAM-004")


# ── 数据库小工具 ──
async def _question(db: AsyncSession, paper: EgPaper, qid: str) -> EgQuestion:
    q = (await db.execute(select(EgQuestion).where(EgQuestion.id == str(qid), EgQuestion.paper_id == paper.id))).scalar_one_or_none() if _is_uuid(qid) else None
    if not q:
        raise AppException("找不到这道题", 404, "EXAM-009")
    return q


def _is_uuid(v) -> bool:
    import uuid
    try:
        uuid.UUID(str(v))
        return True
    except ValueError:
        return False


async def _renumber(db: AsyncSession, paper: EgPaper) -> None:
    qs = (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper.id).order_by(EgQuestion.seq_no, EgQuestion.created_at))).scalars().all()
    for i, q in enumerate(qs, start=1):
        q.seq_no = i
    paper.question_count = len(qs)
    await db.flush()


def _queue(db: AsyncSession, paper: EgPaper, stage: str) -> None:
    db.add(EgTask(paper_id=paper.id, stage=stage, status="queued"))


def _clear_fail(paper: EgPaper) -> None:
    paper.fail_stage = paper.fail_reason = paper.fail_detail = None


# ── 校对（to_check） ──
async def update_question(db: AsyncSession, paper_id: str, student_id: int, qid: str, body: dict) -> EgQuestion:
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "to_check")
    q = await _question(db, paper, qid)
    try:
        patch = clean_question_patch(body or {})
    except ValueError as e:
        raise _bad(e)
    for k, v in patch.items():
        setattr(q, k, v)
    if patch:
        q.needs_check = False          # 学生改过 = 已核对
    await db.flush()
    return q


async def add_question(db: AsyncSession, paper_id: str, student_id: int, body: dict) -> EgQuestion:
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "to_check")
    cfg = await exam_grading_config.load(db)
    try:
        patch = clean_question_patch({"stem_text": (body or {}).get("stem_text"), **{k: v for k, v in (body or {}).items() if k != "stem_text"}})
    except ValueError as e:
        raise _bad(e)
    if not patch.get("stem_text"):
        raise AppException("题干不能为空")
    count = (await db.execute(text("SELECT count(*) FROM eg_questions WHERE paper_id = :p"), {"p": paper.id})).scalar_one()
    if count >= cfg["max_questions"]:
        raise AppException(f"单份试卷最多 {cfg['max_questions']} 道题", 400, "EXAM-002")
    after = body.get("after_seq_no")
    after = count if not isinstance(after, int) or isinstance(after, bool) else min(max(after, 0), count)
    await db.execute(text("UPDATE eg_questions SET seq_no = seq_no + 1 WHERE paper_id = :p AND seq_no > :a"), {"p": paper.id, "a": after})
    page_no = body.get("page_no")
    page_no = page_no if isinstance(page_no, int) and not isinstance(page_no, bool) and 1 <= page_no <= max(1, paper.page_count) else None
    if page_no is None:         # 默认跟着前一题所在页
        page_no = (await db.execute(text("SELECT page_no FROM eg_questions WHERE paper_id = :p AND seq_no = :a"), {"p": paper.id, "a": after})).scalar_one_or_none() or 1
    answer = patch.get("student_answer")
    q = EgQuestion(paper_id=paper.id, seq_no=after + 1, page_no=page_no, stem_text=patch["stem_text"], question_type=patch.get("question_type"),
                   student_answer=answer, is_blank=patch.get("is_blank", answer is None))
    db.add(q)
    await db.flush()
    await _renumber(db, paper)
    return q


async def delete_question(db: AsyncSession, paper_id: str, student_id: int, qid: str) -> None:
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "to_check")
    q = await _question(db, paper, qid)
    await db.delete(q)
    await db.flush()
    await _renumber(db, paper)


async def add_pages(db: AsyncSession, student: Student, paper_id: str, images: list[bytes]) -> EgPaper:
    paper = await exam_paper.owned_paper(db, paper_id, student.id, for_update=True)
    _require(paper, "to_check")
    cfg = await exam_grading_config.load(db)
    room = cfg["max_pages"] - paper.page_count          # 还能补几页
    if room <= 0:
        raise AppException(f"这份试卷已有 {paper.page_count} 页，达到上限 {cfg['max_pages']} 页", 400, "EXAM-002")
    try:
        exts = exam_paper.check_images(images, room, cfg["max_image_mb"])
    except ValueError as e:
        raise AppException(str(e), 400, "EXAM-002")
    written = exam_paper.write_images(images, exts)
    try:
        for i, (key, _) in enumerate(written, start=1):
            db.add(EgPage(paper_id=paper.id, page_no=paper.page_count + i, upload_no=paper.page_count + i, image_path=key))
        paper.page_count += len(written)
        paper.status = "recognizing"
        _clear_fail(paper)
        _queue(db, paper, "recognize")
        await db.flush()
    except Exception:
        for _, t in written:
            t.unlink(missing_ok=True)
        raise
    return paper


# ── 确认 / 重新批改 / 重试 ──
async def confirm(db: AsyncSession, paper_id: str, student_id: int) -> EgPaper:
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "to_check")
    n = (await db.execute(text("SELECT count(*) FROM eg_questions WHERE paper_id = :p"), {"p": paper.id})).scalar_one()
    if n == 0:
        raise AppException("至少需要保留 1 道题才能批改", 400, "EXAM-008")
    paper.status, paper.confirmed_at = "grading", datetime.now(UTC)
    paper.question_count = n
    _clear_fail(paper)
    _queue(db, paper, "grade")
    await db.flush()
    return paper


async def regrade(db: AsyncSession, paper_id: str, student_id: int, keep_overrides: bool = True) -> EgPaper:
    """重新批改：让 AI 重新判一遍。keep_overrides=True 保留学生改判过的题；False 先清掉改判标记（判分时会被覆盖）"""
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "graded")
    if not keep_overrides:
        await db.execute(text("UPDATE eg_questions SET result_source = NULL WHERE paper_id = :p AND result_source = 'student'"), {"p": paper.id})
    # 会被重判的题先清掉旧判定：判分进度按「已有判定的题数」算，不清的话进度条一开始就是 100%
    await db.execute(text("UPDATE eg_questions SET result = NULL, ai_result = NULL WHERE paper_id = :p AND result_source IS DISTINCT FROM 'student'"), {"p": paper.id})
    paper.status = "grading"
    _queue(db, paper, "grade")
    await db.flush()
    return paper


async def retry(db: AsyncSession, paper_id: str, student_id: int) -> EgPaper:
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "failed")
    if paper.fail_stage == "grade":
        paper.status = "grading"
        _queue(db, paper, "grade")
    else:
        n = (await db.execute(text("SELECT count(*) FROM eg_questions WHERE paper_id = :p"), {"p": paper.id})).scalar_one()
        if n == 0:          # 一道题都没识别出来：所有页重新识别（否则「已识别」的页会被跳过）
            await db.execute(text("UPDATE eg_pages SET recognize_status = 'pending' WHERE paper_id = :p"), {"p": paper.id})
        paper.status = "recognizing"
        _queue(db, paper, "recognize")
    _clear_fail(paper)
    await db.flush()
    return paper


async def retry_pages(db: AsyncSession, paper_id: str, student_id: int, page_nos: list[int] | None = None) -> EgPaper:
    """待校对时，把识别失败的页重新识别（page_nos 缺省 = 全部失败的页）；其它页和已有题目不动"""
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "to_check", "graded")          # 识别完会自动批改，所以失败页多半是在已批改（或批改中）之后才重试
    q = select(EgPage).where(EgPage.paper_id == paper.id, EgPage.recognize_status == "failed")
    if page_nos:
        q = q.where(EgPage.page_no.in_(page_nos))
    pages = (await db.execute(q)).scalars().all()
    if not pages:
        raise AppException("没有识别失败的页")
    for pg in pages:
        pg.recognize_status, pg.fail_reason, pg.fail_detail = "pending", None, None
    paper.status = "recognizing"
    _clear_fail(paper)
    _queue(db, paper, "recognize")
    await db.flush()
    return paper


# ── 改判 / 重判（graded） ──
async def _payload(db: AsyncSession, paper: EgPaper, qid: str, warning: str | None = None) -> dict:
    detail = await exam_paper.paper_detail(db, paper)
    return {"question": next(q for q in detail["questions"] if q["id"] == qid), "summary": detail["summary"], "warning": warning}


payload = _payload          # 路由返回校对修改后的题目 + 汇总时用


async def override(db: AsyncSession, paper_id: str, student_id: int, qid: str, result: str) -> dict:
    """学生改判 / 对「无法判定」的题自评：以学生为准，AI 原判定保留"""
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "graded")
    q = await _question(db, paper, qid)
    if result not in OVERRIDE_RESULTS:
        raise AppException("判定只能是正确、错误或部分对")
    if result == "partial" and q.question_type in exam_grading.OBJECTIVE_TYPES:
        raise AppException("选择题、判断题、填空题只能判对或错", 400, "EXAM-012")
    q.result, q.result_source = result, "student"
    await db.flush()
    await exam_paper.recompute_summary(db, paper)
    warning = None
    if result == "correct" and q.id in await exam_paper.in_book_map(db, [q.id]):
        warning = "这道题已在错题本里，如不需要可在错题本中移出"
    return await _payload(db, paper, q.id, warning)


async def _ai_judge(db: AsyncSession, paper: EgPaper, q: EgQuestion, cfg: dict, view: dict, call=None) -> dict:
    """单题同步判分（rejudge / correct 共用）：含图题连同页图交视觉模型；失败不改任何数据，抛 EXAM-011"""
    figure_url = None
    if q.has_figure:                  # 含图题：后台开着「带图判题」才能判，并且要读得到这一页的图
        if not cfg.get("figure_grading", True):
            raise AppException("含图形的题需要后台开启「带图判题」才能 AI 重判，请手动改判")
        files = {g.page_no: g.image_path for g in (await db.execute(select(EgPage).where(EgPage.paper_id == paper.id))).scalars().all()}
        figure_url = exam_runner.figure_page_urls(files, q.page_no or 1) or None        # 题目所在页 + 下一页（图形常印在后面）
        if not figure_url:
            raise AppException("这一页的图片找不到了，无法 AI 重判，请手动改判")
    subject, grade = (await db.execute(text("SELECT s.name, COALESCE(g.name, '') FROM subjects s LEFT JOIN grades g ON g.subject_id = s.id AND g.code = :g WHERE s.id = :sid"),
                                       {"g": paper.grade_code, "sid": paper.subject_id})).one()
    kps = await kp_candidates(db, paper.subject_id, paper.grade_code)
    figure = figure_url is not None
    do_call = exam_runner.make_call("grade_figure" if figure else "grade", cfg, call)
    msgs = exam_grading.build_figure_messages(subject, grade, [view], kps, figure_url) if figure else exam_grading.build_messages(subject, grade, [view], kps)
    min_conf = max(cfg["attention_threshold"], exam_runner.FIGURE_MIN_CONFIDENCE) if figure else cfg["attention_threshold"]
    for attempt in range(2):          # 格式异常 / 被截断时关掉长思考再试一次（推理模型思考吃光预算）；超时、网络错误不重试
        try:
            res = await asyncio.wait_for(do_call(msgs, attempt), timeout=REJUDGE_FIGURE_TIMEOUT if figure else REJUDGE_TIMEOUT)
            return exam_grading.parse_batch(res["text"], [view], kps, min_conf)[q.seq_no]
        except ValueError:
            continue
        except Exception:      # noqa: BLE001
            break
    raise AppException("AI 暂时没判出来，稍后再试", 502, "EXAM-011")


def _apply_judge(q: EgQuestion, s: dict) -> None:
    q.ai_result, q.reference_answer, q.analysis, q.wrong_reason = s["ai_result"], s["reference_answer"], s["analysis"], s["wrong_reason"]
    q.judge_confidence, q.knowledge_point_ids, q.unmapped_kps = s["judge_confidence"], s["knowledge_point_ids"], s["unmapped_kps"]


async def rejudge(db: AsyncSession, paper_id: str, student_id: int, qid: str, student_note: str, call=None) -> dict:
    """带学生的补充说明请 AI 重判一次（同步，单题）。学生已手动改判的题只更新 AI 的判定，学生的选择保持不变"""
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "graded")
    q = await _question(db, paper, qid)
    try:
        note = _text(student_note, "补充说明", NOTE_MAX)
    except ValueError as e:
        raise _bad(e)
    if not note:
        raise AppException("请先写下你的补充说明", 400, "EXAM-010")
    cfg = await exam_grading_config.load(db)
    if (q.rejudge_count or 0) >= cfg["rejudge_limit"]:
        raise AppException("这道题的 AI 重判次数已用完，可以手动改判", 429, "EXAM-005")
    if q.is_blank:
        raise AppException("未作答的题无法 AI 重判，请手动改判")
    view = {"seq_no": q.seq_no, "question_type": q.question_type, "stem_text": q.stem_text,
            "student_answer": f"{q.student_answer or ''}\n（学生补充说明：{note}）"}
    s = await _ai_judge(db, paper, q, cfg, view, call)
    q.rejudge_count, q.student_note = (q.rejudge_count or 0) + 1, note
    _apply_judge(q, s)
    if q.result_source != "student":
        q.result, q.result_source = s["result"], "ai"
    await db.flush()
    await exam_paper.recompute_summary(db, paper)
    return await _payload(db, paper, q.id)


async def correct(db: AsyncSession, paper_id: str, student_id: int, qid: str, body: dict, call=None) -> dict:
    """修正识别内容（仅已批改）：学生改题干 / 作答 / 题型后，AI 按改后的内容重判这一题。
    学生之前的改判作废（内容变了，旧判断不再适用）；AI 没判出来则什么都不改；计入重判次数"""
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    _require(paper, "graded")
    q = await _question(db, paper, qid)
    try:
        patch = clean_question_patch(body or {})
    except ValueError as e:
        raise _bad(e)
    if not patch:
        raise AppException("没有要修改的内容")
    cfg = await exam_grading_config.load(db)
    if (q.rejudge_count or 0) >= cfg["rejudge_limit"]:
        raise AppException("这道题的 AI 重判次数已用完，可以手动改判", 429, "EXAM-005")
    new = {k: patch.get(k, getattr(q, k)) for k in ("stem_text", "student_answer", "question_type", "is_blank")}
    s = None
    if not new["is_blank"]:
        view = {"seq_no": q.seq_no, "question_type": new["question_type"], "stem_text": new["stem_text"], "student_answer": new["student_answer"] or ""}
        s = await _ai_judge(db, paper, q, cfg, view, call)
    for k, v in patch.items():
        setattr(q, k, v)
    q.needs_check = False
    q.rejudge_count = (q.rejudge_count or 0) + 1
    if s is None:                     # 改成「未作答」：不调 AI，直接判未作答
        q.ai_result = q.result = "blank"
        q.result_source = "ai"
    else:
        _apply_judge(q, s)
        q.result, q.result_source = s["result"], "ai"
    await db.flush()
    await exam_paper.recompute_summary(db, paper)
    warning = None
    if q.id in await exam_paper.in_book_map(db, [q.id]):
        warning = "这道题已在错题本里，错题本中的内容不会随之更新，如有需要请移出后重新加入"
    return await _payload(db, paper, q.id, warning)
