"""AI 创建实验：管理员用对话让 AI 生成 / 修改实验规格（docs 12 §15）。

流程：管理员发一句话 → 提示词（框架说明 + 当前规格 + 最近几轮对话）→ 大模型 → 解析出整份规格或 JSON Patch →
结构校验 → 写成一个新版本（旧版本保留）。「表达式合法 / 数值稳定」的框架自检在前端预览页里完成，结果再回写（lab_service.record_check）。
省 token：AI 只输出规格而不是代码；改稿只发 patch；只带当前规格和最近几轮对话。
纯函数（parse_reply / apply_patch / build_messages / quota_left / fix_request）可单测；其余是数据库和大模型调用。
"""
import asyncio
import copy
import json
import re
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone

from loguru import logger
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import llm
from app.core.exceptions import AppException
from app.services import lab_service
from app.services.lab_ai_prompt import build_system_prompt
from app.services.plain_math import to_plain

STUDENT_DAILY_LIMIT = 10      # 每位学生每天最多调用次数（含失败、自动重试）；学生自建实验免审核，额度比管理员紧
DAILY_LIMIT = 30              # 每位管理员每天最多调用次数（含失败、自动重试）
MAX_OUTPUT_TOKENS = 16000     # 单次输出上限（不思考时）：新实验含介绍、演示讲解词、每题原理提示和备料，实测 1 课时约 2.2 千、2 课时约 4.6 千、3 课时约 7.8 千 token，原来的 8000 会被截断；按实际用量计费，上限放宽不增加成本
DEEP_OUTPUT_TOKENS = 24000    # 开启「深度思考」时的输出上限：思考过程也占 token，实测 8000 会被截断（只剩思考没有 JSON）
NO_THINKING = {"thinking": {"type": "disabled"}}   # 默认关闭推理模型的长思考：规格是结构化输出，不需要长篇推理，关掉后快 3～5 倍、便宜得多
PER_EXP_DAILY_CAP = 30        # 同一个实验一天内最多对话几次（额度按实验计一次，这里只防止无限刷）
MAX_AUTO_FIX = 3              # 一次生成之后，自检没通过最多自动修复几轮（不计额度）
HISTORY_TURNS = 6             # 只带最近几轮对话
MESSAGE_MAX = 1000            # 管理员单条消息长度上限
PATCH_MAX_OPS = 60
TIMEOUT = 240
BJ = timezone(timedelta(hours=8))
PROTECTED = ("/schema_version", "/meta/code")


