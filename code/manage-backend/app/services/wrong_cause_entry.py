"""错题本：录入 / 详情里选择错因的规则（纯函数可单测）+ 手写错因归并 + 变更记录。

学生选错因有三种方式（交互见 docs 10 §错因）：
- pick   从错因字典下拉里选一项；
- custom 手写自己的话：AI 归并到字典里最接近的一项（用于五力归因与统计），原话原样保留；归并不了就只留原话；
- unsure 「不确定，让 AI 判断」：算已填；先用识别时 AI 给的建议（如有），之后复习做错时 AI 继续判断。
学生选 pick / custom 记为 student 来源；unsure 记为 ai 来源（AI 以后可以更新）。
"""
import asyncio
from collections.abc import Awaitable, Callable

from loguru import logger
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import llm
from app.services.wrong_cause import _extract_json

MODES = ("pick", "custom", "unsure")
TEXT_MIN, TEXT_MAX = 2, 100
NORMALIZE_MIN_CONFIDENCE = 0.6
NORMALIZE_TIMEOUT = 15


def resolve_choice(mode: str | None, code: str | None, custom_text: str | None, ai_suggest: str | None, valid_codes: set[str]) -> dict:
    """把学生的选择落成 {cause, source, text, normalize}；缺失或不合法抛 ValueError（错因必填）。
    mode 不传时按旧接口兼容：给了 code 就当 pick，否则算没填。"""
    if mode is None:
        mode = "pick" if code else None
    if mode not in MODES:
        raise ValueError("请选择错因")
    if mode == "pick":
        if not code:
            raise ValueError("请选择错因")
        if code not in valid_codes:
            raise ValueError("错因不存在")
        return {"cause": code, "source": "student", "text": None, "normalize": False}
    if mode == "custom":
        t = (custom_text or "").strip()
        if len(t) < TEXT_MIN:
            raise ValueError(f"手写的错因至少 {TEXT_MIN} 个字")
        if len(t) > TEXT_MAX:
            raise ValueError(f"手写的错因不能超过 {TEXT_MAX} 字")
        return {"cause": None, "source": "student", "text": t, "normalize": True}
    # unsure
    return {"cause": ai_suggest if ai_suggest in valid_codes else None, "source": "ai", "text": None, "normalize": False}


NORMALIZE_SYSTEM = """你是一名老师。学生用自己的话写了做错这道题的原因，请把它归到下面最接近的一个错因。请只输出一个 JSON 对象，不要任何多余文字。
字段：
- cause：错因代码，只能从下面选一个；都不接近时填 null
{causes}
- confidence：你对这个归类的把握，0 到 1 的小数
只根据学生写的话判断，不要编造。"""


def build_normalize_messages(student_text: str, causes: list[tuple[str, str, str]]) -> list[dict]:
    if not (student_text or "").strip():
        raise ValueError("缺少错因文字")
    lines = "\n".join(f"  - {c}（{l}）：{d}" if d else f"  - {c}（{l}）" for c, l, d in causes)
    return [{"role": "system", "content": NORMALIZE_SYSTEM.format(causes=lines)}, {"role": "user", "content": student_text.strip()}]


def parse_normalized(raw: str, valid_codes: set[str], min_confidence: float = NORMALIZE_MIN_CONFIDENCE) -> str | None:
    d = _extract_json(raw)
    if not d:
        return None
    cause, conf = d.get("cause"), d.get("confidence")
    if cause not in valid_codes or isinstance(conf, bool) or not isinstance(conf, (int, float)) or float(conf) < min_confidence:
        return None
    return cause


# ── 数据库 / 大模型 ──
async def active_causes(db: AsyncSession) -> list[tuple[str, str, str]]:
    rows = (await db.execute(text("SELECT code, label, description FROM wb_error_causes WHERE is_active ORDER BY sort_order, code"))).all()
    return [(r[0], r[1], r[2] or "") for r in rows]


async def normalize_text(db: AsyncSession, student_text: str, call: Callable[[list[dict]], Awaitable[dict]] | None = None) -> str | None:
    """手写错因 → 字典里的错因代码；失败 / 把握不足 / 没配大模型都返回 None（只留原话，不影响录入）"""
    try:
        causes = await active_causes(db)
        do_call = call or (lambda m: llm.chat_messages(m, max_tokens=800, temperature=0.1))
        res = await asyncio.wait_for(do_call(build_normalize_messages(student_text, causes)), timeout=NORMALIZE_TIMEOUT)
        return parse_normalized(res["text"], {c for c, _, _ in causes})
    except Exception as e:      # noqa: BLE001
        logger.warning("手写错因归并失败 text={!r} err={!r}", student_text[:30], e)
        return None


async def log_change(db: AsyncSession, record_id: str, old: tuple[str | None, str | None], new: tuple[str | None, str | None],
                     trigger: str, cause_text: str | None = None, reason: str | None = None) -> None:
    """记一条错因变更；(错因, 来源) 没变且没有手写原话时不记"""
    if old == new and not cause_text:
        return
    await db.execute(text("""INSERT INTO wb_error_cause_logs (wrong_record_id, old_cause, new_cause, old_source, new_source, cause_text, reason, trigger)
        VALUES (CAST(:r AS uuid), :oc, :nc, :os, :ns, :t, :why, :trg)"""),
                     {"r": record_id, "oc": old[0], "nc": new[0], "os": old[1], "ns": new[1], "t": cause_text, "why": (reason or None) and reason[:200], "trg": trigger})


