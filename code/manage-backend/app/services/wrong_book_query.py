"""错题本学习者端的数据库查询：账号 / 子女、概览、我的错题列表与详情、今日复习、提交复习结果。

「待攻克 / 已攻克」以 review_status 为准（由掌握概率推出，见 wrong_mastery）；平台题只含后台已启用的题，外部题只含已确认入本的。
"""
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.student import WrongAnswerRecord
from app.services import wrong_book_config, wrong_files, wrong_mastery
from app.services.wrong_power import POWER_LABELS

# 记录 r + 平台题 q + 外部题 x + 学科 sb 的统一取法；平台题要求已发布且启用
BASE_FROM = """
FROM wrong_answer_records r
LEFT JOIN questions q ON q.id = r.question_id
LEFT JOIN wb_external_items x ON x.id = r.external_item_id
LEFT JOIN subjects sb ON sb.id = COALESCE(q.subject_id, x.subject_id)
LEFT JOIN wb_error_causes ec ON ec.code = r.error_cause
WHERE r.student_id = :sid
  AND (r.external_item_id IS NOT NULL OR (q.status = 'published' AND q.is_active))
  AND (x.id IS NULL OR x.status = 'confirmed')
"""
DUE = "r.next_review_at IS NOT NULL AND r.next_review_at <= :now AND (r.paused_until IS NULL OR r.paused_until <= :now)"


# 「掌握之路」：待攻克的错题按当前复习轮次（1~6）分布
STAGE_COLS = ", ".join(f"count(*) FILTER (WHERE r.review_status <> 'aha_achieved' AND r.review_stage = {k}) AS stage_{k}" for k in range(1, 7))


# 列表里的题干：题干一般不长，完整返回；超长的（录入时上限 5000 字）截到 1000 字，防止列表接口过大
STEM_LIST_MAX = 1000


def power_tip(power: str | None) -> str | None:
    return f"这题主要练「{POWER_LABELS[power]}」" if power in POWER_LABELS else None


async def bound_children(db: AsyncSession, parent_id: int) -> list[dict]:
    rows = (await db.execute(text("""
        SELECT s.id, s.nickname, s.grade, s.semester FROM parent_student_bindings b JOIN students s ON s.id = b.student_id
        WHERE b.parent_id = :p AND b.bind_status = 'active' AND b.deleted_at IS NULL AND s.deleted_at IS NULL AND s.is_active ORDER BY s.id"""), {"p": parent_id})).mappings().all()
    return [{"student_id": r["id"], "nickname": r["nickname"], "grade": r["grade"], "semester": r["semester"]} for r in rows]


async def _subject_filter(db: AsyncSession, subject_code: str | None) -> tuple[str, dict]:
    if not subject_code:
        return "", {}
    return " AND sb.code = :sub", {"sub": subject_code}


async def overview(db: AsyncSession, student_id: int, subject_code: str | None) -> dict:
    cfg = await wrong_book_config.load(db)
    sf, sp = await _subject_filter(db, subject_code)
    now = datetime.now(UTC)
    row = (await db.execute(text(f"""
        SELECT count(*) FILTER (WHERE r.review_status <> 'aha_achieved') pending,
               count(*) FILTER (WHERE r.review_status = 'aha_achieved') mastered,
               count(*) FILTER (WHERE {DUE}) due_today,
               coalesce(max(EXTRACT(DAY FROM :now - r.next_review_at)) FILTER (WHERE {DUE}), 0)::int overdue_max_days,
               {STAGE_COLS}
        {BASE_FROM}{sf}"""), {"sid": student_id, "now": now, **sp})).mappings().first()
    pend = (await db.execute(text("SELECT count(*) FILTER (WHERE status IN ('parsing','analyzing')) parsing, count(*) FILTER (WHERE status = 'to_confirm') to_confirm, "
                                  "count(*) FILTER (WHERE status = 'failed') failed FROM wb_external_items WHERE student_id = :s"), {"s": student_id})).mappings().first()
    today = (await db.execute(text("SELECT count(*) FROM wb_external_items WHERE student_id = :s AND source_type = 'photo' AND (created_at AT TIME ZONE 'Asia/Shanghai')::date = (NOW() AT TIME ZONE 'Asia/Shanghai')::date"), {"s": student_id})).scalar_one()
    return {"pending_count": row["pending"], "mastered_count": row["mastered"], "today_review_count": min(row["due_today"], cfg["daily_review_cap"]),
            "overdue_max_days": row["overdue_max_days"], "stages": [row[f"stage_{k}"] for k in range(1, 7)], "parsing_count": pend["parsing"], "to_confirm_count": pend["to_confirm"], "failed_count": pend["failed"],
            "mastery_threshold": cfg["threshold"], "external_enabled": cfg["external_enabled"], "daily_recognition_limit": cfg["daily_recognition_cap"],
            "daily_recognition_left": max(0, cfg["daily_recognition_cap"] - today)}


