"""错题本：外部错题（拍照 / 手输）的录入、异步识别分析、AI 解答、确认入本。

流程（07 §17.2.3，v2.33.0）：学生 / 家长在后台学习者端录入 → 创建条目（parsing）+ 识别任务（queued）
→ 后台识别题干并分析（知识点、题型、难度、错因、五力）→ 生成 AI 解答（analyzing）→ 「待确认」（to_confirm）
→ **录入者自己**核对 / 修改 → 「确认入本」才生成错题记录（进入错题本和画像）。管理员不参与录入和确认。
识别失败（failed）的条目可重试，也可手动补题干后入本；AI 解答生成失败不影响入本，可「重新生成」。
纯函数（clean_item_patch / check_image / check_confirmable / merge_student_answer / pick_power_view / clean_entry_text）负责校验，可单测；其余是数据库和后台任务。
"""
import asyncio
import base64
import time
import uuid
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from loguru import logger
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import llm
from app.core.database import AsyncSessionLocal
from app.core.exceptions import AppException
from app.models.student import Student, WbExternalItem, WbRecognitionTask, WrongAnswerRecord
from app.services import exam_grading_config, wrong_book_config, wrong_cause_entry, wrong_files, wrong_mastery, wrong_recognition, wrong_solution
from app.services.assistant import core as asst_core
from app.services.exam_grading_config import NO_THINKING
from app.services.wrong_power import POWERS

IMAGE_MAX = 6 * 1024 * 1024
STEM_MAX, TEXT_MAX, NOTE_MAX, KP_MAX = 5000, 5000, 100, 5
STUDENT_NOTE_MAX = 200
PENDING_CONFIRM_DAYS = 7
BJ = timezone(timedelta(hours=8))
PATCH_FIELDS = ("stem", "question_type", "difficulty", "knowledge_point_ids", "answer_text", "solution", "student_answer", "error_cause", "error_cause_mode", "error_cause_text", "primary_power", "source_note")


# ── 纯函数：校验 ──
def check_image(raw: bytes) -> str:
    """按文件头判断类型，返回扩展名；不是 jpg / png / webp 或超过 6MB 抛 ValueError"""
    if len(raw) > IMAGE_MAX:
        raise ValueError("图片不能超过 6MB")
    kind = asst_core.sniff_image_type(raw)
    if not kind:
        raise ValueError("仅支持 JPG / PNG / WEBP 图片")
    return kind[1]


def _text(v, name: str, limit: int) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError(f"{name}必须是文字")
    v = v.strip()
    if len(v) > limit:
        raise ValueError(f"{name}不能超过 {limit} 字")
    return v or None


def clean_entry_text(v, name: str, limit: int) -> str | None:
    """录入表单里的选填文字（我的错误解答 / 我卡在哪）：去空白，空串当没填，超长抛 ValueError"""
    return _text(v, name, limit)


def merge_student_answer(typed: str | None, recognized: str | None) -> str | None:
    """学生自己填的错误解答优先；没填才用图片里识别出的"""
    if typed and typed.strip():
        return typed.strip()
    return (recognized or "").strip() or None


def pick_power_view(requested: str | None, strongest: str | None) -> str | None:
    """AI 解答的讲解视角：指定的力优先，否则用学生最强力；都不合法则不指定"""
    for p in (requested, strongest):
        if p in POWERS:
            return p
    return None


