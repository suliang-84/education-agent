"""试卷批改：试卷的创建、列表、详情、改名、删除与汇总（06 §6.6，13 号设计书 §5、§7）。

写操作只 flush，由路由 commit。纯函数（check_images / default_title / order_sql / question_view）可单测，其余读写数据库。
错误一律 AppException(msg, http_status, code="EXAM-0xx")，文案与 06 §6.6.9 一致。
"""
import math
import uuid
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.exam import EgPage, EgPaper, EgQuestion, EgTask
from app.models.student import Student
from app.services import exam_grading, exam_grading_config, wrong_files
from app.services.assistant import core as asst_core

BJ = timezone(timedelta(hours=8))
TITLE_MAX = 100
SORTS = {
    "created_desc": "p.created_at DESC",
    "accuracy_asc": "p.accuracy ASC NULLS LAST, p.created_at DESC",
    "accuracy_desc": "p.accuracy DESC NULLS LAST, p.created_at DESC",
}


# ── 纯函数 ──
def _limit_msg(max_pages: int, max_mb: int) -> str:
    return f"最多上传 {max_pages} 张图片，单张不超过 {max_mb}MB"


def check_images(images: list[bytes], max_pages: int, max_mb: int) -> list[str]:
    """按文件头校验每张图（不信任客户端声明的类型），返回扩展名列表；不合规抛 ValueError"""
    if not images:
        raise ValueError("请至少上传 1 张图片")
    if len(images) > max_pages:
        raise ValueError(_limit_msg(max_pages, max_mb))
    exts = []
    for raw in images:
        if len(raw) > max_mb * 1024 * 1024:
            raise ValueError(_limit_msg(max_pages, max_mb))
        kind = asst_core.sniff_image_type(raw)
        if not kind:
            raise ValueError("仅支持 JPG / PNG / WEBP 图片")
        exts.append(kind[1])
    return exts


def order_sql(sort: str | None) -> str:
    return SORTS.get(sort or "", SORTS["created_desc"])


def clean_title(title: str | None) -> str:
    t = (title or "").strip()
    if not t:
        raise AppException("请填写试卷名称")
    if len(t) > TITLE_MAX:
        raise AppException(f"试卷名称不能超过 {TITLE_MAX} 字")
    return t


def question_view(q: EgQuestion, *, graded: bool, kp_names: dict[int, str], record_id: str | None, rejudge_limit: int, figure_url: str | None = None) -> dict:
    """一道题给前端的样子；没批改完（校对中 / 判分中）不返回判定相关字段"""
    eligible = graded and exam_grading.is_wrong_book_eligible(q.result)
    return {
        "id": q.id, "seq_no": q.seq_no, "paper_no": q.paper_no, "page_no": q.page_no, "section_title": q.section_title, "question_type": q.question_type,
        "stem_text": q.stem_text, "student_answer": q.student_answer, "is_blank": q.is_blank, "has_figure": q.has_figure,
        "figure": {"status": q.figure_status or "none", "url": figure_url, "kind": q.figure_kind} if q.has_figure else None,       # 重画的题图（仅示意，判分仍用原图）
        "needs_check": q.needs_check,
        "knowledge_points": [{"id": k, "name": kp_names[k]} for k in (q.knowledge_point_ids or []) if k in kp_names] if graded else [],
        "unmapped_knowledge_points": (q.unmapped_kps or []) if graded else [],
        "result": q.result if graded else None, "ai_result": q.ai_result if graded else None,
        "result_source": q.result_source if graded else None,
        "judge_confidence": float(q.judge_confidence) if graded and q.judge_confidence is not None else None,
        "reference_answer": q.reference_answer if graded else None, "analysis": q.analysis if graded else None,
        "wrong_reason": q.wrong_reason if graded else None,
        "rejudge_left": max(0, rejudge_limit - (q.rejudge_count or 0)) if graded else None,
        "can_add_to_wrong_book": bool(eligible and record_id is None),
        "in_wrong_book": {"record_id": record_id} if record_id else None,
    }


# ── 数据库 ──
async def _subject(db: AsyncSession, code: str) -> dict:
    r = (await db.execute(text("SELECT id, name, code FROM subjects WHERE code = :c"), {"c": code})).mappings().first()
    if not r:
        raise AppException("学科不存在")
    return dict(r)