# ── 纯函数 ──
def _extract_json(raw: str) -> dict | None:
    """容忍代码块围栏、JSON 前后多余的文字"""
    t = (raw or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if fence:
        t = fence.group(1).strip()
    candidates = [t]
    i, j = t.find("{"), t.rfind("}")
    if 0 <= i < j:
        candidates.append(t[i:j + 1])
    for c in candidates:
        try:
            d = json.loads(c)
        except ValueError:
            continue
        if isinstance(d, dict):
            return d
    return None


def parse_reply(raw: str) -> dict:
    """解析大模型输出：{reply, assumptions, change_note, spec | patch}；格式不对抛 ValueError"""
    d = _extract_json(raw)
    if not d:
        raise ValueError("AI 没有返回有效的 JSON")
    spec, patch = d.get("spec"), d.get("patch")
    if isinstance(spec, dict) and spec:
        patch = None
    elif isinstance(patch, list) and patch:
        spec = None
    else:
        raise ValueError("AI 的回复里既没有 spec 也没有 patch")
    s = lambda k, n: (str(d.get(k) or "").strip()[:n])   # noqa: E731
    return {"reply": s("reply", 600), "assumptions": s("assumptions", 1500), "change_note": s("change_note", 200), "spec": spec, "patch": patch}


def _pointer(path: str) -> list[str]:
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError(f"patch 路径不合法：{path!r}")
    return [p.replace("~1", "/").replace("~0", "~") for p in path[1:].split("/")]


def apply_patch(spec: dict, ops) -> dict:
    """应用 JSON Patch（只支持 add / replace / remove），返回新规格，不改原对象；路径不存在 / 越界 / 动了受保护字段抛 ValueError"""
    if not isinstance(ops, list) or not ops:
        raise ValueError("patch 必须是非空数组")
    if len(ops) > PATCH_MAX_OPS:
        raise ValueError(f"一次最多 {PATCH_MAX_OPS} 条改动")
    out = copy.deepcopy(spec)
    for n, op in enumerate(ops, 1):
        if not isinstance(op, dict) or op.get("op") not in ("add", "replace", "remove"):
            raise ValueError(f"第 {n} 条改动的 op 只能是 add / replace / remove")
        path = op.get("path")
        if any(path == p or str(path).startswith(p + "/") for p in PROTECTED):
            raise ValueError(f"不能修改 {path}")
        keys = _pointer(path)
        if len(keys) == 1 and keys[0] == "":
            raise ValueError("不能替换整份规格，请用 spec")
        parent = out
        try:
            for k in keys[:-1]:
                parent = parent[int(k)] if isinstance(parent, list) else parent[k]
            last = keys[-1]
            if isinstance(parent, list):
                idx = len(parent) if last == "-" else int(last)
                if op["op"] == "add":
                    if not 0 <= idx <= len(parent):
                        raise IndexError
                    parent.insert(idx, copy.deepcopy(op.get("value")))
                elif op["op"] == "replace":
                    parent[idx] = copy.deepcopy(op.get("value"))
                else:
                    del parent[idx]
            elif isinstance(parent, dict):
                if op["op"] == "remove":
                    del parent[last]
                elif op["op"] == "replace":
                    if last not in parent:
                        raise KeyError(last)
                    parent[last] = copy.deepcopy(op.get("value"))
                else:
                    parent[last] = copy.deepcopy(op.get("value"))
            else:
                raise KeyError(last)
        except (KeyError, IndexError, ValueError, TypeError):
            raise ValueError(f"第 {n} 条改动的路径 {path} 不存在或越界")
    return out


def sanitize_text(spec: dict) -> dict:
    """模型仍输出 LaTeX / $ 时兜底转成普通符号（讲解、步骤、任务、标注文字）；不改表达式字段"""
    out = copy.deepcopy(spec)
    for l in out.get("lessons") or []:
        if not isinstance(l, dict):
            continue
        for k in ("title", "explain"):
            if isinstance(l.get(k), str):
                l[k] = to_plain(l[k])
        if isinstance(l.get("steps"), list):
            l["steps"] = [to_plain(s) if isinstance(s, str) else s for s in l["steps"]]
        for q in l.get("quests") or []:
            if isinstance(q, dict):
                for k in ("ask", "summary", "hint"):
                    if isinstance(q.get(k), str):
                        q[k] = to_plain(q[k])
                if isinstance(q.get("measure"), dict) and isinstance(q["measure"].get("label"), str):
                    q["measure"]["label"] = to_plain(q["measure"]["label"])
        intro = l.get("intro")
        if isinstance(intro, dict):
            for k in ("purpose", "principle"):
                if isinstance(intro.get(k), str):
                    intro[k] = to_plain(intro[k])
            if isinstance(intro.get("materials"), list):
                intro["materials"] = [to_plain(m) if isinstance(m, str) else m for m in intro["materials"]]
        for d in l.get("demo") or []:
            if isinstance(d, dict) and isinstance(d.get("say"), str):
                d["say"] = to_plain(d["say"])             # 讲解词会被朗读：不能带 $ / LaTeX
        for q in l.get("quests") or []:
            if isinstance(q, dict) and isinstance(q.get("setup"), dict) and isinstance(q["setup"].get("note"), str):
                q["setup"]["note"] = to_plain(q["setup"]["note"])
        if isinstance(l.get("task"), dict):
            for k in ("goal", "summary"):
                if isinstance(l["task"].get(k), str):
                    l["task"][k] = to_plain(l["task"][k])
        for p in l.get("scene") or []:
            if isinstance(p, dict) and isinstance(p.get("text"), str):
                p["text"] = to_plain(p["text"])
    return out


def build_messages(history: list[dict], current_spec: dict | None, user_message: str, exp: dict) -> list[dict]:
    """history：[{role, content}]（旧→新，只带最近几轮）。当前规格放在最新这条用户消息里，对话历史里不重复带"""
    ctx = [f"【实验标识】{exp['code']}（meta.code 必须保持这个值）", f"【名称】{exp['name']}　【学科】{exp['subject']}" + (f"　【年级】{exp['grade']}" if exp.get("grade") else "")]
    if exp.get("summary"):
        ctx.append(f"【简介】{exp['summary']}")
    if current_spec:
        ctx.append("【当前规格】" + json.dumps(current_spec, ensure_ascii=False, separators=(",", ":")))
        ctx.append("请按下面的要求修改；小改动用 patch，只改要求的部分。")
    else:
        ctx.append("这是首次生成，请输出完整的 spec。")
    # 学科套件按需带上：看实验名称 / 简介 / 学科、最近的对话和这次的要求、当前规格里已经用到的部件
    texts = [exp.get("name", ""), exp.get("summary") or "", user_message] + [m["content"] for m in history[-HISTORY_TURNS * 2:] if m["role"] == "user"]
    msgs = [{"role": "system", "content": build_system_prompt(exp.get("subject"), texts, json.dumps(current_spec, ensure_ascii=False) if current_spec else "")}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in history[-HISTORY_TURNS * 2:]]
    msgs.append({"role": "user", "content": "\n".join(ctx) + "\n\n【管理员的要求】" + user_message.strip()})
    return msgs


def can_auto_fix(check_status: str | None, fixes_in_a_row: int) -> None:
    """自动修复的前提：当前版本自检确实没通过，且连续自动修复没超过上限（防止被拿来白嫖额度）"""
    if check_status != "fail":
        raise ValueError("当前版本自检没有问题，不需要修复")
    if fixes_in_a_row >= MAX_AUTO_FIX:
        raise ValueError(f"已经自动修复了 {MAX_AUTO_FIX} 次仍没通过，请在对话框里补充说明想怎么改（之后会重新计次）")


def quota_left(used_today: int, limit: int = DAILY_LIMIT) -> int:
    return max(0, limit - used_today)


def fix_request(issues: list[dict]) -> str:
    """把前端自检发现的问题，写成一句给 AI 的修复要求"""
    lines = [f"- {i.get('path') or '整体'}：{i.get('message', '')}" for i in issues[:10]]
    return "框架自检发现下面这些问题，请修复（只改有问题的地方，优先用 patch）：\n" + "\n".join(lines)


# ── 数据库 / 大模型 ──
def _today_start() -> datetime:
    n = datetime.now(BJ)
    return n.replace(hour=0, minute=0, second=0, microsecond=0)


async def used_today(db: AsyncSession, admin_id: int | None, student_id: int | None = None) -> int:
    """今日已用额度 = 今天动用过 AI 的实验个数：同一个实验当天内不管改多少次都只算一次（自动修复本来就不计）"""
    col, who = ("student_id", student_id) if student_id is not None else ("admin_id", admin_id)
    return (await db.execute(text(f"""SELECT count(DISTINCT s.experiment_id) FROM lab_generation_messages m JOIN lab_generation_sessions s ON s.id = m.session_id
        WHERE m.role = 'assistant' AND m.{col} = :a AND m.calls > 0 AND m.created_at >= :t"""), {"a": who, "t": _today_start()})).scalar_one()


async def exp_calls_today(db: AsyncSession, exp_id: int, admin_id: int | None, student_id: int | None = None) -> int:
    """这个实验今天已经对话过几次（不含自动修复）：>0 说明今天已经为它算过一次额度了"""
    col, who = ("student_id", student_id) if student_id is not None else ("admin_id", admin_id)
    return (await db.execute(text(f"""SELECT count(*) FROM lab_generation_messages m JOIN lab_generation_sessions s ON s.id = m.session_id
        WHERE s.experiment_id = :e AND m.role = 'assistant' AND m.{col} = :a AND m.calls > 0 AND m.created_at >= :t"""), {"e": exp_id, "a": who, "t": _today_start()})).scalar_one()


async def get_session(db: AsyncSession, exp_id: int, admin_id: int | None, student_id: int | None = None) -> dict:
    await lab_service._exp(db, exp_id, owner=student_id)
    rows = (await db.execute(text("""SELECT m.id, m.role, m.content, m.assumptions, m.version_id, m.failed, m.is_fix, m.created_at, v.version_no
        FROM lab_generation_messages m JOIN lab_generation_sessions s ON s.id = m.session_id LEFT JOIN lab_experiment_versions v ON v.id = m.version_id
        WHERE s.experiment_id = :e ORDER BY m.id DESC LIMIT 60"""), {"e": exp_id})).mappings().all()
    used = await used_today(db, admin_id, student_id)
    limit = STUDENT_DAILY_LIMIT if student_id is not None else DAILY_LIMIT
    return {"messages": [dict(r) for r in reversed(rows)], "quota": {"used": used, "limit": limit, "left": quota_left(used, limit)}}


async def _session_id(db: AsyncSession, exp_id: int, admin_id: int) -> int:
    sid = (await db.execute(text("SELECT id FROM lab_generation_sessions WHERE experiment_id = :e"), {"e": exp_id})).scalar()
    if sid:
        return sid
    return (await db.execute(text("INSERT INTO lab_generation_sessions (experiment_id, created_by) VALUES (:e, :a) ON CONFLICT (experiment_id) DO UPDATE SET updated_at = now() RETURNING id"),
                             {"e": exp_id, "a": admin_id})).scalar_one()


async def _add_message(db: AsyncSession, sid: int, admin_id: int | None, role: str, content: str, **kw) -> int:
    return (await db.execute(text("""INSERT INTO lab_generation_messages (session_id, admin_id, student_id, role, content, assumptions, spec_patch, version_id, failed, calls, model, input_tokens, output_tokens, is_fix)
        VALUES (:s, :a, :sd, :r, :c, :as, CAST(:p AS jsonb), :v, :f, :n, :m, :i, :o, :fx) RETURNING id"""),
                             {"s": sid, "a": admin_id, "sd": kw.get("student_id"), "r": role, "c": content, "as": kw.get("assumptions"), "p": json.dumps(kw["patch"], ensure_ascii=False) if kw.get("patch") else None,
                              "v": kw.get("version_id"), "f": kw.get("failed", False), "n": kw.get("calls", 1), "m": kw.get("model"), "i": kw.get("input_tokens"), "o": kw.get("output_tokens"), "fx": kw.get("is_fix", False)})).scalar_one()


async def _history(db: AsyncSession, sid: int) -> list[dict]:
    rows = (await db.execute(text("SELECT role, content FROM lab_generation_messages WHERE session_id = :s AND NOT failed ORDER BY id DESC LIMIT :n"), {"s": sid, "n": HISTORY_TURNS * 2})).mappings().all()
    return [dict(r) for r in reversed(rows)]


async def _current_spec(db: AsyncSession, exp: dict) -> dict | None:
    if not exp.get("current_version_id"):
        return None
    return (await db.execute(text("SELECT spec FROM lab_experiment_versions WHERE id = :v"), {"v": exp["current_version_id"]})).scalar()


def _materialize(parsed: dict, current: dict | None, exp: dict, subject: str) -> dict:
    """把 AI 的回复落成一份完整规格：整份 spec 或在当前规格上应用 patch；强制 meta.code / schema_version / 名称等；再做结构校验"""
    if parsed["spec"] is not None:
        spec = parsed["spec"]
    else:
        if not current:
            raise ValueError("还没有规格，不能用 patch 改稿")
        spec = apply_patch(current, parsed["patch"])
    spec = sanitize_text(spec)
    spec["schema_version"] = "1.0"
    spec.setdefault("meta", {})["code"] = exp["code"]
    spec = lab_service.merge_meta(spec, exp["name"], subject, exp.get("grade"))
    errs = lab_service.check_spec_basic(spec)
    if errs:
        raise ValueError("；".join(errs[:4]))
    return spec


async def chat(db: AsyncSession, admin_id: int | None, exp_id: int, message: str, call: Callable[[list[dict]], Awaitable[dict]] | None = None, deep: bool = False,
               student_id: int | None = None, fix: bool = False) -> dict:
    """admin_id：管理员发起；student_id：学生发起（自建实验，额度按学生、每日上限更紧）。两者二选一。
    fix=True：页面在自检没通过后自动发起的修复——后端核实当前版本确实没通过、连续次数没超限，通过后不计入额度"""
    limit = STUDENT_DAILY_LIMIT if student_id is not None else DAILY_LIMIT
    message = (message or "").strip()
    if not message:
        raise AppException("请先写下你想要的实验或修改")
    if len(message) > MESSAGE_MAX:
        raise AppException(f"一条消息不超过 {MESSAGE_MAX} 字")
    exp = await lab_service._exp(db, exp_id, owner=student_id)
    used = await used_today(db, admin_id, student_id)
    today_here = 0
    if fix:
        cur = (await db.execute(text("SELECT check_status FROM lab_experiment_versions WHERE id = :v"), {"v": exp.get("current_version_id")})).scalar()
        flags = (await db.execute(text("""SELECT m.is_fix FROM lab_generation_messages m JOIN lab_generation_sessions s ON s.id = m.session_id
            WHERE s.experiment_id = :e AND m.role = 'assistant' ORDER BY m.id DESC LIMIT :n"""), {"e": exp_id, "n": MAX_AUTO_FIX + 1})).scalars().all()
        streak = 0
        for f in flags:                  # 最近连续几条是自动修复（失败的也算）；遇到人发起的就停
            if not f:
                break
            streak += 1
        try:
            can_auto_fix(cur, streak)
        except ValueError as e:
            raise AppException(str(e), 400)
    else:
        today_here = await exp_calls_today(db, exp_id, admin_id, student_id)
        if today_here >= PER_EXP_DAILY_CAP:
            raise AppException(f"这个实验今天已经对话 {today_here} 次了，明天再继续", 429)
        if today_here == 0 and used >= limit:           # 今天还没用过 AI 的实验才占新额度；已经在改的实验可以继续改
            raise AppException(f"今日 AI 额度已用完（{limit} 个实验），明天再来；今天已经在用的实验可以继续修改", 429)
    subject = (await db.execute(text("SELECT lower(code) FROM subjects WHERE id = :s"), {"s": exp["subject_id"]})).scalar()
    exp = {**exp, "subject": subject}
    sid = await _session_id(db, exp_id, student_id if student_id is not None else admin_id)
    history = await _history(db, sid)
    current = await _current_spec(db, exp)
    do_call = call or (lambda m: llm.chat_messages(m, max_tokens=DEEP_OUTPUT_TOKENS if deep else MAX_OUTPUT_TOKENS, temperature=0.3, extra=None if deep else NO_THINKING))

    messages = build_messages(history, current, message, exp)
    in_tok = out_tok = calls = 0
    model = None
    parsed = spec = None
    error = ""
    attempts = 2 if (fix or today_here > 0 or used + 1 < limit) else 1       # 规格校验失败最多自动重试 1 次，重试也计入额度；额度只剩 1 次时不重试
    for attempt in range(attempts):
        try:
            res = await asyncio.wait_for(do_call(messages), timeout=TIMEOUT)
        except Exception as e:      # noqa: BLE001
            calls += 1
            logger.warning("AI 创建实验：大模型调用失败 exp={} err={!r}", exp_id, e)
            error = "AI 服务暂时没有响应，请稍后再试"
            break
        calls += 1
        usage = res.get("usage") or {}
        in_tok += usage.get("prompt_tokens", 0); out_tok += usage.get("completion_tokens", 0); model = res.get("model")
        if res.get("truncated"):
            error = "AI 的输出被截断了。" + ("请把需求拆小一点再试，比如先做一个课时，其余课时之后再逐个追加。" if deep else "请把需求拆小一点再试（比如先做 1～2 个课时，其余之后再追加），复杂的场景也可以勾选「深度思考」。")
            break
        parsed = None
        try:
            parsed = parse_reply(res["text"])
            spec = _materialize(parsed, current, exp, subject)
            error = ""
            break
        except ValueError as e:
            error = f"AI 生成的规格不合格：{e}"
            logger.info("AI 创建实验：规格不合格 exp={} attempt={} err={}", exp_id, attempt, e)
            if attempt + 1 < attempts:
                # patch 的路径对不上（改动多、涉及很多处引用时常见）：下一次直接要完整规格，不再让它猜路径
                hint = "上面的 patch 有路径对不上规格里的结构，请不要再用 patch，改为输出完整的 spec（只输出 JSON）。" if parsed and parsed.get("patch") else f"上面的回复无法使用：{e}。请重新输出符合格式的 JSON（只输出 JSON）。"
                messages = messages + [{"role": "assistant", "content": res["text"][:3000]}, {"role": "user", "content": f"{hint}（具体问题：{e}）" if parsed and parsed.get("patch") else hint}]
    if error or spec is None:
        # 失败也记录（计入额度），并立即提交：抛异常会让请求事务回滚
        await _add_message(db, sid, admin_id, "user", message, student_id=student_id, is_fix=fix)
        await _add_message(db, sid, admin_id, "assistant", f"（生成失败）{error}", student_id=student_id, failed=True, is_fix=fix, calls=0 if fix else max(calls, 1), model=model, input_tokens=in_tok, output_tokens=out_tok)
        await db.execute(text("UPDATE lab_generation_sessions SET total_input_tokens = total_input_tokens + :i, total_output_tokens = total_output_tokens + :o, updated_at = now() WHERE id = :s"), {"i": in_tok, "o": out_tok, "s": sid})
        await db.commit()
        raise AppException(error or "生成失败", 502)

    vid = await lab_service.new_version(db, admin_id, exp_id, spec, None, parsed["change_note"] or message[:40], owner=student_id)
    vno = (await db.execute(text("SELECT version_no FROM lab_experiment_versions WHERE id = :v"), {"v": vid})).scalar()
    await _add_message(db, sid, admin_id, "user", message, student_id=student_id, is_fix=fix)
    await _add_message(db, sid, admin_id, "assistant", parsed["reply"] or f"已生成 v{vno}", student_id=student_id, is_fix=fix, assumptions=parsed["assumptions"], patch=parsed["patch"], version_id=vid, calls=0 if fix else max(calls, 1), model=model, input_tokens=in_tok, output_tokens=out_tok)
    await db.execute(text("UPDATE lab_generation_sessions SET total_input_tokens = total_input_tokens + :i, total_output_tokens = total_output_tokens + :o, updated_at = now() WHERE id = :s"), {"i": in_tok, "o": out_tok, "s": sid})
    used = await used_today(db, admin_id, student_id)
    return {"reply": parsed["reply"], "assumptions": parsed["assumptions"], "change_note": parsed["change_note"], "version_id": vid, "version_no": vno,
            "mode": "patch" if parsed["patch"] else "spec", "tokens": {"input": in_tok, "output": out_tok}, "quota": {"used": used, "limit": limit, "left": quota_left(used, limit)}}