def clean_item_patch(body: dict, kp_ids: set[int], cause_codes: set[str]) -> dict:
    """确认队列里的修改：只保留认识的字段并校验；返回的键对应 wb_external_items 的列（stem → stem_text）"""
    out: dict = {}
    if "stem" in body:
        stem = _text(body["stem"], "题干", STEM_MAX)
        if not stem:
            raise ValueError("题干不能为空")
        out["stem"] = stem
    for key, name in (("answer_text", "答案"), ("solution", "解析"), ("student_answer", "学生作答")):
        if key in body:
            out[key] = _text(body[key], name, TEXT_MAX)
    if "source_note" in body:
        out["source_note"] = _text(body["source_note"], "来源", NOTE_MAX)
    for key, allowed, name in (("question_type", wrong_recognition.QUESTION_TYPES, "题型"), ("difficulty", wrong_recognition.DIFFICULTIES, "难度"),
                               ("primary_power", POWERS, "五力")):
        if key in body:
            if body[key] is not None and body[key] not in allowed:
                raise ValueError(f"{name}取值不合法")
            out[key] = body[key]
    if "error_cause" in body:
        if body["error_cause"] is not None and body["error_cause"] not in cause_codes:
            raise ValueError("错因不存在")
        out["error_cause"] = body["error_cause"]
    if "error_cause_mode" in body:
        if body["error_cause_mode"] is not None and body["error_cause_mode"] not in wrong_cause_entry.MODES:
            raise ValueError("错因选择方式不合法")
        out["error_cause_mode"] = body["error_cause_mode"]
    if "error_cause_text" in body:
        out["error_cause_text"] = _text(body["error_cause_text"], "错因", wrong_cause_entry.TEXT_MAX)
    if "knowledge_point_ids" in body:
        ids = body["knowledge_point_ids"]
        if not isinstance(ids, list) or any(isinstance(i, bool) or not isinstance(i, int) for i in ids):
            raise ValueError("知识点必须是 id 数组")
        ids = list(dict.fromkeys(ids))
        if len(ids) > KP_MAX:
            raise ValueError(f"最多选 {KP_MAX} 个知识点")
        if any(i not in kp_ids for i in ids):
            raise ValueError("知识点不在该学科的知识点库里")
        out["knowledge_point_ids"] = ids
    return out


def check_confirmable(item: dict) -> None:
    if item["status"] not in ("to_confirm", "failed"):
        raise ValueError("只有「待确认」或「识别失败」的题可以入本")
    if not (item.get("stem_text") or "").strip():
        raise ValueError("题干为空，请先补充题干")


# ── 数据库 ──
async def _subject(db: AsyncSession, code: str) -> dict:
    r = (await db.execute(text("SELECT id, name, code FROM subjects WHERE code = :c"), {"c": code})).mappings().first()
    if not r:
        raise AppException("学科不存在")
    return dict(r)


async def kp_candidates(db: AsyncSession, subject_id: int, grade_code: str | None) -> list[tuple[int, str]]:
    """识别时给大模型的知识点候选：该学科（有年级就限定该年级两个学期）的全部知识点"""
    sql = """SELECT kp.id, kp.name FROM knowledge_points kp
             JOIN chapters c ON c.id = kp.chapter_id JOIN semesters se ON se.id = c.semester_id JOIN grades g ON g.id = se.grade_id
             WHERE g.subject_id = :sid""" + (" AND g.code = :g" if grade_code else "") + " ORDER BY kp.id"
    rows = (await db.execute(text(sql), {"sid": subject_id, **({"g": grade_code} if grade_code else {})})).all()
    return [(r[0], r[1]) for r in rows]


async def subject_kp_ids(db: AsyncSession, subject_id: int) -> set[int]:
    return {k for k, _ in await kp_candidates(db, subject_id, None)}