async def owned_paper(db: AsyncSession, paper_id: str, student_id: int, for_update: bool = False) -> EgPaper:
    """取试卷并校验归属；不是本人的 / 已删除的 / ID 格式不对的，一律当不存在（不暴露试卷是否存在）"""
    try:
        uuid.UUID(str(paper_id))
    except ValueError:
        raise AppException("找不到这份试卷", 404, "EXAM-009")
    q = select(EgPaper).where(EgPaper.id == str(paper_id), EgPaper.student_id == student_id, EgPaper.deleted_at.is_(None))
    paper = (await db.execute(q.with_for_update() if for_update else q)).scalar_one_or_none()
    if not paper:
        raise AppException("找不到这份试卷", 404, "EXAM-009")
    return paper


async def create_paper(db: AsyncSession, student: Student, subject_code: str, title: str | None, grade_code: str | None,
                       images: list[bytes]) -> EgPaper:
    cfg = await exam_grading_config.load(db)
    if not cfg["enabled"]:
        raise AppException("试卷批改功能暂未开放", 403, "EXAM-001")
    sub = await _subject(db, subject_code)
    try:
        exts = check_images(images, cfg["max_pages"], cfg["max_image_mb"])
    except ValueError as e:
        raise AppException(str(e), 400, "EXAM-002")
    today = datetime.now(BJ).date()
    used = (await db.execute(text("SELECT count(*) FROM eg_papers WHERE student_id = :s AND (created_at AT TIME ZONE 'Asia/Shanghai')::date = :d"),
                             {"s": student.id, "d": today})).scalar_one()       # 含已删除的，防止删了再传绕过限额
    if used >= cfg["daily_upload_limit"]:
        raise AppException(f"今日上传已达 {cfg['daily_upload_limit']} 份上限，请明天再试", 429, "EXAM-003")
    name = (title or "").strip()
    if len(name) > TITLE_MAX:
        raise AppException(f"试卷名称不能超过 {TITLE_MAX} 字")
    paper = EgPaper(id=str(uuid.uuid4()), student_id=student.id, title=name, subject_id=sub["id"],
                    grade_code=(grade_code or student.grade or None), status="recognizing", page_count=len(images))
    written: list = []
    try:
        written = write_images(images, exts)
        db.add(paper)
        await db.flush()
        for no, (key, _) in enumerate(written, start=1):
            db.add(EgPage(paper_id=paper.id, page_no=no, upload_no=no, image_path=key))
        db.add(EgTask(paper_id=paper.id, stage="recognize", status="queued"))
        await db.flush()
    except Exception:
        for _, target in written:            # 落库失败不留孤儿文件
            target.unlink(missing_ok=True)
        raise
    return paper


def write_images(images: list[bytes], exts: list[str]) -> list[tuple[str, Path]]:
    """页图写进私有目录 exam_grading/，返回 [(相对 key, 磁盘路径)]；中途出错时已写的文件由调用方清理"""
    written: list[tuple[str, Path]] = []
    try:
        for raw, ext in zip(images, exts):
            key = wrong_files.new_name(ext, wrong_files.EXAM_DIR)
            target = wrong_files.PRIVATE_ROOT / key
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            written.append((key, target))
    except Exception:
        for _, t in written:
            t.unlink(missing_ok=True)
        raise
    return written


def _filters(student_id: int, subject_code, status, date_from: date | None, date_to: date | None, keyword) -> tuple[str, dict]:
    where, p = ["p.student_id = :sid", "p.deleted_at IS NULL"], {"sid": student_id}
    if subject_code:
        where.append("s.code = :sc")
        p["sc"] = subject_code
    sts = [x.strip() for x in (status or "").split(",") if x.strip()]
    if sts:
        where.append("p.status = ANY(CAST(:sts AS varchar[]))")
        p["sts"] = sts
    if date_from:
        where.append("(p.created_at AT TIME ZONE 'Asia/Shanghai')::date >= :df")
        p["df"] = date_from
    if date_to:
        where.append("(p.created_at AT TIME ZONE 'Asia/Shanghai')::date <= :dt")
        p["dt"] = date_to
    kw = (keyword or "").strip()
    if kw:
        where.append("p.title ILIKE :kw")
        p["kw"] = f"%{kw}%"
    return " AND ".join(where), p


