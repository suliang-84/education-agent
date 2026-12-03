"""试卷批改：异步识别与判分的编排（13 号设计书 §4）。

run_recognition / run_grading 在请求结束后由 BackgroundTasks 启动，自己开数据库会话（session_factory 可注入，测试用回滚会话）。
大模型调用（通过 call 注入，测试用假模型）并发执行，但数据库读写一律顺序进行——同一个 AsyncSession 不能被并发使用。
**识别按页独立**：每页单独调用、单独记状态（pending → running → done / failed）和失败原因，识别完立刻落库；某一页失败不影响其它页，
整份试卷只要有题目就进入待校对（失败的页学生可单独重试），只有「所有页都失败」或「一道题都没识别出来」才算整份失败。
失败不抛出：试卷记下阶段和原因，学生可重试。同一学生同时处理的试卷最多 2 份，多出的任务保持 queued（release_queue 放行）。
"""
import asyncio
import base64
import time
from datetime import UTC, datetime, timedelta

from loguru import logger
from sqlalchemy import case, delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import llm
from app.core.database import AsyncSessionLocal
from app.models.exam import EgPage, EgPaper, EgQuestion, EgTask
from app.services import (
    exam_figure,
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
GRADE_CONCURRENCY = 3
CALL_TIMEOUT = 120
STUCK_MINUTES = 10
GRADE_ATTEMPTS = 2           # 一批判分最多试 2 次（失败重试 1 次）
PAGE_ATTEMPTS = 2            # 一页识别最多试 2 次：模型偶尔返回坏格式 / 被截断，重试一次通常就好；超时不重试（避免等太久）
RECOGNIZE_MAX_TOKENS = 16000  # 识别输出上限：推理模型会把一部分花在思考上，8192 对内容多的页不够（真实试卷实测过：思考吃光预算，没输出答案就被截断）
GRADE_MAX_TOKENS = 12000
FIGURE_BATCH_SIZE = 6         # 带图判题：同一页的含图题每批最多 6 题（每批都要发一次页图，批太大思考会吃光输出预算）
FIGURE_MIN_CONFIDENCE = 0.85  # 含图题的判定要求更高的把握度：几何图题同一道题两次运行会翻转（真实卷子：错 0.9 / 对 0.7），低把握的「对」最危险，宁可让学生自评
FIGURE_TIMEOUT = 180         # 含图题要看图推理，比纯文本慢（实测一页最长约 1 分钟）
PAGE_SEQ = 1000              # 每页新题先用「页号 × 1000 + 页内序号」占位，识别结束后整体重新编号


# ── 纯函数 ──
class RecognizeError(Exception):
    """识别一页失败：带失败原因分类（见 05 §11.y）和给学生看的说明"""

    def __init__(self, reason: str, detail: str):
        super().__init__(detail)
        self.reason, self.detail = reason, detail


def fail_reason_of(e: BaseException) -> tuple[str, str]:
    """异常 → (失败原因分类, 说明)。分类取值：image_unclear / no_question / timeout / ai_error / other"""
    if isinstance(e, RecognizeError):
        return e.reason, e.detail
    status = getattr(getattr(e, "response", None), "status_code", None)
    if isinstance(e, asyncio.TimeoutError):
        return "timeout", "处理超时"
    if status in (400, 415, 422):
        return "ai_error", "当前 AI 模型可能不支持识别图片：请联系管理员配置支持视觉的模型"
    if isinstance(e, ValueError):
        return "ai_error", "AI 返回的内容格式异常，请重试"      # 格式错是模型输出问题，不是图片不清楚
    if "LLM_API_KEY" in str(e):
        return "ai_error", "AI 服务未配置"
    return "ai_error", f"AI 服务异常：{type(e).__name__}"[:200]


def call_params(stage: str, attempt: int, cfg: dict) -> dict:
    """大模型调用参数：输出上限 + 是否关闭长思考。第一次按配置（识别默认开长思考，真实照片实测更准）；
    失败（格式异常 / 被截断）后的重试一律关闭长思考——这类失败几乎都是思考把输出上限吃光了，关掉后更稳也更快"""
    first = exam_grading_config.recognize_extra(cfg) if stage == "recognize" else None
    return {"max_tokens": RECOGNIZE_MAX_TOKENS if stage == "recognize" else GRADE_MAX_TOKENS,   # grade / grade_figure 同一个预算
            "extra": first if attempt == 0 else exam_grading_config.NO_THINKING}


def make_call(stage: str, cfg: dict, call=None):
    """返回 async (messages, attempt) -> {"text", "usage", "model", "truncated"}；call 是测试注入的假模型（只收 messages）"""
    if call:
        return lambda m, attempt: call(m)
    vision = stage in ("recognize", "grade_figure")              # 带图的请求要走视觉模型
    return lambda m, attempt: llm.chat_messages(m, vision=vision, temperature=0, **call_params(stage, attempt, cfg))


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


def figure_page_urls(page_files: dict[int, str], page_no: int) -> list[str]:
    """含图题要带的页图：题目所在页 + 下一页（试卷常把图形统一印在题目后面，如 T5 / T6 排在下一页顶部）。所在页读不到返回 []"""
    first = _page_data_url(page_files.get(page_no))
    if not first:
        return []
    nxt = _page_data_url(page_files.get(page_no + 1))
    return [first, nxt] if nxt else [first]


page_data_url = _page_data_url      # 公开名：单题 AI 重判（exam_review）含图题时也要读页图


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
    started = await release_queue(db, student_id)
    await db.commit()          # 必须先提交「置为 running」：start 用新会话更新同一行任务，不提交会互相等锁，任务永远卡住
    for pid, stage in started:
        await start(pid, stage, call, sf)


async def start(paper_id: str, stage: str, call=None, session_factory=None) -> None:
    """按阶段启动任务（路由的 BackgroundTasks 和排队放行都用它）"""
    await (run_recognition if stage == "recognize" else run_grading)(paper_id, call=call, session_factory=session_factory)


# ── 识别 ──
_Q_FIELDS = ("section_title", "paper_no", "question_type", "stem_text", "student_answer", "is_blank", "has_figure", "recog_confidence", "needs_check")


def _q_row(paper_id: str, q: dict, page_no: int, seq_no: int) -> EgQuestion:
    return EgQuestion(paper_id=paper_id, page_no=page_no, seq_no=seq_no, **{k: q[k] for k in _Q_FIELDS})


async def _merge_continuations(db: AsyncSession, paper_id: str, parsed: dict[int, dict]) -> None:
    """跨页的题：上一页末题 continues_to_next 且下一页首题 continues_from_prev 成对时，把这几页的题按合并结果重建。
    只处理本次识别成功的连续页（merge 在内存里做，页的题刚落库、没有被学生改过）；没有成对的续标记就什么都不做"""
    for run in contiguous_runs(list(parsed)):
        pairs = [(a, b) for a, b in zip(run, run[1:]) if parsed[a]["questions"] and parsed[b]["questions"]
                 and parsed[a]["questions"][-1]["continues_to_next"] and parsed[b]["questions"][0]["continues_from_prev"]]
        if not pairs:
            continue
        await db.execute(delete(EgQuestion).where(EgQuestion.paper_id == paper_id, EgQuestion.page_no.in_(run)))
        for i, q in enumerate(exam_recognition.merge_pages([parsed[n] for n in run]), start=1):
            db.add(_q_row(paper_id, q, run[q["page_no"] - 1], run[0] * PAGE_SEQ + i))        # merge_pages 按传入顺序编页码，换回真实页码
    await db.flush()


async def _reorder_pages(db: AsyncSession, paper_id: str) -> dict[int, int]:
    """上传的图片顺序可能是乱的：按页上印的页码（缺失时按首题题号）调整页序，页和题的页号一起改。
    返回 {旧页号: 新页号}（顺序没变返回 {}）。识别失败的页没有信息，留在原位；upload_no 记着原来是上传的第几张"""
    pages = (await db.execute(select(EgPage).where(EgPage.paper_id == paper_id).order_by(EgPage.page_no).execution_options(populate_existing=True))).scalars().all()
    order = exam_recognition.order_pages([{"id": pg.page_no, "printed_no": pg.printed_no, "first_q_no": pg.first_q_no} for pg in pages])
    mapping = {old: new for new, old in enumerate(order, start=1)}
    if all(old == new for old, new in mapping.items()):
        return {}
    # eg_pages 有 (paper_id, page_no) 唯一约束：先整体平移，再逐个落到新位置
    await db.execute(text("UPDATE eg_pages SET page_no = page_no + 1000 WHERE paper_id = CAST(:p AS uuid)"), {"p": paper_id})
    for old, new in mapping.items():
        await db.execute(text("UPDATE eg_pages SET page_no = :new WHERE paper_id = CAST(:p AS uuid) AND page_no = :old"), {"p": paper_id, "old": old + 1000, "new": new})
    await db.execute(update(EgQuestion).where(EgQuestion.paper_id == paper_id).values(page_no=case(mapping, value=EgQuestion.page_no, else_=EgQuestion.page_no)))
    await db.flush()
    return mapping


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
        started, usage, meta = time.monotonic(), {"prompt": 0, "completion": 0}, {"model": None}
        student_id = paper.student_id
        try:
            cfg = await exam_grading_config.load(db)
            subject, grade = await _names(db, paper)
            pages = (await db.execute(select(EgPage).where(EgPage.paper_id == paper_id, EgPage.recognize_status != "done").order_by(EgPage.page_no))).scalars().all()
            for pg in pages:                                       # 本次要处理的页：先全部标为「等待中」，前端据此显示每页状态
                pg.recognize_status, pg.fail_reason, pg.fail_detail = "pending", None, None
            await db.commit()
            do_call = make_call("recognize", cfg, call)           # 后台可关闭识别时的长思考（真实照片实测会读错手写符号，建议保持开启）
            sem = asyncio.Semaphore(RECOGNIZE_CONCURRENCY)
            lock = asyncio.Lock()                                  # 同一个数据库会话不能并发使用：所有写库都在锁里，大模型调用在锁外并发
            parsed: dict[int, dict] = {}
            errors: list[Exception] = []

            async def recognize(pg: EgPage) -> tuple[dict, dict]:
                url = _page_data_url(pg.image_path)
                if not url:
                    raise RecognizeError("other", "页图文件找不到了，请重新上传")
                msgs = exam_recognition.build_messages(subject, grade, pg.page_no, paper.page_count, url)
                last: RecognizeError | None = None
                for attempt in range(PAGE_ATTEMPTS):
                    try:
                        res = await asyncio.wait_for(do_call(msgs, attempt), timeout=CALL_TIMEOUT)
                        if res.get("truncated"):
                            raise RecognizeError("ai_error", "这一页内容太多，AI 没能一次识别完，请重试")
                        return exam_recognition.parse_page(res["text"], cfg["attention_threshold"]), res
                    except RecognizeError as e:
                        last = e
                    except ValueError as e:                        # 返回的不是合法 JSON：重试一次
                        logger.warning("试卷第 {} 页识别结果无法解析 paper={} attempt={} err={}", pg.page_no, paper_id, attempt + 1, e)
                        last = RecognizeError("ai_error", "AI 返回的内容格式异常，请重试")
                assert last is not None
                raise last

            async def one(pg: EgPage) -> None:
                async with sem:
                    async with lock:
                        pg.recognize_status = "running"
                        await db.commit()
                    page = res = err = None
                    try:
                        page, res = await recognize(pg)
                    except Exception as e:      # noqa: BLE001  单页失败不影响其它页
                        err = e
                        logger.warning("试卷第 {} 页识别失败 paper={} err={!r}", pg.page_no, paper_id, e)
                    async with lock:
                        if err is None:
                            for i, q in enumerate(page["questions"], start=1):          # 本页的题立刻落库，页状态和题目在同一次提交里变成「已识别」
                                db.add(_q_row(paper_id, q, pg.page_no, pg.page_no * PAGE_SEQ + i))
                            pg.recognize_status, pg.fail_reason, pg.fail_detail = "done", None, None
                            pg.printed_no, pg.printed_total = page["page_number"], page["page_total"]        # 页上印的页码：识别完后判别页序用
                            nums = [int(q["paper_no"]) for q in page["questions"] if q["paper_no"]]
                            pg.first_q_no = min(nums) if nums else None                                      # 没印页码时用本页首题题号判别
                            parsed[pg.page_no] = page
                            _add_usage(usage, res)
                            meta["model"] = res.get("model") or meta["model"]
                        else:
                            reason, detail = fail_reason_of(err)
                            pg.recognize_status, pg.fail_reason, pg.fail_detail = "failed", reason, detail[:200]
                            errors.append(err)
                        await db.commit()

            await asyncio.gather(*(one(pg) for pg in pages))
            mapping = await _reorder_pages(db, paper_id)           # 先判别页序：跨页题的合并、题目的顺序都以调整后的页序为准
            if mapping:
                parsed = {mapping[n]: page for n, page in parsed.items()}
                logger.info("试卷 {} 按页码调整了页序：{}", paper_id, mapping)
            if not paper.title:                                    # 没填名称：用试卷上印的名称（按调整后的页序取第一个识别到的）；一个都没识别到就保持为空
                paper.title = next((parsed[n]["paper_title"] for n in sorted(parsed) if parsed[n].get("paper_title")), "")
            await _merge_continuations(db, paper_id, parsed)
            rows = sorted((await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper_id).execution_options(populate_existing=True))).scalars().all(),
                          key=lambda x: (x.page_no or 0, x.seq_no))
            arranged = exam_recognition.arrange_questions([{"section_title": q.section_title, "paper_no": q.paper_no, "row": q} for q in rows])
            ordered = [a["row"] for a in arranged]                 # 归类（补全大题标题）+ 按大题序号 / 题号排序（信息可靠时）
            for a in arranged:
                a["row"].section_title = a["section_title"]
            for q in ordered[cfg["max_questions"]:]:               # 超过单份上限的截断
                await db.delete(q)
            kept = ordered[: cfg["max_questions"]]
            for i, q in enumerate(kept, start=1):
                q.seq_no = i
            paper.question_count = len(kept)
            failed_pages = (await db.execute(select(EgPage).where(EgPage.paper_id == paper_id, EgPage.recognize_status == "failed").execution_options(populate_existing=True))).scalars().all()
            if not kept:                                           # 一道题都没有：所有页都失败 / 都没识别出题目 → 整份失败
                if errors:
                    _fail(paper, task, "recognize", *fail_reason_of(errors[0]))
                else:
                    _fail(paper, task, "recognize", "no_question", "未识别到题目，请确认拍的是已作答的试卷并重新拍摄")
            else:                                                  # 有题目就自动进入 AI 批改（不需要手动确认）；失败的页学生可以单独重试，重试成功后只判新增的题
                now = datetime.now(UTC)
                paper.status, paper.fail_stage, paper.fail_reason, paper.fail_detail = "grading", None, None, None
                paper.recognized_at = paper.confirmed_at = now
                task.status = "done"
                db.add(EgTask(paper_id=paper_id, stage="grade", status="queued"))
                if failed_pages:
                    task.fail_detail = f"{len(failed_pages)} 页识别失败：{'、'.join(str(x.page_no) for x in failed_pages)}"[:200]
        except Exception as e:      # noqa: BLE001
            logger.warning("试卷识别失败 paper={} err={!r}", paper_id, e)
            _fail(paper, task, "recognize", *fail_reason_of(e))
        _finish_task(task, started, usage, meta["model"])
        figures = False
        if paper.status == "grading" and exam_figure.AUTO and cfg.get("figure_redraw", True):          # 识别成功：含图题的图在后台重画（和判分互不阻塞）；新识别的题才会被标记，已经做过的不重做
            figures = await exam_figure.mark_pending(db, paper_id) > 0
        await db.commit()
        if figures:
            exam_figure.spawn(paper_id, call=call, session_factory=sf)
        await _kick(db, student_id, call, sf)
        await db.commit()