async def create_item(db: AsyncSession, user_id: int, role: str, student: Student, subject_code: str, source_note: str | None,
                      text_stem: str | None, image: bytes | None, student_answer: str | None = None, student_note: str | None = None) -> WbExternalItem:
    cfg = await wrong_book_config.load(db)
    if not cfg["external_enabled"]:
        raise AppException("暂未开放错题录入", 403)
    if not (text_stem and text_stem.strip()) and not image:
        raise AppException("请上传图片或输入题干")
    try:
        student_answer = clean_entry_text(student_answer, "我的错误解答", TEXT_MAX)
        student_note = clean_entry_text(student_note, "我卡在哪", STUDENT_NOTE_MAX)
    except ValueError as e:
        raise AppException(str(e))
    sub = await _subject(db, subject_code)
    today = datetime.now(BJ).date()
    # 额度按学生计（学生与家长为其录入共用）；手输题干不占识别次数
    if image:
        used = (await db.execute(text("SELECT count(*) FROM wb_external_items WHERE student_id = :s AND source_type = 'photo' AND (created_at AT TIME ZONE 'Asia/Shanghai')::date = :d"),
                                 {"s": student.id, "d": today})).scalar_one()
        if used >= cfg["daily_recognition_cap"]:
            raise AppException(f"今天已识别 {used} 道，达到每日上限 {cfg['daily_recognition_cap']}，明天再来吧（手输题干不受限）", 429)
    path = None
    if image:
        try:
            ext = check_image(image)
        except ValueError as e:
            raise AppException(str(e))
        path = wrong_files.new_name(ext)               # wrong_book/<随机名>.<扩展名>，存在私有目录，不对外公开
        target = wrong_files.PRIVATE_ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(image)
    note = _text(source_note, "来源", NOTE_MAX)
    now = datetime.now(UTC)
    # 手输的文字：没有图片时就是题干；有图片时作为给大模型的补充说明（识别后会被识别出的题干覆盖）
    item = WbExternalItem(id=str(uuid.uuid4()), student_id=student.id, subject_id=sub["id"], grade_code=student.grade, source_type="photo" if image else "manual",
                          source_note=note, stem_text=(text_stem or "").strip(), image_path=path, status="parsing", created_by=user_id, created_by_role=role,
                          student_answer=student_answer, student_note=student_note, created_at=now, updated_at=now)
    db.add(item)
    db.add(WbRecognitionTask(item_id=item.id, status="queued", created_at=now))
    await db.flush()
    return item


def _data_url(path: str | None) -> str | None:
    if not path:
        return None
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


