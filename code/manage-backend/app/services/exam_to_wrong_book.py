"""试卷批改：试卷里的错题加入错题本（06 §6.6.7，13 号设计书 §8）。

适配层：不改错题本的确认入本逻辑，而是新建一条 wb_external_items（source_type='exam'、待确认），
立即调用 wrong_external.confirm 生成错题记录——复习、错因、掌握度、举一反三全部沿用错题本。
错因用「不确定，让 AI 判断」（unsure）：入本时不调用 AI，错因先为空，之后由错题本的机制补判。
一次性复制：入本后试卷与错题本互不回写。批量入本逐题一个保存点，单题失败不影响其它题。
"""
import uuid
from datetime import UTC, datetime

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.exam import EgPage, EgPaper, EgQuestion
from app.models.student import Student, WbExternalItem
from app.services import exam_grading, exam_paper, wrong_external

STEPS_MAX = 12
SOURCE_NOTE_MAX = 100
BATCH_FAIL_REASON = "错题本暂时无法写入，请稍后重试"


def to_ai_solution(reference_answer: str | None, analysis: str | None, wrong_reason: str | None) -> dict | None:
    """试卷题的参考答案 / 解析 → 错题详情页用的 ai_solution 结构（answer / steps / pitfalls / diagnosis / power_view）。没有解析返回 None"""
    steps = [ln.strip() for ln in (analysis or "").splitlines() if ln.strip()][:STEPS_MAX]
    if not steps:
        return None
    return {"answer": reference_answer, "steps": steps, "pitfalls": [], "diagnosis": wrong_reason or None, "power_view": None}


async def _paper_graded(db: AsyncSession, paper_id: str, student_id: int) -> EgPaper:
    paper = await exam_paper.owned_paper(db, paper_id, student_id, for_update=True)
    if paper.status != "graded":
        raise AppException(f"当前状态不能执行此操作（当前：{paper.status}）", 409, "EXAM-004")
    return paper


async def _page_paths(db: AsyncSession, paper: EgPaper) -> dict[int, str]:
    rows = (await db.execute(select(EgPage).where(EgPage.paper_id == paper.id).order_by(EgPage.page_no))).scalars().all()
    return {g.page_no: g.image_path for g in rows}


async def _insert(db: AsyncSession, student: Student, paper: EgPaper, q: EgQuestion, pages: dict[int, str]) -> str:
    """校验 + 建外部题 + 确认入本 + 回写；调用方负责保存点和异常处理。返回错题记录 ID"""
    if not exam_grading.is_wrong_book_eligible(q.result):
        raise AppException("答对的题不需要加入错题本；无法判定的题请先自评", 400, "EXAM-007")
    if q.id in await exam_paper.in_book_map(db, [q.id]):
        raise AppException("这道题已在错题本里", 409, "EXAM-006")
    now = datetime.now(UTC)
    # 该题所在页的原图；页码缺失时用第一页（图片文件按页共用，不复制）
    image = pages.get(q.page_no or 1) or (pages[min(pages)] if pages else None)
    item = WbExternalItem(
        id=str(uuid.uuid4()), student_id=student.id, subject_id=paper.subject_id, grade_code=paper.grade_code, source_type="exam",
        source_note=paper.title[:SOURCE_NOTE_MAX], stem_text=q.stem_text, image_path=image, student_answer=q.student_answer,
        question_type=q.question_type, knowledge_point_ids=list(q.knowledge_point_ids or []), unmapped_kps=list(q.unmapped_kps or []),
        answer_text=q.reference_answer, solution=q.analysis, ai_solution=to_ai_solution(q.reference_answer, q.analysis, q.wrong_reason),
        error_cause_mode="unsure", confidence=q.judge_confidence, needs_attention=False, status="to_confirm",
        created_by=student.id, created_by_role="STUDENT", eg_question_id=q.id, created_at=now, updated_at=now,
        has_figure=bool(q.has_figure), figure_status="ok" if q.figure_status == "ok" else "none",      # 试卷里已重画好的题图直接带过来（共用同一个文件，不复制）
        figure_path=q.figure_path if q.figure_status == "ok" else None, figure_kind=q.figure_kind if q.figure_status == "ok" else None, figure_score=q.figure_score if q.figure_status == "ok" else None)
    db.add(item)
    await db.flush()
    rec = await wrong_external.confirm(db, item.id, student.id)
    q.wrong_record_id = rec.id
    await db.flush()
    return rec.id


async def add_one(db: AsyncSession, student: Student, paper_id: str, qid: str) -> str:
    paper = await _paper_graded(db, paper_id, student.id)
    q = await _find_question(db, paper, qid)
    if q is None:
        raise AppException("找不到这道题", 404, "EXAM-009")
    return await _insert(db, student, paper, q, await _page_paths(db, paper))


async def _find_question(db: AsyncSession, paper: EgPaper, qid: str) -> EgQuestion | None:
    try:
        uuid.UUID(str(qid))
    except ValueError:
        return None
    return (await db.execute(select(EgQuestion).where(EgQuestion.id == str(qid), EgQuestion.paper_id == paper.id).with_for_update())).scalar_one_or_none()


async def add_many(db: AsyncSession, student: Student, paper_id: str, question_ids: list[str] | None) -> dict:
    """批量入本。question_ids 缺省 = 全部「可入本且未入本」的题；传入则只处理这些题。
    返回 {added, skipped（已在错题本里）, failed: [{question_id, reason}]}，部分失败不回滚已成功的题"""
    paper = await _paper_graded(db, paper_id, student.id)
    pages = await _page_paths(db, paper)
    all_q = (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper.id).order_by(EgQuestion.seq_no))).scalars().all()
    if question_ids is None:
        booked = await exam_paper.in_book_map(db, [q.id for q in all_q])
        targets = [q.id for q in all_q if exam_grading.is_wrong_book_eligible(q.result) and q.id not in booked]
    else:
        targets = list(dict.fromkeys(str(i) for i in question_ids))
    by_id = {q.id: q for q in all_q}
    added, skipped, failed = 0, 0, []
    for qid in targets:
        q = by_id.get(qid)
        if q is None:
            failed.append({"question_id": qid, "reason": "找不到这道题"})
            continue
        try:
            async with db.begin_nested():
                await _insert(db, student, paper, q, pages)
            added += 1
        except AppException as e:
            if e.code == "EXAM-006":
                skipped += 1
            else:
                failed.append({"question_id": qid, "reason": e.msg})
        except Exception as e:      # noqa: BLE001  单题失败不影响其它题：保存点已回滚，没有半成品
            logger.warning("试卷题入错题本失败 paper={} question={} err={!r}", paper.id, qid, e)
            failed.append({"question_id": qid, "reason": BATCH_FAIL_REASON})
    return {"added": added, "skipped": skipped, "failed": failed}