# ── 判分 ──
def _apply_settled(q: EgQuestion, s: dict) -> None:
    q.result, q.ai_result, q.result_source = s["result"], s["ai_result"], s["result_source"]
    q.wrong_reason, q.reference_answer, q.analysis, q.judge_confidence = s["wrong_reason"], s["reference_answer"], s["analysis"], s["judge_confidence"]
    q.knowledge_point_ids, q.unmapped_kps = s["knowledge_point_ids"], s["unmapped_kps"]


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
        started, usage = time.monotonic(), {"prompt": 0, "completion": 0}
        student_id = paper.student_id
        try:
            cfg = await exam_grading_config.load(db)
            subject, grade = await _names(db, paper)
            kps = await kp_candidates(db, paper.subject_id, paper.grade_code)
            questions = (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper_id).order_by(EgQuestion.seq_no))).scalars().all()
            todo = [q for q in questions if q.result is None]                      # 只判还没有判定的题：学生改判过的保留；重试失败页后识别出的新题才需要判；重新批改会先清空旧判定
            by_seq = {q.seq_no: q for q in todo}
            page_files = {pg.page_no: pg.image_path for pg in (await db.execute(select(EgPage).where(EgPage.paper_id == paper_id))).scalars().all()}
            figure_on = bool(cfg.get("figure_grading", True))
            lock = asyncio.Lock()                                  # 同一个数据库会话不能并发使用：写库在锁里，大模型调用在锁外并发
            models: list[str] = []

            async def settle(items: dict[int, dict]) -> None:
                """一批算完立刻落库：判分进度条（已判题数 / 总数）随之推进"""
                async with lock:
                    for seq, st in items.items():
                        _apply_settled(by_seq[seq], st)
                    await db.commit()

            text_views: list[dict] = []
            figure_views: dict[int, list[dict]] = {}
            presettled: dict[int, dict] = {}
            for q in todo:
                view = {"seq_no": q.seq_no, "question_type": q.question_type, "stem_text": q.stem_text, "student_answer": q.student_answer,
                        "is_blank": q.is_blank, "has_figure": q.has_figure}
                pre = exam_grading.presettle(view, figure_grading=figure_on)
                if pre:
                    presettled[q.seq_no] = pre
                elif q.has_figure:
                    figure_views.setdefault(q.page_no or 1, []).append(view)
                else:
                    text_views.append(view)
            # 含图题要带该页原图：图片读不到的页，那页的含图题回退为「无法判定、学生自评」
            figure_urls: dict[int, list[str]] = {}
            for pn in list(figure_views):
                url = figure_page_urls(page_files, pn)
                if url:
                    figure_urls[pn] = url
                else:
                    presettled.update({v["seq_no"]: exam_grading.presettle({**v, "has_figure": True}) for v in figure_views.pop(pn)})
            await settle(presettled)

            text_call = make_call("grade", cfg, call)
            figure_call = make_call("grade_figure", cfg, call)
            sem = asyncio.Semaphore(GRADE_CONCURRENCY)

            async def one(batch: list[dict], page: int | None = None) -> None:
                async with sem:
                    last: Exception | None = None
                    for attempt in range(GRADE_ATTEMPTS):
                        try:
                            if page is None:
                                msgs, do_call, timeout = exam_grading.build_messages(subject, grade, batch, kps), text_call, CALL_TIMEOUT
                            else:
                                msgs, do_call, timeout = exam_grading.build_figure_messages(subject, grade, batch, kps, figure_urls[page]), figure_call, FIGURE_TIMEOUT
                            res = await asyncio.wait_for(do_call(msgs, attempt), timeout=timeout)
                            min_conf = cfg["attention_threshold"] if page is None else max(cfg["attention_threshold"], FIGURE_MIN_CONFIDENCE)
                            out = exam_grading.parse_batch(res["text"], batch, kps, min_conf)
                            _add_usage(usage, res)
                            if res.get("model"):
                                models.append(res["model"])
                            await settle(out)
                            return
                        except Exception as e:      # noqa: BLE001
                            last = e
                    logger.warning("试卷判分一批失败 paper={} page={} seq={}~{} err={!r}", paper_id, page, batch[0]["seq_no"], batch[-1]["seq_no"], last)
                    await settle({b["seq_no"]: exam_grading.failed_batch_result() for b in batch})

            jobs = [one(b) for b in exam_grading.batches(text_views)]
            jobs += [one(b, pn) for pn, vs in figure_views.items() for b in exam_grading.batches(vs, FIGURE_BATCH_SIZE)]
            await asyncio.gather(*jobs)
            await exam_paper.recompute_summary(db, paper)
            paper.status, paper.fail_stage, paper.fail_reason, paper.fail_detail = "graded", None, None, None
            paper.graded_at = datetime.now(UTC)
            task.status = "done"
            model = models[0] if models else None
        except Exception as e:      # noqa: BLE001
            logger.warning("试卷判分失败 paper={} err={!r}", paper_id, e)
            _fail(paper, task, "grade", *fail_reason_of(e))
            model = None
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
    await exam_figure.sweep_pending(sf, now)
    from app.services import wrong_figure          # 延迟导入：避免循环引用
    await wrong_figure.sweep_pending(sf, now)
    cutoff = (now or datetime.now(UTC)) - timedelta(minutes=STUCK_MINUTES)
    async with sf() as db:
        rows = (await db.execute(text("""
            UPDATE eg_papers p SET status = 'failed', fail_stage = CASE WHEN p.status = 'recognizing' THEN 'recognize' ELSE 'grade' END,
                   fail_reason = 'timeout', fail_detail = '处理超时', updated_at = now()
            WHERE p.status IN ('recognizing', 'grading') AND p.deleted_at IS NULL AND p.updated_at < :cutoff
              AND NOT EXISTS (SELECT 1 FROM eg_tasks t WHERE t.paper_id = p.id AND t.status = 'queued')
            RETURNING p.id::text id, p.student_id"""), {"cutoff": cutoff})).mappings().all()
        # 排队中的任务可能被孤立（识别刚完成、还没来得及放行时服务重启）：每次巡检把排队超过 2 分钟的学生放行一遍，空位够就会开跑
        orphans = (await db.execute(text("""SELECT DISTINCT p.student_id FROM eg_tasks t JOIN eg_papers p ON p.id = t.paper_id
                                          WHERE t.status = 'queued' AND p.deleted_at IS NULL AND t.created_at < :cutoff2"""),
                                    {"cutoff2": (now or datetime.now(UTC)) - timedelta(minutes=2)})).scalars().all()
        if not rows:
            await db.commit()
            for sid in orphans:
                await _kick(db, sid, call, sf)
                await db.commit()
            return 0
        await db.execute(text("UPDATE eg_tasks SET status = 'failed', fail_reason = 'timeout', fail_detail = '处理超时', finished_at = now() WHERE paper_id = ANY(CAST(:ids AS uuid[])) AND status = 'running'"),
                         {"ids": [r["id"] for r in rows]})
        await db.commit()
        for sid in {r["student_id"] for r in rows} | set(orphans):
            await _kick(db, sid, call, sf)
        await db.commit()
        logger.warning("试卷批改超时恢复：{} 份置为失败", len(rows))
        return len(rows)