async def run_recognition(item_id: str, call=None) -> None:
    """后台识别：自己开数据库会话（请求结束后才跑）。call 可注入假的大模型调用（测试用）：async (messages) -> {"text", "usage", "model"}"""
    async with AsyncSessionLocal() as db:
        task = (await db.execute(select(WbRecognitionTask).where(WbRecognitionTask.item_id == item_id).order_by(WbRecognitionTask.id.desc()).limit(1))).scalar_one_or_none()
        item = (await db.execute(select(WbExternalItem).where(WbExternalItem.id == item_id))).scalar_one_or_none()
        if not task or not item:
            return
        task.status = "running"
        await db.commit()
        started = time.monotonic()
        try:
            cfg = await wrong_book_config.load(db)
            row = (await db.execute(text("SELECT s.name subject, g.name grade FROM subjects s LEFT JOIN grades g ON g.subject_id = s.id AND g.code = :g WHERE s.id = :sid"),
                                    {"g": item.grade_code, "sid": item.subject_id})).mappings().first()
            kps = await kp_candidates(db, item.subject_id, item.grade_code)
            causes = [(c["code"], c["label"]) for c in (await _causes(db)) if c["is_active"]]
            messages = wrong_recognition.build_messages(row["subject"] if row else "", (row or {}).get("grade") or "", kps, causes,
                                                        item.stem_text or None, _data_url(item.image_path))
            has_image = bool(item.image_path)
            do_call = call or (lambda m: llm.chat_messages(m, max_tokens=3000, temperature=0.2, vision=has_image, extra=NO_THINKING))      # 关长思考：整理题目不需要推理，开着常把输出上限吃光、只剩思考没有 JSON
            res = await asyncio.wait_for(do_call(messages), timeout=120)
            try:
                parsed = wrong_recognition.parse_result(res["text"], kps, {c for c, _ in causes})
            except ValueError as e:
                # 难题上模型常把题解成长篇推理、token 用尽也没写到 JSON：换精简版（只抄题 + 分类，答案解析交给第二阶段）再试一次
                logger.info("错题识别整版未拿到有效 JSON，改用精简版重试 item={} err={}", item_id, e)
                lean = wrong_recognition.build_messages(row["subject"] if row else "", (row or {}).get("grade") or "", kps, causes,
                                                        item.stem_text or None, _data_url(item.image_path), lean=True)
                # 重试给足 6000 token，仍然关长思考
                retry_call = call or (lambda m: llm.chat_messages(m, max_tokens=6000, temperature=0.2, vision=has_image, extra=NO_THINKING))
                res = await asyncio.wait_for(retry_call(lean), timeout=180)
                parsed = wrong_recognition.parse_result(res["text"], kps, {c for c, _ in causes})
            item.stem_text = parsed["stem"]
            for attr, key in (("question_type", "question_type"), ("difficulty", "difficulty"), ("knowledge_point_ids", "knowledge_point_ids"),
                              ("unmapped_kps", "unmapped_knowledge_points"), ("answer_text", "answer"), ("solution", "solution"),
                              ("error_cause", "error_cause"), ("primary_power", "primary_power")):
                setattr(item, attr, parsed[key])
            item.student_answer = merge_student_answer(item.student_answer, parsed["student_answer"])
            item.confidence = round(parsed["confidence"], 2)
            from app.services import wrong_figure          # 延迟导入：wrong_figure → exam_runner → 本模块，顶层导入会循环
            figure_job = bool(parsed.get("has_figure") and item.image_path and wrong_figure.AUTO and (await exam_grading_config.load(db)).get("figure_redraw", True))
            item.has_figure = bool(parsed.get("has_figure"))
            if figure_job:
                await wrong_figure.mark_pending(db, item)       # 题图在后台重画，和后面的 AI 解答互不阻塞
            item.needs_attention = wrong_recognition.needs_attention(parsed, cfg["confidence_threshold"])
            u = res.get("usage") or {}
            task.model = res.get("model")
            task.prompt_tokens, task.completion_tokens = u.get("prompt_tokens"), u.get("completion_tokens")
            # 第二阶段：生成 AI 解答。失败不影响入本（学生可点「重新生成」），所以单独 try
            item.status, task.stage = "analyzing", "analyze"
            await db.commit()
            if figure_job:
                wrong_figure.spawn(item_id)
            await generate_solution(db, item, None, call=call, subject=row["subject"] if row else "", grade=(row or {}).get("grade") or "", swallow=True)
            item.status, item.fail_reason = "to_confirm", None
            task.status = "done"
        except Exception as e:      # noqa: BLE001  识别失败不能影响请求：记原因，条目进入「识别失败」，可重试或手动补题干
            reason = _fail_reason(e, bool(item.image_path))
            logger.warning("错题识别失败 item={} reason={} err={!r}", item_id, reason, e)
            item.status, item.fail_reason = "failed", reason
            task.status, task.fail_reason = "failed", reason
        task.cost_ms = int((time.monotonic() - started) * 1000)
        task.finished_at = item.updated_at = datetime.now(UTC)
        await db.commit()


async def strongest_power(db: AsyncSession, student_id: int) -> str | None:
    v = (await db.execute(text("SELECT primary_strength FROM five_power_profiles WHERE student_id = :s AND is_latest ORDER BY id DESC LIMIT 1"), {"s": student_id})).scalar_one_or_none()
    return v if v in POWERS else None


