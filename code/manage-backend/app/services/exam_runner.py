"""试卷批改：异步识别与判分的编排（13 号设计书 §4）。

run_recognition / run_grading 在请求结束后由 BackgroundTasks 启动，自己开数据库会话（session_factory 可注入，测试用回滚会话）。
大模型调用（通过 call 注入，测试用假模型）并发执行，但数据库读写一律顺序进行——同一个 AsyncSession 不能被并发使用。
失败不抛出：试卷记下阶段和原因转 failed，学生可重试。同一学生同时处理的试卷最多 2 份，多出的任务保持 queued（release_queue 放行）。
"""
import asyncio
import base64
import time
from datetime import UTC, datetime, timedelta

from loguru import logger
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import llm
from app.core.database import AsyncSessionLocal
from app.models.exam import EgPage, EgPaper, EgQuestion, EgTask
from app.services import (
    exam_grading,
    exam_grading_config,
    exam_paper,
    exam_recognition,
    wrong_files,
)
from app.services.assistant import core as asst_core
from app.services.wrong_external import kp_candidates

MAX_PROCESSING_PER_STUDENT = 2
RECOGNIZE_CONCURRENCY = 3
GRADE_CONCURRENCY = 2
CALL_TIMEOUT = 120
STUCK_MINUTES = 10
GRADE_ATTEMPTS = 2           # 一批判分最多试 2 次（失败重试 1 次）
GRADE_MAX_TOKENS = 6000
TEMP_SEQ = 100000            # 重试 / 补传时新题先用大序号，随后整体重新编号


# ── 纯函数 ──
def fail_reason_of(e: BaseException) -> tuple[str, str]:
    """异常 → (失败原因分类, 说明)。分类取值见 05 §11.y：image_unclear / no_question / timeout / ai_error / other"""
    status = getattr(getattr(e, "response", None), "status_code", None)
    if isinstance(e, asyncio.TimeoutError):
        return "timeout", "处理超时"
    if status in (400, 415, 422):
        return "ai_error", "当前 AI 模型可能不支持识别图片：请联系管理员配置支持视觉的模型"
    if isinstance(e, ValueError):
        return "image_unclear", f"没有识别出有效内容：{e}"[:200]
    if "LLM_API_KEY" in str(e):
        return "ai_error", "AI 服务未配置"
    return "ai_error", f"AI 服务异常：{type(e).__name__}"[:200]


def contiguous_runs(page_nos: list[int]) -> list[list[int]]:
    """把页码按「连续」切成若干段：跨页合并只发生在相邻页之间，中间隔着失败 / 已识别的页就不能合并"""
    runs: list[list[int]] = []
    for n in sorted(page_nos):
        if runs and n == runs[-1][-1] + 1:
            runs[-1].append(n)
        else:
            runs.append([n])
    return runs


def _page_data_url(path: str | None) -> str | None:
    key = wrong_files.normalize_key(path)
    f = wrong_files.file_path(key) if key else None
    if not f:
        return None
    try:
        raw = f.read_bytes()
    except OSError:
        return None
    kind = asst_core.sniff_image_type(raw)
    return f"data:{kind[0]};base64,{base64.b64encode(raw).decode()}" if kind else None


# ── 数据库小工具 ──
async def _latest_task(db: AsyncSession, paper_id: str, stage: str) -> EgTask | None:
    q = select(EgTask).where(EgTask.paper_id == paper_id, EgTask.stage == stage).order_by(EgTask.id.desc()).limit(1)
    return (await db.execute(q)).scalar_one_or_none()


async def _names(db: AsyncSession, paper: EgPaper) -> tuple[str, str]:
    row = (await db.execute(text("SELECT s.name subject, g.name grade FROM subjects s LEFT JOIN grades g ON g.subject_id = s.id AND g.code = :g WHERE s.id = :sid"),
                            {"g": paper.grade_code, "sid": paper.subject_id})).mappings().first()
    return (row["subject"], row["grade"] or "") if row else ("", "")