async def _kp_names(db: AsyncSession, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    return {r[0]: r[1] for r in (await db.execute(text("SELECT id, name FROM knowledge_points WHERE id = ANY(:ids)"), {"ids": list(ids)})).all()}


def _row(r: dict, names: dict[int, str], now: datetime) -> dict:
    nxt = r["next_review_at"]
    return {
        "id": r["id"], "source_type": r["source_type"], "source_note": r["source_note"], "stem_preview": (r["stem"] or "")[:STEM_LIST_MAX], "subject": r["subject"],
        "knowledge_points": [{"id": i, "name": names.get(i, "")} for i in (r["kps"] or []) if isinstance(i, int)],
        "difficulty": r["difficulty"], "mastery_prob": float(r["mastery_prob"]), "status": "mastered" if r["review_status"] == wrong_mastery.MASTERED else "pending",
        "review_stage": r["review_stage"], "next_review_at": nxt, "overdue_days": max(0, (now - nxt).days) if nxt and nxt <= now else 0,
        "teacher_flag": r["teacher_flag"], "teacher_note": r["teacher_note"], "error_cause_name": r["cause_label"], "power": r["cause_power"], "power_tip": power_tip(r["cause_power"]),
        "created_at": r["created_at"],
    }


SELECT_COLS = """SELECT r.id::text id, r.source_type, x.source_note, r.review_status, r.mastery_prob, r.review_stage, r.next_review_at, r.teacher_flag, r.teacher_note, r.created_at,
       COALESCE(q.stem, x.stem_text) stem, COALESCE(q.knowledge_point_ids, x.knowledge_point_ids) kps, COALESCE(q.difficulty, x.difficulty) difficulty,
       sb.name subject, ec.label cause_label,
       -- 五力归因：有错因 → 错因对应的力（粗心等非能力失分为空）；没有错因 → 退回题目自己的主要考查力（07 §17.3.2）
       CASE WHEN r.error_cause IS NOT NULL THEN ec.power ELSE COALESCE(q.primary_power, x.primary_power) END cause_power"""


async def list_items(db: AsyncSession, student_id: int, subject_code: str | None, status: str, source: str, keyword: str | None, page: int, size: int) -> dict:
    sf, sp = await _subject_filter(db, subject_code)
    cond = sf
    p: dict = {"sid": student_id, "now": datetime.now(UTC), **sp}
    if status in ("pending", "mastered"):
        cond += " AND r.review_status " + ("= 'aha_achieved'" if status == "mastered" else "<> 'aha_achieved'")
    if source == "external":
        cond += " AND r.external_item_id IS NOT NULL"
    elif source == "training":
        cond += " AND r.external_item_id IS NULL"
    if keyword and keyword.strip():
        cond += " AND COALESCE(q.stem, x.stem_text) ILIKE :kw"
        p["kw"] = f"%{keyword.strip()}%"
    total = (await db.execute(text(f"SELECT count(*) {BASE_FROM}{cond}"), p)).scalar_one()
    rows = (await db.execute(text(f"""{SELECT_COLS} {BASE_FROM}{cond}
        ORDER BY r.teacher_flag DESC, ({DUE}) DESC, r.created_at DESC LIMIT :size OFFSET :off"""), {**p, "size": size, "off": (page - 1) * size})).mappings().all()
    names = await _kp_names(db, {i for r in rows for i in (r["kps"] or []) if isinstance(i, int)})
    now = datetime.now(UTC)
    return {"total": total, "page": page, "size": size, "items": [_row(dict(r), names, now) for r in rows]}


def mastery_text(mastery: float, threshold: float, stage: int, status: str) -> str:
    pct = round(mastery * 100)
    if status == wrong_mastery.MASTERED:
        return f"掌握概率 {pct}%，已经掌握啦，继续按计划复习巩固"
    gap = threshold - mastery
    more = 1 if gap <= 0.3 else 2 if gap <= 0.5 else 3
    return f"掌握概率 {pct}%，再做对 {more} 次左右就能掌握"


def _figure(r) -> dict | None:
    """错题的题图：外部录入 / 试卷入本的看 wb_external_items，题库题目看 questions.figure_path（上传图片识别时一并重画的配图）"""
    if r.get("q_figure_path"):
        return {"status": "ok", "url": wrong_files.url(r["q_figure_path"])}
    if not r.get("has_figure"):
        return None
    st = r.get("figure_status") or "none"
    return {"status": st, "url": wrong_files.url(r.get("figure_path")) if st == "ok" else None}


async def item_detail(db: AsyncSession, student_id: int, record_id: str) -> dict:
    cfg = await wrong_book_config.load(db)
    r = (await db.execute(text(f"""{SELECT_COLS}, r.student_answer, r.correct_answer, r.note, r.question_id, r.external_item_id::text external_item_id,
        r.error_cause, r.error_cause_source, r.error_cause_reason, r.error_cause_text, r.ai_suggest_cause, r.ai_suggest_reason, ec.power ec_power,
        r.correct_streak, r.last_review_at, COALESCE(q.question_type, x.question_type) question_type, r.external_item_id IS NOT NULL is_external,
        x.image_path, x.has_figure, x.figure_status, x.figure_path, q.figure_path q_figure_path, x.ai_solution, x.student_note, q.answer q_answer, q.solution q_solution
        {BASE_FROM} AND r.id = CAST(:rid AS uuid)"""), {"sid": student_id, "rid": record_id})).mappings().first()
    if not r:
        raise AppException("错题不存在", 404)
    names = await _kp_names(db, {i for i in (r["kps"] or []) if isinstance(i, int)})
    now = datetime.now(UTC)
    d = _row(dict(r), names, now)
    from app.services.wrong_review import answer_display, input_spec   # 延迟导入：同 review_today
    spec = input_spec(r["stem"] or "", r["question_type"], r["q_answer"], r["is_external"])   # 选择题把选项从题干里拆出来，详情里单独排版
    ref = answer_display(r["q_answer"], r["correct_answer"], r["ai_solution"], r["q_solution"])                # 参考答案：没有存文本时，从题库的标准答案里还原
    logs = (await db.execute(text("""SELECT method, result, stage_before, stage_after, mastery_before, mastery_after, created_at FROM wb_review_logs
        WHERE wrong_record_id = CAST(:rid AS uuid) ORDER BY created_at DESC LIMIT 20"""), {"rid": record_id})).mappings().all()
    stat = (await db.execute(text("""SELECT count(*) total, count(*) FILTER (WHERE result = 'correct') correct FROM wb_review_logs
        WHERE wrong_record_id = CAST(:rid AS uuid) AND method <> 'manual'"""), {"rid": record_id})).mappings().one()
    cause_logs = [dict(l) for l in (await db.execute(text("""SELECT l.trigger, l.cause_text, l.reason, l.new_source, l.created_at, o.label old_name, n.label new_name
        FROM wb_error_cause_logs l LEFT JOIN wb_error_causes o ON o.code = l.old_cause LEFT JOIN wb_error_causes n ON n.code = l.new_cause
        WHERE l.wrong_record_id = CAST(:rid AS uuid) ORDER BY l.created_at DESC, l.id DESC LIMIT 20"""), {"rid": record_id})).mappings().all()]
    # AI 建议只对学生自己选的错因出现（AI 判的错因由 AI 自己按规则更新，不需要学生拍板）
    suggestion = None
    if r["ai_suggest_cause"] and r["error_cause_source"] == "student" and r["ai_suggest_cause"] != r["error_cause"]:
        nm = (await db.execute(text("SELECT label FROM wb_error_causes WHERE code = :c AND is_active"), {"c": r["ai_suggest_cause"]})).scalar()
        if nm:
            suggestion = {"code": r["ai_suggest_cause"], "name": nm, "reason": r["ai_suggest_reason"]}
    d.update({"stem": spec["stem"], "options": spec["options"], "question_type": r["question_type"], "image": wrong_files.url(r["image_path"]), "figure": _figure(r), "student_answer": r["student_answer"],
              "correct_answer": ref["correct_answer"], "note": r["note"], "correct_streak": r["correct_streak"], "last_review_at": r["last_review_at"],
              "review_total": stat["total"], "review_correct": stat["correct"], "mastery_threshold": cfg["threshold"],
              "source_note": r["source_note"], "student_note": r["student_note"], "ai_solution": ref["ai_solution"], "solution_text": ref["solution_text"],   # 题库来源的错题：解析在 questions.solution，没有 AI 解答时用它
              "mastery_text": mastery_text(d["mastery_prob"], cfg["threshold"], r["review_stage"], r["review_status"]),
              "error_cause": {"code": r["error_cause"], "name": r["cause_label"], "power": r["ec_power"]} if r["error_cause"] else None,
              "error_cause_source": r["error_cause_source"], "error_cause_reason": r["error_cause_reason"], "error_cause_text": r["error_cause_text"],
              "cause_logs": cause_logs, "cause_suggestion": suggestion,
              "cause_options": await cause_options(db),
              "review_logs": [{**dict(l), "mastery_before": float(l["mastery_before"]), "mastery_after": float(l["mastery_after"])} for l in logs]})
    return d


async def cause_options(db: AsyncSession) -> list[dict]:
    rows = (await db.execute(text("SELECT code, label, power, description FROM wb_error_causes WHERE is_active ORDER BY sort_order, code"))).all()
    return [{"code": r[0], "name": r[1], "power": r[2], "desc": r[3]} for r in rows]


async def set_cause(db: AsyncSession, student_id: int, record_id: str, code: str | None, mode: str | None = None, custom_text: str | None = None) -> None:
    """学生在详情里改错因：从字典选 / 手写 / 不确定让 AI 判断。错因必填，不再支持「清空」（旧客户端传 null 当作「不确定」）。
    选择和手写记为 student 来源（AI 只能给建议，第三步）；「不确定」记为 ai 来源，交给 AI 以后判断。每次变更留痕。"""
    from app.services import wrong_cause_entry
    if mode is None and code is None and not custom_text:
        mode = "unsure"
    old = (await db.execute(text("SELECT error_cause, error_cause_source FROM wrong_answer_records WHERE id = CAST(:rid AS uuid) AND student_id = :s"),
                            {"rid": record_id, "s": student_id})).first()
    if not old:
        raise AppException("错题不存在", 404)
    codes = {c for c, _, _ in await wrong_cause_entry.active_causes(db)}
    try:
        choice = wrong_cause_entry.resolve_choice(mode, code, custom_text, None, codes)
    except ValueError as e:
        raise AppException(str(e))
    if choice["normalize"]:
        choice["cause"] = await wrong_cause_entry.normalize_text(db, choice["text"])
    await db.execute(text("""UPDATE wrong_answer_records SET error_cause = :c, error_cause_source = :src, error_cause_reason = NULL, error_cause_text = :t,
        ai_suggest_cause = NULL, ai_suggest_reason = NULL, ai_suggest_at = NULL, ai_suggest_ignored = NULL
        WHERE id = CAST(:rid AS uuid) AND student_id = :s"""), {"c": choice["cause"], "src": choice["source"], "t": choice["text"], "rid": record_id, "s": student_id})
    await wrong_cause_entry.log_change(db, record_id, (old[0], old[1]), (choice["cause"], choice["source"]), "student_edit", cause_text=choice["text"])


async def accept_suggestion(db: AsyncSession, student_id: int, record_id: str) -> None:
    """采纳 AI 对学生所选错因的修改建议：错因改成建议的那一项，记为学生自己确认的，留痕"""
    from app.services import wrong_cause_entry
    row = (await db.execute(text("SELECT error_cause, error_cause_source, ai_suggest_cause FROM wrong_answer_records WHERE id = CAST(:rid AS uuid) AND student_id = :s FOR UPDATE"),
                            {"rid": record_id, "s": student_id})).first()
    if not row:
        raise AppException("错题不存在", 404)
    if not row[2]:
        raise AppException("这条建议已经处理过了", 409)
    if row[2] not in {c for c, _, _ in await wrong_cause_entry.active_causes(db)}:
        raise AppException("建议的错因已不可用")
    await db.execute(text("""UPDATE wrong_answer_records SET error_cause = :c, error_cause_source = 'student', error_cause_reason = NULL, error_cause_text = NULL,
        ai_suggest_cause = NULL, ai_suggest_reason = NULL, ai_suggest_at = NULL, ai_suggest_ignored = NULL WHERE id = CAST(:rid AS uuid)"""), {"c": row[2], "rid": record_id})
    await wrong_cause_entry.log_change(db, record_id, (row[0], row[1]), (row[2], "student"), "suggest_accept")


async def ignore_suggestion(db: AsyncSession, student_id: int, record_id: str) -> None:
    """忽略 AI 建议：错因不变，记下忽略的那一项，之后不再重复建议"""
    res = await db.execute(text("""UPDATE wrong_answer_records SET ai_suggest_ignored = ai_suggest_cause, ai_suggest_cause = NULL, ai_suggest_reason = NULL, ai_suggest_at = NULL
        WHERE id = CAST(:rid AS uuid) AND student_id = :s AND ai_suggest_cause IS NOT NULL"""), {"rid": record_id, "s": student_id})
    if res.rowcount == 0:
        raise AppException("这条建议已经处理过了", 409)


async def update_note(db: AsyncSession, student_id: int, record_id: str, note: str | None) -> None:
    note = (note or "").strip() or None
    if note and len(note) > 500:
        raise AppException("笔记不能超过 500 字")
    res = await db.execute(text("UPDATE wrong_answer_records SET note = :n WHERE id = CAST(:rid AS uuid) AND student_id = :s"), {"n": note, "rid": record_id, "s": student_id})
    if res.rowcount == 0:
        raise AppException("错题不存在", 404)


async def review_today(db: AsyncSession, student_id: int, subject_code: str | None) -> dict:
    """今日复习队列。不下发标准答案 / AI 解答（先答后看，docs 11 §6.1）；答案要走 review/{id}/reveal"""
    from app.services.wrong_review import input_spec   # 延迟导入：wrong_review 反过来用本模块的 mastery_text
    cfg = await wrong_book_config.load(db)
    sf, sp = await _subject_filter(db, subject_code)
    p = {"sid": student_id, "now": datetime.now(UTC), **sp}
    total = (await db.execute(text(f"SELECT count(*) {BASE_FROM} AND {DUE}{sf}"), p)).scalar_one()
    rows = (await db.execute(text(f"""{SELECT_COLS}, x.image_path, x.has_figure, x.figure_status, x.figure_path, q.figure_path q_figure_path, COALESCE(q.question_type, x.question_type) question_type, q.answer q_answer, r.external_item_id IS NOT NULL is_external
        {BASE_FROM} AND {DUE}{sf} ORDER BY r.next_review_at ASC, r.mastery_prob ASC LIMIT :cap"""), {**p, "cap": cfg["daily_review_cap"]})).mappings().all()
    names = await _kp_names(db, {i for r in rows for i in (r["kps"] or []) if isinstance(i, int)})
    now = datetime.now(UTC)
    items = [{**_row(dict(r), names, now), **input_spec(r["stem"] or "", r["question_type"], r["q_answer"], r["is_external"]), "image": wrong_files.url(r["image_path"]), "figure": _figure(r)} for r in rows]
    return {"total": min(total, cfg["daily_review_cap"]), "items": items}


async def submit_review(db: AsyncSession, student_id: int, record_id: str, result: str) -> dict:
    if result not in ("correct", "wrong", "unknown"):
        raise AppException("结果只能是 correct / wrong / unknown")
    rec = (await db.execute(select(WrongAnswerRecord).where(WrongAnswerRecord.id == record_id, WrongAnswerRecord.student_id == student_id).with_for_update())).scalar_one_or_none()
    if not rec:
        raise AppException("错题不存在", 404)
    cfg = await wrong_book_config.load(db)
    now = datetime.now(UTC)
    before = wrong_mastery.state_from_row(rec)
    after = wrong_mastery.apply_result(before, result, now, threshold=cfg["threshold"], intervals=cfg["intervals"])
    wrong_mastery.write_state(rec, after, now)
    await db.execute(text("""INSERT INTO wb_review_logs (student_id, wrong_record_id, method, result, stage_before, stage_after, mastery_before, mastery_after)
        VALUES (:s, CAST(:r AS uuid), 'review', :res, :sb, :sa, :mb, :ma)"""),
                     {"s": student_id, "r": record_id, "res": result, "sb": before.stage, "sa": after.stage, "mb": round(before.mastery, 3), "ma": round(after.mastery, 3)})
    return {"mastery_before": round(before.mastery, 3), "mastery_after": round(after.mastery, 3), "stage_before": before.stage, "stage_after": after.stage,
            "status": "mastered" if after.status == wrong_mastery.MASTERED else "pending", "next_review_at": after.next_review_at,
            "mastery_text": mastery_text(after.mastery, cfg["threshold"], after.stage, after.status)}