async def generate_solution(db: AsyncSession, item: WbExternalItem, power_view: str | None, call=None, subject: str | None = None,
                            grade: str | None = None, swallow: bool = False) -> dict | None:
    """生成 AI 解答写入 item.ai_solution（同时把答案 / 解析文字写进 answer_text / solution，兼容管理端展示）。
    swallow=True：失败只记日志返回 None（识别流程里用）；False：抛 AppException（学生点「重新生成」时用）"""
    try:
        if subject is None:
            row = (await db.execute(text("SELECT s.name subject, g.name grade FROM subjects s LEFT JOIN grades g ON g.subject_id = s.id AND g.code = :g WHERE s.id = :sid"),
                                    {"g": item.grade_code, "sid": item.subject_id})).mappings().first()
            subject, grade = (row["subject"], row["grade"] or "") if row else ("", "")
        view = pick_power_view(power_view, await strongest_power(db, item.student_id))
        messages = wrong_solution.build_messages(subject, grade or "", item.stem_text, item.student_answer, item.student_note, view)
        do_call = call or (lambda m: llm.chat_messages(m, max_tokens=5000, temperature=0.4, extra=NO_THINKING))      # 先关长思考：几秒出结果；难题没出 JSON 再开思考重试
        res = await asyncio.wait_for(do_call(messages), timeout=120)
        try:
            sol = wrong_solution.parse_solution(res["text"], view)
        except ValueError as e:
            # 难题上模型常把推理写进正文、token 用尽也没写到 JSON：放宽 token 重试一次
            logger.info("AI 解答没拿到有效 JSON，放宽 token 重试 item={} err={}", item.id, e)
            retry_call = call or (lambda m: llm.chat_messages(m, max_tokens=9000, temperature=0.4))            # 开长思考、给足输出上限（实测难题思考要用约 5000 token）
            res = await asyncio.wait_for(retry_call(messages), timeout=180)
            sol = wrong_solution.parse_solution(res["text"], view)
    except Exception as e:      # noqa: BLE001
        logger.warning("AI 解答生成失败 item={} err={!r}", item.id, e)
        if swallow:
            return None
        raise AppException("解答暂时没生成出来，稍后重试", 502)
    item.ai_solution = sol
    if sol["answer"]:
        item.answer_text = sol["answer"]
    item.solution = "\n".join(f"{i}. {t}" for i, t in enumerate(sol["steps"], 1))
    item.updated_at = datetime.now(UTC)
    return sol


def _fail_reason(e: Exception, has_image: bool = False) -> str:
    msg = str(e)
    status = getattr(getattr(e, "response", None), "status_code", None)
    if has_image and status in (400, 415, 422):
        return "当前 AI 模型可能不支持识别图片：请配置支持视觉的模型（LLM_VISION_*），或手动补充题干后入本"[:200]
    if isinstance(e, asyncio.TimeoutError):
        return "识别超时"
    if isinstance(e, ValueError):
        return f"没有识别出有效内容：{msg}"[:200]
    if "LLM_API_KEY" in msg:
        return "AI 服务未配置"
    return f"AI 服务异常：{type(e).__name__}"[:200]


async def _causes(db: AsyncSession) -> list[dict]:
    rows = (await db.execute(text("SELECT code, label, power, description, is_active FROM wb_error_causes ORDER BY sort_order, code"))).mappings().all()
    return [dict(r) for r in rows]


async def owned_item(db: AsyncSession, item_id: str, student_id: int, for_update: bool = False) -> WbExternalItem:
    """取条目并校验归属；不是该学生的一律当不存在（不泄露别人的数据）"""
    q = select(WbExternalItem).where(WbExternalItem.id == item_id, WbExternalItem.student_id == student_id)
    item = (await db.execute(q.with_for_update() if for_update else q)).scalar_one_or_none()
    if not item or item.status == "removed":
        raise AppException("条目不存在", 404)
    return item


async def retry(db: AsyncSession, item_id: str, student_id: int) -> WbExternalItem:
    item = await owned_item(db, item_id, student_id)
    if item.status not in ("failed", "to_confirm"):
        raise AppException("只有「识别失败」或「待确认」的题可以重新识别")
    item.status, item.fail_reason, item.updated_at = "parsing", None, datetime.now(UTC)
    db.add(WbRecognitionTask(item_id=item.id, status="queued", created_at=datetime.now(UTC)))
    await db.flush()
    return item