def _fail(paper: EgPaper, task: EgTask, stage: str, reason: str, detail: str) -> None:
    paper.status, paper.fail_stage, paper.fail_reason, paper.fail_detail = "failed", stage, reason, detail[:200]
    task.status, task.fail_reason, task.fail_detail = "failed", reason, detail[:200]


def _finish_task(task: EgTask, started: float, usage: dict, model: str | None) -> None:
    task.model = model or task.model
    task.prompt_tokens, task.completion_tokens = usage["prompt"], usage["completion"]
    task.cost_ms = int((time.monotonic() - started) * 1000)
    task.finished_at = datetime.now(UTC)


def _add_usage(usage: dict, res: dict) -> None:
    u = res.get("usage") or {}
    usage["prompt"] += u.get("prompt_tokens") or 0
    usage["completion"] += u.get("completion_tokens") or 0


async def _kick(db: AsyncSession, student_id: int, call, sf) -> None:
    """一份试卷处理完（成功或失败）后，放行该学生排队中的任务并依次执行"""
    for pid, stage in await release_queue(db, student_id):
        await start(pid, stage, call, sf)


async def start(paper_id: str, stage: str, call=None, session_factory=None) -> None:
    """按阶段启动任务（路由的 BackgroundTasks 和排队放行都用它）"""
    await (run_recognition if stage == "recognize" else run_grading)(paper_id, call=call, session_factory=session_factory)


# ── 识别 ──
async def run_recognition(paper_id: str, call=None, session_factory=None) -> None:
    sf = session_factory or AsyncSessionLocal
    async with sf() as db:
        paper = (await db.execute(select(EgPaper).where(EgPaper.id == paper_id))).scalar_one_or_none()
        if not paper or paper.deleted_at is not None or paper.status != "recognizing":
            return
        task = await _latest_task(db, paper_id, "recognize")
        if task is None:
            task = EgTask(paper_id=paper_id, stage="recognize")
            db.add(task)
        task.status = "running"
        await db.commit()
        started, usage, model = time.monotonic(), {"prompt": 0, "completion": 0}, None
        student_id = paper.student_id
        try:
            cfg = await exam_grading_config.load(db)
            subject, grade = await _names(db, paper)
            pages = (await db.execute(select(EgPage).where(EgPage.paper_id == paper_id, EgPage.recognize_status != "done").order_by(EgPage.page_no))).scalars().all()
            extra = exam_grading_config.recognize_extra(cfg)            # 后台可关闭识别时的长思考（更快更省，是否影响准确率要用真实试卷对比）
            do_call = call or (lambda m: llm.chat_messages(m, vision=True, temperature=0, extra=extra))
            sem = asyncio.Semaphore(RECOGNIZE_CONCURRENCY)

            async def one(pg: EgPage):
                async with sem:
                    try:
                        url = _page_data_url(pg.image_path)
                        if not url:
                            raise ValueError("页图文件找不到了，请重新上传")
                        msgs = exam_recognition.build_messages(subject, grade, pg.page_no, paper.page_count, url)
                        res = await asyncio.wait_for(do_call(msgs), timeout=CALL_TIMEOUT)
                        return pg, exam_recognition.parse_page(res["text"], cfg["attention_threshold"]), res, None
                    except Exception as e:      # noqa: BLE001  单页失败不影响其它页，由下面汇总
                        return pg, None, None, e

            outcomes = await asyncio.gather(*(one(pg) for pg in pages))
            parsed: dict[int, dict] = {}
            errors: list[Exception] = []
            for pg, page, res, err in outcomes:
                if err is not None:
                    pg.recognize_status = "failed"
                    errors.append(err)
                    continue
                pg.recognize_status = "done"
                parsed[pg.page_no] = page
                _add_usage(usage, res)
                model = res.get("model") or model
            existing = (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper_id))).scalars().all()
            new: list[dict] = []
            for run in contiguous_runs(list(parsed)):
                for q in exam_recognition.merge_pages([parsed[n] for n in run]):
                    new.append({**q, "page_no": run[q["page_no"] - 1]})            # merge_pages 按传入顺序编页码，这里换回真实页码
            new, truncated = exam_recognition.cap_questions(new, max(0, cfg["max_questions"] - len(existing)))
            for i, q in enumerate(new, start=1):
                db.add(EgQuestion(paper_id=paper_id, **{**q, "seq_no": TEMP_SEQ + i}))
            await db.flush()
            allq = (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper_id))).scalars().all()
            for i, q in enumerate(sorted(allq, key=lambda x: (x.page_no or 0, x.seq_no)), start=1):
                q.seq_no = i
            paper.question_count = len(allq)
            if errors:
                _fail(paper, task, "recognize", *fail_reason_of(errors[0]))
            elif not allq:
                _fail(paper, task, "recognize", "no_question", "未识别到题目，请确认拍的是已作答的试卷并重新拍摄")
            else:
                paper.status, paper.fail_stage, paper.fail_reason, paper.fail_detail = "to_check", None, None, None
                paper.recognized_at = datetime.now(UTC)
                task.status = "done"
                if truncated:
                    logger.info("试卷 {} 题目超过上限 {}，已截断", paper_id, cfg["max_questions"])
        except Exception as e:      # noqa: BLE001
            logger.warning("试卷识别失败 paper={} err={!r}", paper_id, e)
            _fail(paper, task, "recognize", *fail_reason_of(e))
        _finish_task(task, started, usage, model)
        await db.commit()
        await _kick(db, student_id, call, sf)
        await db.commit()


