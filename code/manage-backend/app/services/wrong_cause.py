"""错题本：平台训练错题的 AI 错因判断。

学生在训练里答错入本时，后台异步让大模型从「错因字典」里选一个错因（五力由字典映射，AI 只给错因代码，07 §17.3.2）；
老错题用 backfill 一次性补全。规则：
- 只在错因为空时判断；学生自己选过 / 主动清空过（error_cause_source = 'student'）的永远不被 AI 覆盖；
- 把握不大（置信度低于阈值）就不标——宁缺毋滥，比标错好；
- 失败不影响答题：记日志，错因留空，下次答错或补全时再试。
纯函数（build_messages / parse_result / can_overwrite / needs_diagnosis）可单测；其余是数据库和后台任务。
"""
import asyncio
import json
import re
from collections.abc import Awaitable, Callable

from loguru import logger
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import llm
from app.core.database import AsyncSessionLocal

REASON_MAX = 80
# 错因判断的最低置信度：训练题多是选择 / 填空，只能看到选项，模型的把握普遍在 0.5~0.7；0.55 以下宁可不标。学生看得到「AI 判断」标记和依据，也能自己改
MIN_CONFIDENCE = 0.55

SYSTEM = """你是一名{grade}{subject}老师，正在判断学生做错这道题的原因。请只输出一个 JSON 对象，不要任何多余文字。
字段：
- cause：错因代码，只能从下面选一个：
{causes}
- reason：一句话说明判断依据（不超过 60 字，口吻平和，不要批评学生，不要出现「弱」「差」「笨」）
- confidence：你对这个判断的把握，0 到 1 的小数
判断要依据题目、标准答案和学生的作答；信息不足以判断时请把 confidence 降低到 0.5 以下，不要编造学生没做过的步骤。"""


def build_messages(subject: str, grade: str, content: str, causes: list[tuple[str, str, str]]) -> list[dict]:
    """content 是已经拼好的「题目 + 标准答案 + 学生作答」文字（复用 training_analysis.build_user_content）"""
    if not (content or "").strip():
        raise ValueError("缺少题目内容")
    lines = "\n".join(f"  - {code}（{label}）：{desc}" if desc else f"  - {code}（{label}）" for code, label, desc in causes)
    return [{"role": "system", "content": SYSTEM.format(subject=subject, grade=grade, causes=lines)}, {"role": "user", "content": content}]


