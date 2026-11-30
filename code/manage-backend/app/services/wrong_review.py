"""今日复习：作答、查看答案、AI 判不了后的自评（docs 11）

同一道错题同一天（Asia/Shanghai）只有一个「结果事件」：提交作答，或没提交就查看答案。
结果事件之后：再提交 / 再自评 → WB-016；再查看答案 → 只展示答案，不再改轮次和掌握度。
轮次与掌握度的变化沿用 wrong_mastery.apply_result，这里只负责把「判分结果」映射成 correct / wrong / unknown。
"""
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.student import WrongAnswerRecord
from app.services import answer_judge as aj
from app.services import wrong_book_config, wrong_mastery, wrong_review_judge as judge
from app.services.wrong_book_query import mastery_text

SELF_CHECK_TTL = timedelta(minutes=30)
TODAY_SQL = "(created_at AT TIME ZONE 'Asia/Shanghai')::date = (NOW() AT TIME ZONE 'Asia/Shanghai')::date"


# ── 题目展示规格（纯函数）──
def input_spec(stem: str, question_type: str | None, answer: dict | None, is_external: bool) -> dict:
    """前端答题区规格：answer_mode = single / multiple / judge / blank / text；选项能从题干拆出时返回纯题干 + 选项"""
    qt = (question_type or (answer or {}).get("type") or "").upper()
    spec = {"answer_mode": "text", "stem": stem, "options": None, "blank_count": None}
    if is_external:
        return spec
    if qt in (aj.SINGLE_CHOICE, aj.MULTIPLE_CHOICE):
        pure, options = aj.split_stem_options(stem)
        if options:
            spec.update(answer_mode="single" if qt == aj.SINGLE_CHOICE else "multiple", stem=pure, options=options)
    elif qt == aj.TRUE_FALSE:
        spec["answer_mode"] = "judge"
    elif qt == aj.FILL_BLANK:
        correct = (answer or {}).get("correct")
        n = len(correct) if isinstance(correct, list) else 0
        spec.update(answer_mode="blank", blank_count=n if n > 0 else 1)
    return spec


def answer_display(answer: dict | None, correct_answer: str | None, ai_solution: dict | None, solution_text: str | None = None) -> dict:
    """查看答案时返回的内容：{correct_answer: 文本, ai_solution: {steps, answer, pitfalls} | None, solution_text: 题库解析 | None}
    题库来源的错题没有 AI 解答，解析在 questions.solution；有 AI 解答时前端优先展示 AI 解答"""
    text_answer = (correct_answer or "").strip() or None
    solution = ai_solution
    if answer:
        t = str(answer.get("type", "")).upper()
        c = answer.get("correct")
        if t == aj.TRUE_FALSE and isinstance(c, bool):
            text_answer = text_answer or ("对" if c else "错")
        elif t == aj.FILL_BLANK and isinstance(c, list):
            text_answer = text_answer or "、".join(str(x) for x in c)
        elif t == aj.MULTIPLE_CHOICE and isinstance(c, list):
            text_answer = text_answer or "".join(str(x) for x in c)
        elif t == aj.SINGLE_CHOICE and c:
            text_answer = text_answer or str(c)
        elif t == aj.APPLICATION:
            text_answer = text_answer or (str(answer["final_answer"]) if answer.get("final_answer") else None)
            if not solution and isinstance(answer.get("key_steps"), list):
                solution = {"steps": answer["key_steps"], "answer": answer.get("final_answer") or "", "pitfalls": [], "diagnosis": None, "power_view": None}
    return {"correct_answer": text_answer, "ai_solution": solution, "solution_text": (solution_text or "").strip() or None}


# ── 数据库 ──
async def _lock(db: AsyncSession, student_id: int, record_id: str) -> WrongAnswerRecord:
    rec = (await db.execute(select(WrongAnswerRecord).where(WrongAnswerRecord.id == record_id, WrongAnswerRecord.student_id == student_id).with_for_update())).scalar_one_or_none()
    if not rec:
        raise AppException("错题不存在", 404, "WB-006")
    return rec


async def _context(db: AsyncSession, record_id: str) -> dict:
    r = (await db.execute(text("""SELECT r.correct_answer, r.external_item_id IS NOT NULL is_external,
            COALESCE(q.stem, x.stem_text) stem, COALESCE(q.question_type, x.question_type) question_type, q.answer q_answer, x.ai_solution, q.solution q_solution
        FROM wrong_answer_records r LEFT JOIN questions q ON q.id = r.question_id LEFT JOIN wb_external_items x ON x.id = r.external_item_id
        WHERE r.id = CAST(:rid AS uuid)"""), {"rid": record_id})).mappings().one()
    return dict(r)


async def _today_event(db: AsyncSession, record_id: str):
    return (await db.execute(text(f"""SELECT id, result, viewed_answer FROM wb_review_logs
        WHERE wrong_record_id = CAST(:rid AS uuid) AND method = 'review' AND {TODAY_SQL} ORDER BY created_at DESC LIMIT 1"""), {"rid": record_id})).mappings().first()


async def _pending(db: AsyncSession, record_id: str):
    row = (await db.execute(text("SELECT student_answer, ai_reason, created_at FROM wb_review_pending_checks WHERE wrong_record_id = CAST(:rid AS uuid)"), {"rid": record_id})).mappings().first()
    if row and datetime.now(UTC) - row["created_at"] > SELF_CHECK_TTL:
        return None
    return row