async def list_papers(db: AsyncSession, student_id: int, *, subject_code: str | None = None, status: str | None = None,
                      date_from: date | None = None, date_to: date | None = None, keyword: str | None = None,
                      sort: str = "created_desc", page: int = 1, limit: int = 20) -> dict:
    page, limit = max(1, page), min(50, max(1, limit))
    where, p = _filters(student_id, subject_code, status, date_from, date_to, keyword)
    base = "FROM eg_papers p JOIN subjects s ON s.id = p.subject_id WHERE " + where
    total = (await db.execute(text("SELECT count(*) " + base), p)).scalar_one()
    rows = (await db.execute(text(f"""
        SELECT p.id::text id, p.title, s.code subject_code, s.name subject_name, p.grade_code, p.status, p.fail_stage, p.fail_reason,
               p.page_count, p.question_count, p.correct_count, p.partial_count, p.wrong_count, p.blank_count, p.unjudged_count,
               p.accuracy, p.created_at, p.graded_at,
               EXISTS (SELECT 1 FROM eg_tasks t WHERE t.paper_id = p.id AND t.status = 'queued') AS queued,
               (SELECT count(*) FROM eg_questions q WHERE q.paper_id = p.id AND q.result IN ('wrong', 'partial', 'blank')) AS wrong_total,
               (SELECT count(*) FROM eg_questions q JOIN wrong_answer_records r ON r.id = q.wrong_record_id
                  JOIN wb_external_items x ON x.id = r.external_item_id WHERE q.paper_id = p.id AND x.status = 'confirmed') AS in_book_count
        {base} ORDER BY {order_sql(sort)} LIMIT :lim OFFSET :off"""), {**p, "lim": limit, "off": (page - 1) * limit})).mappings().all()
    out = []
    for r in rows:
        graded = r["status"] == "graded"
        out.append({
            "id": r["id"], "title": r["title"], "subject": {"code": r["subject_code"], "name": r["subject_name"]}, "grade_code": r["grade_code"],
            "status": r["status"], "fail_stage": r["fail_stage"], "fail_reason": r["fail_reason"], "queued": bool(r["queued"]),
            "page_count": r["page_count"], "question_count": r["question_count"],
            "correct_count": r["correct_count"] if graded else None, "partial_count": r["partial_count"] if graded else None,
            "wrong_count": r["wrong_count"] if graded else None, "blank_count": r["blank_count"] if graded else None,
            "unjudged_count": r["unjudged_count"] if graded else None,
            "accuracy": float(r["accuracy"]) if graded and r["accuracy"] is not None else None,
            "wrong_total": r["wrong_total"] if graded else None, "in_book_count": r["in_book_count"] if graded else None,
            "created_at": r["created_at"], "graded_at": r["graded_at"],
        })
    return {"list": out, "total": total, "total_pages": math.ceil(total / limit) if total else 0, "page": page, "limit": limit}


async def paper_detail(db: AsyncSession, paper: EgPaper) -> dict:
    cfg = await exam_grading_config.load(db)
    sub = (await db.execute(text("SELECT code, name FROM subjects WHERE id = :i"), {"i": paper.subject_id})).mappings().first()
    pages = (await db.execute(select(EgPage).where(EgPage.paper_id == paper.id).order_by(EgPage.page_no))).scalars().all()
    questions = (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper.id).order_by(EgQuestion.seq_no))).scalars().all()
    graded = paper.status == "graded"
    per_page: dict[int, int] = {}
    for q in questions:
        per_page[q.page_no or 0] = per_page.get(q.page_no or 0, 0) + 1
    kp_ids = sorted({k for q in questions for k in (q.knowledge_point_ids or [])})
    kp_names = {r[0]: r[1] for r in (await db.execute(text("SELECT id, name FROM knowledge_points WHERE id = ANY(CAST(:ids AS bigint[]))"), {"ids": kp_ids})).all()} if kp_ids else {}
    in_book = await in_book_map(db, [q.id for q in questions])
    now = datetime.now(UTC)
    secret = wrong_files_secret()
    views = [question_view(q, graded=graded, kp_names=kp_names, record_id=in_book.get(q.id), rejudge_limit=cfg["rejudge_limit"],
                           figure_url=wrong_files.signed_url_for(q.figure_path, now, secret) if q.figure_status == "ok" else None) for q in questions]
    wrong_total = sum(1 for q in questions if exam_grading.is_wrong_book_eligible(q.result)) if graded else None
    summary = {
        "question_count": paper.question_count or len(questions),
        "correct_count": paper.correct_count if graded else None, "partial_count": paper.partial_count if graded else None,
        "wrong_count": paper.wrong_count if graded else None, "blank_count": paper.blank_count if graded else None,
        "unjudged_count": paper.unjudged_count if graded else None,
        "accuracy": float(paper.accuracy) if graded and paper.accuracy is not None else None,
        "wrong_total": wrong_total, "in_book_count": len(in_book) if graded else None,
    }
    queued = bool((await db.execute(text("SELECT EXISTS (SELECT 1 FROM eg_tasks WHERE paper_id = :p AND status = 'queued')"), {"p": paper.id})).scalar_one())
    return {
        "id": paper.id, "title": paper.title, "subject": dict(sub) if sub else None, "grade_code": paper.grade_code, "status": paper.status,
        "figure_redraw": bool(cfg.get("figure_redraw", True)),         # 后台是否开着「题图重画」：关闭时没做过的含图题不显示生成入口
        "figure_grading": bool(cfg.get("figure_grading", True)),      # 后台是否开着「带图判题」：前端据此决定含图题要不要显示「AI 重判」
        "fail_stage": paper.fail_stage, "fail_reason": paper.fail_reason, "fail_detail": paper.fail_detail, "queued": queued,
        "progress": {"done": sum(1 for q in questions if q.result is not None), "total": len(questions)},
        "summary": summary,
        "pages": [{"page_no": g.page_no, "image_url": wrong_files.signed_url_for(g.image_path, now, secret), "upload_no": g.upload_no or g.page_no, "recognize_status": g.recognize_status,
                   "fail_reason": g.fail_reason, "fail_detail": g.fail_detail, "question_count": per_page.get(g.page_no, 0)} for g in pages],
        "questions": views,
        "created_at": paper.created_at, "recognized_at": paper.recognized_at, "confirmed_at": paper.confirmed_at, "graded_at": paper.graded_at,
    }