async def update_item(db: AsyncSession, item_id: str, student_id: int, body: dict) -> WbExternalItem:
    item = await owned_item(db, item_id, student_id)
    if item.status not in ("to_confirm", "failed"):
        raise AppException("只有「待确认」或「识别失败」的题可以修改")
    cause_codes = {c["code"] for c in await _causes(db)}
    try:
        patch = clean_item_patch(body, await subject_kp_ids(db, item.subject_id), cause_codes)
    except ValueError as e:
        raise AppException(str(e))
    for k, v in patch.items():
        setattr(item, "stem_text" if k == "stem" else k, v)
    if "knowledge_point_ids" in patch:
        item.unmapped_kps = []
    item.updated_at = datetime.now(UTC)
    await db.flush()
    return item


async def confirm(db: AsyncSession, item_id: str, student_id: int) -> WrongAnswerRecord:
    item = await owned_item(db, item_id, student_id, for_update=True)
    try:
        check_confirmable({"status": item.status, "stem_text": item.stem_text})
    except ValueError as e:
        raise AppException(str(e))
    # 错因必填：从字典选 / 手写 / 不确定让 AI 判断（手写的由 AI 归并到字典里最接近的一项，原话保留）
    codes = {c for c, _, _ in await wrong_cause_entry.active_causes(db)}
    try:
        choice = wrong_cause_entry.resolve_choice(item.error_cause_mode, item.error_cause, item.error_cause_text, None, codes)
    except ValueError as e:
        raise AppException(str(e))
    if choice["normalize"]:
        choice["cause"] = await wrong_cause_entry.normalize_text(db, choice["text"])
    cfg = await wrong_book_config.load(db)
    now = datetime.now(UTC)
    rec = WrongAnswerRecord(id=str(uuid.uuid4()), student_id=item.student_id, question_id=None, external_item_id=item.id, source_module="external",
                            source_session_id=f"external:{item.id}", student_answer=item.student_answer, correct_answer=item.answer_text,
                            review_status=wrong_mastery.PENDING, created_at=now, source_type=item.source_type, error_cause=choice["cause"],
                            error_cause_source=choice["source"], error_cause_text=choice["text"])
    wrong_mastery.write_state(rec, wrong_mastery.new_record(now, cfg["threshold"], cfg["intervals"]), now)
    rec.last_review_at = None            # 刚入本，还没有复习过
    db.add(rec)
    item.status, item.confirmed_at, item.updated_at = "confirmed", now, now
    await db.flush()
    await wrong_cause_entry.log_change(db, rec.id, (None, None), (choice["cause"], choice["source"]), "entry", cause_text=choice["text"])
    return rec


async def discard(db: AsyncSession, item_id: str, student_id: int) -> None:
    item = await owned_item(db, item_id, student_id)
    if item.status == "confirmed":
        raise AppException("已入本的题请在「我的错题本」里处理")
    item.status, item.updated_at = "removed", datetime.now(UTC)
    await db.flush()