# ── 判分 ──
async def run_grading(paper_id: str, call=None, session_factory=None) -> None:
    sf = session_factory or AsyncSessionLocal
    async with sf() as db:
        paper = (await db.execute(select(EgPaper).where(EgPaper.id == paper_id))).scalar_one_or_none()
        if not paper or paper.deleted_at is not None or paper.status != "grading":
            return
        task = await _latest_task(db, paper_id, "grade")
        if task is None:
            task = EgTask(paper_id=paper_id, stage="grade")
            db.add(task)
        task.status = "running"
        await db.commit()
        started, usage, model = time.monotonic(), {"prompt": 0, "completion": 0}, None
        student_id = paper.student_id
        try:
            cfg = await exam_grading_config.load(db)
            subject, grade = await _names(db, paper)
            kps = await kp_candidates(db, paper.subject_id, paper.grade_code)
            questions = (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper_id).order_by(EgQuestion.seq_no))).scalars().all()
            todo = [q for q in questions if q.result_source != "student"]          # 学生改判过的题（保留改判）不动
            settled: dict[int, dict] = {}
            need_model: list[dict] = []
            for q in todo:
                view = {"seq_no": q.seq_no, "question_type": q.question_type, "stem_text": q.stem_text, "student_answer": q.student_answer,
                        "is_blank": q.is_blank, "has_figure": q.has_figure}
                pre = exam_grading.presettle(view)
                if pre:
                    settled[q.seq_no] = pre
                else:
                    need_model.append(view)
            do_call = call or (lambda m: llm.chat_messages(m, temperature=0, max_tokens=GRADE_MAX_TOKENS))
            sem = asyncio.Semaphore(GRADE_CONCURRENCY)
            models: list[str] = []

            async def one(batch: list[dict]) -> None:
                async with sem:
                    last: Exception | None = None
                    for _ in range(GRADE_ATTEMPTS):
                        try:
                            res = await asyncio.wait_for(do_call(exam_grading.build_messages(subject, grade, batch, kps)), timeout=CALL_TIMEOUT)
                            out = exam_grading.parse_batch(res["text"], batch, kps, cfg["attention_threshold"])
                            _add_usage(usage, res)
                            if res.get("model"):
                                models.append(res["model"])
                            settled.update(out)
                            return
                        except Exception as e:      # noqa: BLE001
                            last = e
                    logger.warning("试卷判分一批失败 paper={} seq={}~{} err={!r}", paper_id, batch[0]["seq_no"], batch[-1]["seq_no"], last)
                    settled.update({b["seq_no"]: exam_grading.failed_batch_result() for b in batch})

            await asyncio.gather(*(one(b) for b in exam_grading.batches(need_model)))
            model = models[0] if models else None
            for q in todo:
                s = settled[q.seq_no]
                q.result, q.ai_result, q.result_source = s["result"], s["ai_result"], s["result_source"]
                q.wrong_reason, q.reference_answer, q.analysis, q.judge_confidence = s["wrong_reason"], s["reference_answer"], s["analysis"], s["judge_confidence"]
                q.knowledge_point_ids, q.unmapped_kps = s["knowledge_point_ids"], s["unmapped_kps"]
            await db.flush()
            await exam_paper.recompute_summary(db, paper)
            paper.status, paper.fail_stage, paper.fail_reason, paper.fail_detail = "graded", None, None, None
            paper.graded_at = datetime.now(UTC)
            task.status = "done"
        except Exception as e:      # noqa: BLE001
            logger.warning("试卷判分失败 paper={} err={!r}", paper_id, e)
            _fail(paper, task, "grade", *fail_reason_of(e))
        _finish_task(task, started, usage, model)
        await db.commit()
        await _kick(db, student_id, call, sf)
        await db.commit()