def wrong_files_secret() -> str:
    from app.core.config import get_settings
    return get_settings().JWT_SECRET_KEY


async def in_book_map(db: AsyncSession, question_ids: list[str]) -> dict[str, str]:
    """已入本的题 → 错题记录 ID。被移出错题本（外部题 status = removed）的视为未入本"""
    if not question_ids:
        return {}
    rows = (await db.execute(text("""
        SELECT q.id::text qid, r.id::text rid FROM eg_questions q
        JOIN wrong_answer_records r ON r.id = q.wrong_record_id
        JOIN wb_external_items x ON x.id = r.external_item_id
        WHERE q.id = ANY(CAST(:ids AS uuid[])) AND x.status = 'confirmed'"""), {"ids": question_ids})).all()
    return {r[0]: r[1] for r in rows}


async def rename_paper(db: AsyncSession, paper_id: str, student_id: int, title: str) -> EgPaper:
    paper = await owned_paper(db, paper_id, student_id)
    paper.title = clean_title(title)
    await db.flush()
    return paper


async def delete_papers(db: AsyncSession, student_id: int, ids: list[str]) -> int:
    """软删除：只处理本人未删除的试卷，别人的 / 不存在的 ID 直接忽略；页图和已入本的错题都不动"""
    valid = []
    for i in ids:
        try:
            valid.append(str(uuid.UUID(str(i))))
        except ValueError:
            continue
    if not valid:
        return 0
    res = await db.execute(text("""UPDATE eg_papers SET deleted_at = now(), updated_at = now()
                                   WHERE student_id = :s AND deleted_at IS NULL AND id = ANY(CAST(:ids AS uuid[]))"""), {"s": student_id, "ids": valid})
    # 排队中的任务一并作废（不会再被放行）；已经在跑的任务无法中途打断，跑完后结果留在已删除的试卷上
    await db.execute(text("""UPDATE eg_tasks SET status = 'failed', fail_reason = 'other', fail_detail = '试卷已删除', finished_at = now()
                          WHERE status = 'queued' AND paper_id = ANY(CAST(:ids AS uuid[]))"""), {"ids": valid})
    return res.rowcount or 0


async def recompute_summary(db: AsyncSession, paper: EgPaper) -> None:
    """按题目当前判定重算试卷汇总（判分完成、学生改判、重判、删题后调用，同一事务里）"""
    results = (await db.execute(select(EgQuestion.result).where(EgQuestion.paper_id == paper.id))).scalars().all()
    s = exam_grading.summarize([r for r in results if r])
    paper.question_count = len(results)
    paper.correct_count, paper.partial_count, paper.wrong_count = s["correct_count"], s["partial_count"], s["wrong_count"]
    paper.blank_count, paper.unjudged_count, paper.accuracy = s["blank_count"], s["unjudged_count"], s["accuracy"]
    await db.flush()
