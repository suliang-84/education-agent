"""错题本：复习 / 练习做错后，AI 继续判断错因（docs 10 §错因，第二步）。

触发：今日复习或举一反三里结果为「做错 / 不会」；后台异步，失败不影响答题；每道错题每天最多重判一次。
处理（decide，纯函数）：
- 新判断和当前错因一致 → 保持，清掉待定建议；
- 当前错因是 AI 判的（含「不确定」还没有错因）：没有错因时把握 ≥ 0.55 就写入；已有错因时，要把握 ≥ 0.8，
  或者连续两次都指向同一个新错因，才改（防止来回跳）；不够就存成待定建议；
- 当前错因是学生自己选的：AI 不直接改，把握 ≥ 0.6 时存成建议，等学生采纳或忽略（第三步的界面）。
每次改动写一条 wb_error_cause_logs（trigger = ai_review）。
"""
import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from loguru import logger
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import llm
from app.core.database import AsyncSessionLocal
from app.services import wrong_cause as wc
from app.services.wrong_cause_entry import active_causes, log_change

SET_MIN = 0.55            # 没有错因时，写入的最低把握
SWITCH_MIN = 0.8          # 已有 AI 错因时，一次就改的把握
SUGGEST_MIN = 0.6         # 学生选的错因，存成建议的最低把握
MAX_ATTEMPTS = 3          # 给 AI 看最近几次做错的作答
TZ = ZoneInfo("Asia/Shanghai")


def decide(current: str | None, source: str | None, pending: str | None, new: str | None, confidence: float) -> str:
    """返回 'none' 不动 / 'keep' 一致（清掉待定）/ 'apply' 直接写入 / 'suggest' 存成待定建议"""
    if not new:
        return "none"
    if new == current:
        return "keep"
    if source == "student":
        return "suggest" if confidence >= SUGGEST_MIN else "none"
    if not current:
        return "apply" if confidence >= SET_MIN else "none"
    if confidence >= SWITCH_MIN or pending == new:
        return "apply"
    return "suggest" if confidence >= SUGGEST_MIN else "none"


def answer_text(v) -> str:
    """复习记录里存的作答：字符串 / 数组 / {text, final_answer}"""
    if v is None:
        return ""
    if isinstance(v, str):
        return v.strip()
    if isinstance(v, list):
        return " / ".join(str(x).strip() for x in v if str(x).strip())
    if isinstance(v, dict):
        return " ".join(p for p in (answer_text(v.get("text")), f"最终答案：{answer_text(v.get('final_answer'))}" if v.get("final_answer") else "") if p)
    return str(v)


METHOD_LABEL = {"review": "今日复习", "practice": "举一反三", "training": "平台训练", "paper": "线下回录"}
RESULT_LABEL = {"wrong": "做错", "unknown": "不会做"}


def build_content(base: str, current_label: str | None, attempts: list[dict]) -> str:
    """在「题目 + 标准答案 + 学生作答」后面补：当前错因 + 最近几次做错的情况，让 AI 看到趋势而不只是这一次"""
    lines = [base]
    lines.append(f"【当前认定的错因】{current_label or '暂无'}")
    rows = [f"- {METHOD_LABEL.get(a['method'], a['method'])}{RESULT_LABEL.get(a['result'], '')}：{answer_text(a['student_answer']) or '（未作答）'}" for a in attempts]
    if rows:
        lines.append("【最近几次做错的作答（新 → 旧）】\n" + "\n".join(rows))
    lines.append("请综合这些作答判断这位学生主要错在哪一类；如果当前认定的错因仍然合理，就选它。")
    return "\n".join(lines)


async def _claim(db: AsyncSession, record_id: str) -> dict | None:
    """每天最多重判一次：原子占位，抢到才继续。返回当前状态；没抢到 / 记录不存在返回 None"""
    today = datetime.now(TZ).date()
    row = (await db.execute(text("""
        UPDATE wrong_answer_records SET error_cause_checked_at = now()
        WHERE id = CAST(:r AS uuid) AND (error_cause_checked_at IS NULL OR (error_cause_checked_at AT TIME ZONE 'Asia/Shanghai')::date < :today)
        RETURNING student_id, question_id, external_item_id::text external_item_id, error_cause, error_cause_source, ai_suggest_cause, ai_suggest_ignored, student_answer, correct_answer"""),
                              {"r": record_id, "today": today})).mappings().first()
    return dict(row) if row else None