async def _apply(db: AsyncSession, rec: WrongAnswerRecord, student_id: int, result: str, *, student_answer=None, judged_by: str | None, ai_reason: str | None = None, viewed: bool = False) -> dict:
    cfg = await wrong_book_config.load(db)
    now = datetime.now(UTC)
    before = wrong_mastery.state_from_row(rec)
    after = wrong_mastery.apply_result(before, result, now, threshold=cfg["threshold"], intervals=cfg["intervals"])
    wrong_mastery.write_state(rec, after, now)
    await db.execute(text("""INSERT INTO wb_review_logs (student_id, wrong_record_id, method, result, stage_before, stage_after, mastery_before, mastery_after,
            student_answer, judged_by, ai_reason, viewed_answer)
        VALUES (:s, CAST(:r AS uuid), 'review', :res, :sb, :sa, :mb, :ma, CAST(:ans AS jsonb), :by, :why, :v)"""),
                     {"s": student_id, "r": str(rec.id), "res": result, "sb": before.stage, "sa": after.stage, "mb": round(before.mastery, 3), "ma": round(after.mastery, 3),
                      "ans": json.dumps(student_answer, ensure_ascii=False) if student_answer is not None else None, "by": judged_by, "why": ai_reason, "v": viewed})
    await db.execute(text("DELETE FROM wb_review_pending_checks WHERE wrong_record_id = CAST(:r AS uuid)"), {"r": str(rec.id)})
    return {"mastery_before": round(before.mastery, 3), "mastery_after": round(after.mastery, 3), "stage_before": before.stage, "stage_after": after.stage,
            "status": "mastered" if after.status == wrong_mastery.MASTERED else "pending", "next_review_at": after.next_review_at,
            "mastery_text": mastery_text(after.mastery, cfg["threshold"], after.stage, after.status)}


def _already() -> AppException:
    return AppException("这道题今天已经复习过了", 409, "WB-016")


# ── 三个动作 ──
async def submit(db: AsyncSession, student_id: int, record_id: str, student_answer: str | None, student_answers: list[str] | None, final_answer: str | None) -> dict:
    rec = await _lock(db, student_id, record_id)
    if await _today_event(db, record_id):
        raise _already()
    ctx = await _context(db, record_id)
    qt = ctx["question_type"]
    if judge.answer_is_empty(qt, student_answer, student_answers) and not (final_answer or "").strip():
        raise AppException("先写下你的答案再提交", 400, "WB-018")
    stored = judge.stored_answer(student_answer, student_answers)
    if final_answer and final_answer.strip():
        stored = {"text": stored, "final_answer": final_answer.strip()} if stored else final_answer.strip()

    if judge.judge_mode(qt, ctx["is_external"]) == "rule":
        ok, by, reason = judge.rule_judge(ctx["q_answer"], qt, student_answer, student_answers), "rule", None
    else:
        text_for_ai = "\n".join(p for p in ((student_answer or "").strip(), f"最终答案：{final_answer.strip()}" if final_answer and final_answer.strip() else "") if p)
        ref = judge.reference_text(ctx["q_answer"], ctx["correct_answer"], ctx["ai_solution"])
        verdict = await judge.ai_judge(ctx["stem"] or "", ref, text_for_ai)
        if verdict is None:   # AI 判不了：展示答案，让孩子自评（不算「查看答案」）
            await db.execute(text("""INSERT INTO wb_review_pending_checks (wrong_record_id, student_id, student_answer) VALUES (CAST(:r AS uuid), :s, CAST(:a AS jsonb))
                ON CONFLICT (wrong_record_id) DO UPDATE SET student_answer = EXCLUDED.student_answer, created_at = now()"""),
                             {"r": record_id, "s": student_id, "a": json.dumps(stored, ensure_ascii=False)})
            return {"judged": "need_self_check", "judged_by": None, **answer_display(ctx["q_answer"], ctx["correct_answer"], ctx["ai_solution"], ctx["q_solution"])}
        ok, by, reason = verdict[0] == "correct", "ai", verdict[1]

    out = await _apply(db, rec, student_id, "correct" if ok else "wrong", student_answer=stored, judged_by=by, ai_reason=reason)
    return {"judged": "correct" if ok else "wrong", "judged_by": by, "ai_reason": reason, **out}


async def reveal(db: AsyncSession, student_id: int, record_id: str) -> dict:
    rec = await _lock(db, student_id, record_id)
    ctx = await _context(db, record_id)
    shown = answer_display(ctx["q_answer"], ctx["correct_answer"], ctx["ai_solution"], ctx["q_solution"])
    ev = await _today_event(db, record_id)
    if ev:   # 提交之后再看：只是查看，不改任何状态
        if not ev["viewed_answer"]:
            await db.execute(text("UPDATE wb_review_logs SET viewed_answer = TRUE WHERE id = :i"), {"i": ev["id"]})
        return {"penalized": False, **shown}
    if await _pending(db, record_id):   # AI 判不了时答案已经给过了，仍等自评，不扣分
        return {"penalized": False, **shown}
    out = await _apply(db, rec, student_id, "unknown", judged_by=None, viewed=True)
    return {"penalized": True, **out, **shown}


async def self_judge(db: AsyncSession, student_id: int, record_id: str, result: str) -> dict:
    if result not in ("correct", "wrong"):
        raise AppException("结果只能是 correct / wrong")
    rec = await _lock(db, student_id, record_id)
    if await _today_event(db, record_id):
        raise _already()
    pend = await _pending(db, record_id)
    if not pend:
        raise AppException("请先提交答案", 400, "WB-017")
    out = await _apply(db, rec, student_id, result, student_answer=pend["student_answer"], judged_by="self", ai_reason=pend["ai_reason"], viewed=True)
    return {"judged": result, "judged_by": "self", **out}