def _extract_json(raw: str) -> dict | None:
    t = (raw or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if fence:
        t = fence.group(1).strip()
    if not t.startswith("{"):
        i, j = t.find("{"), t.rfind("}")
        if i < 0 or j <= i:
            return None
        t = t[i:j + 1]
    try:
        d = json.loads(t)
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def parse_result(raw: str, valid_codes: set[str], min_confidence: float) -> dict | None:
    """解析并约束大模型输出；错因不在字典里、置信度不足或格式不对一律返回 None（不标）"""
    d = _extract_json(raw)
    if not d:
        return None
    cause = d.get("cause")
    conf = d.get("confidence")
    if cause not in valid_codes or isinstance(conf, bool) or not isinstance(conf, (int, float)):
        return None
    conf = min(1.0, max(0.0, float(conf)))
    if conf < min_confidence:
        return None
    reason = d.get("reason")
    reason = reason.strip()[:REASON_MAX] or None if isinstance(reason, str) else None
    return {"cause": cause, "reason": reason, "confidence": conf}


def can_overwrite(source: str | None) -> bool:
    """学生自己选 / 清空过的错因，AI 不能覆盖"""
    return source != "student"


def needs_diagnosis(error_cause: str | None, source: str | None) -> bool:
    return not error_cause and can_overwrite(source)


# ── 数据库 ──
async def _causes(db: AsyncSession) -> list[tuple[str, str, str]]:
    rows = (await db.execute(text("SELECT code, label, description FROM wb_error_causes WHERE is_active ORDER BY sort_order, code"))).all()
    return [(r[0], r[1], r[2] or "") for r in rows]


async def diagnose_record(record_id: str, call: Callable[[list[dict]], Awaitable[dict]] | None = None, db: AsyncSession | None = None) -> str:
    """判断一条平台训练错题的错因并写回；返回结果：'set' 已写入 / 'skip' 不需要或不能判断 / 'fail' 调用失败。
    不传 db 时自己开会话（后台任务）；call 可注入假的大模型调用（测试用）：async (messages) -> {"text": ...}"""
    if db is None:
        async with AsyncSessionLocal() as own:
            return await diagnose_record(record_id, call, own)
    from sqlalchemy import select

    from app.models.question import Question
    from app.services.training_analysis import build_user_content

    row = (await db.execute(text("""
        SELECT r.question_id, r.student_answer, r.error_cause, r.error_cause_source, st.grade grade_code
        FROM wrong_answer_records r JOIN students st ON st.id = r.student_id
        WHERE r.id = CAST(:r AS uuid) AND r.question_id IS NOT NULL"""), {"r": record_id})).mappings().first()
    if not row or not needs_diagnosis(row["error_cause"], row["error_cause_source"]):
        return "skip"
    try:
        q = (await db.execute(select(Question).where(Question.id == row["question_id"]))).scalar_one_or_none()
        if not q:
            return "skip"
        meta = (await db.execute(text("SELECT s.name subject, g.name grade FROM subjects s LEFT JOIN grades g ON g.subject_id = s.id AND g.code = :g WHERE s.id = :sid"),
                                 {"g": row["grade_code"], "sid": q.subject_id})).mappings().first()
        causes = await _causes(db)
        messages = build_messages((meta or {}).get("subject") or "", (meta or {}).get("grade") or "", build_user_content(q, row["student_answer"], False), causes)
        # 推理模型先思考再作答：max_tokens 给少了会只剩思考过程、没有 JSON，所以给足 2500
        do_call = call or (lambda m: llm.chat_messages(m, max_tokens=2500, temperature=0.2))
        res = await asyncio.wait_for(do_call(messages), timeout=60)
        out = parse_result(res["text"], {c for c, _, _ in causes}, MIN_CONFIDENCE)
    except Exception as e:      # noqa: BLE001  不能影响答题：记日志，错因留空
        logger.warning("错因判断失败 record={} err={!r}", record_id, e)
        return "fail"
    if not out:
        return "skip"
    # 条件更新：判断期间学生若刚好改过，不覆盖
    res_u = await db.execute(text("""
        UPDATE wrong_answer_records SET error_cause = :c, error_cause_reason = :why, error_cause_source = 'ai'
        WHERE id = CAST(:r AS uuid) AND (error_cause IS NULL OR error_cause = '') AND error_cause_source IS DISTINCT FROM 'student'"""),
                             {"c": out["cause"], "why": out["reason"], "r": record_id})
    if res_u.rowcount:
        from app.services.wrong_cause_entry import log_change   # 延迟导入：wrong_cause_entry 依赖本模块的 JSON 解析
        await log_change(db, record_id, (None, row["error_cause_source"]), (out["cause"], "ai"), "ai_training", reason=out["reason"])
    await db.commit()
    return "set" if res_u.rowcount else "skip"


async def backfill(limit: int = 50, student_id: int | None = None, concurrency: int = 3,
                   call: Callable[[list[dict]], Awaitable[dict]] | None = None) -> dict:
    """老错题补全：找平台训练产生、错因为空且学生没改过的记录，按 limit 条逐批判断。返回统计 {total, set, skip, fail}"""
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(text("""
            SELECT id::text FROM wrong_answer_records
            WHERE external_item_id IS NULL AND question_id IS NOT NULL AND (error_cause IS NULL OR error_cause = '') AND error_cause_source IS DISTINCT FROM 'student'
              AND (CAST(:sid AS bigint) IS NULL OR student_id = :sid)
            ORDER BY created_at DESC LIMIT :lim"""), {"sid": student_id, "lim": limit})).all()
    ids = [r[0] for r in rows]
    stats = {"total": len(ids), "set": 0, "skip": 0, "fail": 0}
    sem = asyncio.Semaphore(max(1, concurrency))

    async def one(i: str):
        async with sem:
            stats[await diagnose_record(i, call)] += 1

    await asyncio.gather(*(one(i) for i in ids))
    logger.info("错因补全：{}", stats)
    return stats