async def _question_content(db: AsyncSession, rec: dict) -> tuple[str, str, str] | None:
    """返回 (题目文字块, 学科名, 年级名)；找不到题返回 None"""
    from app.models.question import Question
    from app.services.training_analysis import build_user_content

    meta_sql = text("SELECT s.name subject, g.name grade FROM subjects s LEFT JOIN grades g ON g.subject_id = s.id AND g.code = :g WHERE s.id = :sid")
    grade_code = (await db.execute(text("SELECT grade FROM students WHERE id = :s"), {"s": rec["student_id"]})).scalar()
    if rec["question_id"]:
        q = (await db.execute(select(Question).where(Question.id == rec["question_id"]))).scalar_one_or_none()
        if not q:
            return None
        meta = (await db.execute(meta_sql, {"g": grade_code, "sid": q.subject_id})).mappings().first() or {}
        return build_user_content(q, None, False).rsplit("【学生作答】", 1)[0].rstrip(), meta.get("subject") or "", meta.get("grade") or ""
    x = (await db.execute(text("SELECT stem_text, answer_text, solution, subject_id FROM wb_external_items WHERE id = CAST(:i AS uuid)"), {"i": rec["external_item_id"]})).mappings().first()
    if not x:
        return None
    meta = (await db.execute(meta_sql, {"g": grade_code, "sid": x["subject_id"]})).mappings().first() or {}
    parts = [f"【题目】{x['stem_text']}"] + ([f"【标准答案】{x['answer_text']}"] if x["answer_text"] else []) + ([f"【参考解析】{x['solution']}"] if x["solution"] else [])
    return "\n".join(parts), meta.get("subject") or "", meta.get("grade") or ""


async def reconsider(record_id: str, call: Callable[[list[dict]], Awaitable[dict]] | None = None, db: AsyncSession | None = None) -> str:
    """复习 / 练习做错后重判一条错题的错因。返回：'apply' 已改 / 'suggest' 存了建议 / 'keep' 一致 / 'none' 没有结论或不需要 / 'limit' 今天判过了 / 'fail' 调用失败。
    不传 db 时自己开会话（后台任务）；call 可注入假的大模型调用（测试用）"""
    if db is None:
        async with AsyncSessionLocal() as own:
            return await reconsider(record_id, call, own)
    rec = await _claim(db, record_id)
    await db.commit()          # 占位立刻提交：后面失败也算今天判过，避免失败后反复调用
    if not rec:
        return "limit"
    try:
        base = await _question_content(db, rec)
        if not base:
            return "none"
        content, subject, grade = base
        attempts = [dict(r) for r in (await db.execute(text("""SELECT method, result, student_answer FROM wb_review_logs
            WHERE wrong_record_id = CAST(:r AS uuid) AND result IN ('wrong', 'unknown') AND method <> 'manual'
            ORDER BY created_at DESC LIMIT :n"""), {"r": record_id, "n": MAX_ATTEMPTS})).mappings().all()]
        causes = await active_causes(db)
        labels = {c: l for c, l, _ in causes}
        messages = wc.build_messages(subject, grade, build_content(content, labels.get(rec["error_cause"]), attempts), causes)
        do_call = call or (lambda m: llm.chat_messages(m, max_tokens=2500, temperature=0.2))
        res = await asyncio.wait_for(do_call(messages), timeout=60)
        out = wc.parse_result(res["text"], set(labels), min(SET_MIN, SUGGEST_MIN))   # 取最低线，具体写入 / 建议看 decide
    except Exception as e:      # noqa: BLE001  不能影响答题：记日志
        logger.warning("复习后错因重判失败 record={} err={!r}", record_id, e)
        return "fail"
    if not out:
        return "none"
    action = decide(rec["error_cause"], rec["error_cause_source"], rec["ai_suggest_cause"], out["cause"], out["confidence"])
    if action == "suggest" and out["cause"] == rec["ai_suggest_ignored"]:
        action = "none"       # 学生已经忽略过这条建议，不再重复打扰
    old = (rec["error_cause"], rec["error_cause_source"])
    # 条件更新：重判期间学生若改过错因，不覆盖
    guard = "error_cause IS NOT DISTINCT FROM :oc AND error_cause_source IS NOT DISTINCT FROM :os"
    p = {"r": record_id, "oc": old[0], "os": old[1], "c": out["cause"], "why": out["reason"]}
    if action == "apply":
        n = (await db.execute(text(f"""UPDATE wrong_answer_records SET error_cause = :c, error_cause_source = 'ai', error_cause_reason = :why, error_cause_text = NULL,
            ai_suggest_cause = NULL, ai_suggest_reason = NULL, ai_suggest_at = NULL WHERE id = CAST(:r AS uuid) AND {guard}"""), p)).rowcount
        if n:
            await log_change(db, record_id, old, (out["cause"], "ai"), "ai_review", reason=out["reason"])
        action = "apply" if n else "none"
    elif action == "suggest":
        await db.execute(text(f"""UPDATE wrong_answer_records SET ai_suggest_cause = :c, ai_suggest_reason = :why, ai_suggest_at = now()
            WHERE id = CAST(:r AS uuid) AND {guard}"""), p)
    elif action == "keep":
        await db.execute(text("UPDATE wrong_answer_records SET ai_suggest_cause = NULL, ai_suggest_reason = NULL, ai_suggest_at = NULL WHERE id = CAST(:r AS uuid)"), {"r": record_id})
    await db.commit()
    return action