# ── 排队与超时恢复 ──
async def release_queue(db: AsyncSession, student_id: int) -> list[tuple[str, str]]:
    """该学生正在跑的任务不足 2 个时，把最早排队的任务置为 running 并返回 [(paper_id, stage)]，由调用方启动"""
    running = (await db.execute(text("""SELECT count(*) FROM eg_tasks t JOIN eg_papers p ON p.id = t.paper_id
                                        WHERE p.student_id = :s AND p.deleted_at IS NULL AND t.status = 'running'"""), {"s": student_id})).scalar_one()
    slots = MAX_PROCESSING_PER_STUDENT - running
    if slots <= 0:
        return []
    rows = (await db.execute(text("""SELECT t.id, t.paper_id::text paper_id, t.stage FROM eg_tasks t JOIN eg_papers p ON p.id = t.paper_id
                                     WHERE p.student_id = :s AND p.deleted_at IS NULL AND t.status = 'queued'
                                     ORDER BY t.created_at, t.id LIMIT :n FOR UPDATE OF t SKIP LOCKED"""), {"s": student_id, "n": slots})).mappings().all()
    if not rows:
        return []
    await db.execute(text("UPDATE eg_tasks SET status = 'running' WHERE id = ANY(CAST(:ids AS bigint[]))"), {"ids": [r["id"] for r in rows]})
    await db.flush()
    return [(r["paper_id"], r["stage"]) for r in rows]


async def sweep_stuck(session_factory=None, now: datetime | None = None, call=None) -> int:
    """处理中超过 10 分钟的试卷（服务重启、任务中断）置为失败，学生可重试；排队中的不算。返回置失败的份数"""
    sf = session_factory or AsyncSessionLocal
    cutoff = (now or datetime.now(UTC)) - timedelta(minutes=STUCK_MINUTES)
    async with sf() as db:
        rows = (await db.execute(text("""
            UPDATE eg_papers p SET status = 'failed', fail_stage = CASE WHEN p.status = 'recognizing' THEN 'recognize' ELSE 'grade' END,
                   fail_reason = 'timeout', fail_detail = '处理超时', updated_at = now()
            WHERE p.status IN ('recognizing', 'grading') AND p.deleted_at IS NULL AND p.updated_at < :cutoff
              AND NOT EXISTS (SELECT 1 FROM eg_tasks t WHERE t.paper_id = p.id AND t.status = 'queued')
            RETURNING p.id::text id, p.student_id"""), {"cutoff": cutoff})).mappings().all()
        if not rows:
            return 0
        await db.execute(text("UPDATE eg_tasks SET status = 'failed', fail_reason = 'timeout', fail_detail = '处理超时', finished_at = now() WHERE paper_id = ANY(CAST(:ids AS uuid[])) AND status = 'running'"),
                         {"ids": [r["id"] for r in rows]})
        await db.commit()
        for sid in {r["student_id"] for r in rows}:
            await _kick(db, sid, call, sf)
        await db.commit()
        logger.warning("试卷批改超时恢复：{} 份置为失败", len(rows))
        return len(rows)