# ── 查询 ──
async def list_items(db: AsyncSession, status: str | None, student_id: int | None, page: int, size: int) -> dict:
    where, p = ["x.status <> 'removed'"], {}
    if status:
        where.append("x.status = :st"); p["st"] = status
    if student_id:
        where.append("x.student_id = :sid"); p["sid"] = student_id
    cond = " AND ".join(where)
    total = (await db.execute(text(f"SELECT count(*) FROM wb_external_items x WHERE {cond}"), p)).scalar_one()
    rows = (await db.execute(text(f"""
        SELECT x.id::text id, x.student_id, s.nickname student_name, sb.name subject, x.source_type, x.source_note, left(x.stem_text, 140) stem, x.question_type, x.difficulty,
               x.knowledge_point_ids, x.unmapped_kps, x.error_cause, x.primary_power, x.confidence, x.needs_attention, x.status, x.fail_reason, x.created_at,
               (SELECT t.status FROM wb_recognition_tasks t WHERE t.item_id = x.id ORDER BY t.id DESC LIMIT 1) task_status
        FROM wb_external_items x JOIN students s ON s.id = x.student_id JOIN subjects sb ON sb.id = x.subject_id
        WHERE {cond} ORDER BY x.needs_attention DESC, x.created_at DESC LIMIT :size OFFSET :off"""), {**p, "size": size, "off": (page - 1) * size})).mappings().all()
    items = [dict(r) for r in rows]
    ids = {i for r in items for i in r["knowledge_point_ids"] if isinstance(i, int)}
    names = {r[0]: r[1] for r in (await db.execute(text("SELECT id, name FROM knowledge_points WHERE id = ANY(:ids)"), {"ids": list(ids)})).all()} if ids else {}
    for r in items:
        r["knowledge_points"] = [{"id": i, "name": names.get(i, "")} for i in r.pop("knowledge_point_ids")]
        r["confidence"] = float(r["confidence"]) if r["confidence"] is not None else None
    return {"total": total, "page": page, "size": size, "items": items}


async def get_item(db: AsyncSession, item_id: str) -> dict:
    row = (await db.execute(text("""
        SELECT x.*, s.nickname student_name, sb.name subject FROM wb_external_items x JOIN students s ON s.id = x.student_id JOIN subjects sb ON sb.id = x.subject_id
        WHERE x.id = :id"""), {"id": item_id})).mappings().first()
    if not row:
        raise AppException("条目不存在", 404)
    d = dict(row)
    d["id"] = str(d["id"])
    d["confidence"] = float(d["confidence"]) if d["confidence"] is not None else None
    ids = [i for i in d["knowledge_point_ids"] if isinstance(i, int)]
    names = {r[0]: r[1] for r in (await db.execute(text("SELECT id, name FROM knowledge_points WHERE id = ANY(:ids)"), {"ids": ids})).all()} if ids else {}
    d["knowledge_points"] = [{"id": i, "name": names.get(i, "")} for i in ids]
    d["candidates"] = [{"id": i, "name": n} for i, n in await kp_candidates(db, d["subject_id"], None)]      # 确认时可选该学科任一年级的知识点（识别时只给了学生所在年级的候选）
    return d


async def task_stats(db: AsyncSession, days: int = 7) -> dict:
    """识别监控：状态分布、成功率、平均耗时、失败原因、token 用量"""
    head = (await db.execute(text("""
        SELECT count(*) total, count(*) FILTER (WHERE status = 'done') done, count(*) FILTER (WHERE status = 'failed') failed,
               count(*) FILTER (WHERE status IN ('queued','running')) running,
               coalesce(avg(cost_ms) FILTER (WHERE status = 'done'), 0)::int avg_ms,
               coalesce(sum(prompt_tokens), 0)::bigint prompt_tokens, coalesce(sum(completion_tokens), 0)::bigint completion_tokens
        FROM wb_recognition_tasks WHERE created_at >= NOW() - make_interval(days => :d)"""), {"d": days})).mappings().first()
    reasons = (await db.execute(text("""
        SELECT fail_reason reason, count(*) n FROM wb_recognition_tasks WHERE status = 'failed' AND created_at >= NOW() - make_interval(days => :d)
        GROUP BY 1 ORDER BY 2 DESC LIMIT 5"""), {"d": days})).mappings().all()
    items = (await db.execute(text("SELECT status, count(*) n FROM wb_external_items WHERE status <> 'removed' GROUP BY 1"))).all()
    h = dict(head)
    h["success_rate"] = round(h["done"] * 100 / (h["done"] + h["failed"]), 1) if (h["done"] + h["failed"]) else None
    return {**h, "fail_reasons": [dict(r) for r in reasons], "items_by_status": {r[0]: r[1] for r in items}}
