"""错题识别监控（管理端）：识别任务的成功率、失败原因、耗时、token 用量、每日趋势、额度触顶的学生。

趋势补零 / 成功率 / 失败原因归类是纯函数（可单测）；其余是数据库查询。成本先用 token 量衡量（系统里还没有单价配置）。
"""
from collections import Counter
from datetime import date, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import wrong_book_config, wrong_files


def fill_trend(rows: list[dict], days: int, today: date) -> list[dict]:
    """rows = [{day, total, failed, tokens}]（只有有任务的日子）→ 连续 days 天、从旧到新、缺的日子补零"""
    by_day = {r["day"]: r for r in rows}
    out = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        r = by_day.get(d)
        out.append({"date": d.isoformat(), "total": int(r["total"]) if r else 0, "failed": int(r["failed"]) if r else 0, "tokens": int(r["tokens"]) if r else 0})
    return out


def success_rate(done: int, failed: int) -> float | None:
    return round(done * 100 / (done + failed), 1) if (done + failed) else None


def failure_category(reason: str | None) -> str:
    """失败原因是自由文字（见 wrong_external._fail_reason），监控里按大类汇总"""
    if not reason:
        return "未知"
    if "不支持识别图片" in reason:
        return "模型不支持图片"
    if "超时" in reason:
        return "超时"
    if "没有识别出" in reason:
        return "识别不出题目"
    if "未配置" in reason:
        return "AI 服务未配置"
    if "AI 服务异常" in reason:
        return "AI 服务异常"
    return "其他"


def group_failures(rows: list[tuple[str | None, int]]) -> list[dict]:
    c: Counter = Counter()
    for reason, n in rows:
        c[failure_category(reason)] += n
    return [{"category": k, "count": v} for k, v in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))]


async def stats(db: AsyncSession, days: int, today: date) -> dict:
    p = {"d": days}
    head = (await db.execute(text("""
        SELECT count(*) total, count(*) FILTER (WHERE status = 'done') done, count(*) FILTER (WHERE status = 'failed') failed,
               count(*) FILTER (WHERE status IN ('queued','running')) running,
               coalesce(avg(cost_ms) FILTER (WHERE status = 'done'), 0)::int avg_ms,
               coalesce(max(cost_ms) FILTER (WHERE status = 'done'), 0)::int max_ms,
               coalesce(sum(prompt_tokens), 0)::bigint prompt_tokens, coalesce(sum(completion_tokens), 0)::bigint completion_tokens
        FROM wb_recognition_tasks WHERE created_at >= NOW() - make_interval(days => :d)"""), p)).mappings().first()
    reasons = (await db.execute(text("""
        SELECT fail_reason, count(*) n FROM wb_recognition_tasks WHERE status = 'failed' AND created_at >= NOW() - make_interval(days => :d) GROUP BY 1"""), p)).all()
    trend = (await db.execute(text("""
        SELECT (created_at AT TIME ZONE 'Asia/Shanghai')::date AS day, count(*) total, count(*) FILTER (WHERE status = 'failed') failed,
               coalesce(sum(coalesce(prompt_tokens, 0) + coalesce(completion_tokens, 0)), 0)::bigint tokens
        FROM wb_recognition_tasks WHERE created_at >= NOW() - make_interval(days => :d) GROUP BY 1"""), p)).mappings().all()
    cfg = await wrong_book_config.load(db)
    heavy = (await db.execute(text("""
        SELECT x.student_id, s.nickname name, count(*) used FROM wb_external_items x JOIN students s ON s.id = x.student_id
        WHERE x.source_type = 'photo' AND (x.created_at AT TIME ZONE 'Asia/Shanghai')::date = (NOW() AT TIME ZONE 'Asia/Shanghai')::date
        GROUP BY 1, 2 ORDER BY used DESC LIMIT 10"""))).mappings().all()
    by_status = (await db.execute(text("SELECT status, count(*) n FROM wb_external_items GROUP BY 1"))).all()
    by_role = (await db.execute(text("SELECT created_by_role, count(*) n FROM wb_external_items WHERE created_at >= NOW() - make_interval(days => :d) GROUP BY 1"), p)).all()
    h = dict(head)
    return {
        **h, "days": days, "success_rate": success_rate(h["done"], h["failed"]), "total_tokens": h["prompt_tokens"] + h["completion_tokens"],
        "fail_reasons": group_failures([(r[0], r[1]) for r in reasons]),
        "trend": fill_trend([dict(r) for r in trend], days, today),
        "daily_cap": cfg["daily_recognition_cap"],
        "heavy_users": [{"student_id": r["student_id"], "name": r["name"], "used": r["used"], "hit_cap": r["used"] >= cfg["daily_recognition_cap"]} for r in heavy],
        "items_by_status": {r[0]: r[1] for r in by_status}, "items_by_role": {(r[0] or "STUDENT"): r[1] for r in by_role},
    }


async def list_tasks(db: AsyncSession, status: str | None, stage: str | None, keyword: str | None, days: int, page: int, size: int) -> dict:
    where, p = ["t.created_at >= NOW() - make_interval(days => :d)"], {"d": days}
    if status:
        where.append("t.status = :st"); p["st"] = status
    if stage:
        where.append("t.stage = :sg"); p["sg"] = stage
    if keyword and keyword.strip():
        where.append("(s.nickname ILIKE :kw OR x.stem_text ILIKE :kw)"); p["kw"] = f"%{keyword.strip()}%"
    cond = " AND ".join(where)
    frm = "FROM wb_recognition_tasks t JOIN wb_external_items x ON x.id = t.item_id JOIN students s ON s.id = x.student_id JOIN subjects sb ON sb.id = x.subject_id"
    total = (await db.execute(text(f"SELECT count(*) {frm} WHERE {cond}"), p)).scalar_one()
    rows = (await db.execute(text(f"""
        SELECT t.id, t.item_id::text item_id, t.status, t.stage, t.fail_reason, t.model, t.prompt_tokens, t.completion_tokens, t.cost_ms, t.created_at, t.finished_at,
               x.student_id, s.nickname student_name, x.created_by_role, sb.name subject, x.source_type, left(x.stem_text, 80) stem, x.status item_status,
               x.confidence, x.needs_attention, (x.image_path IS NOT NULL) has_image
        {frm} WHERE {cond} ORDER BY t.id DESC LIMIT :size OFFSET :off"""), {**p, "size": size, "off": (page - 1) * size})).mappings().all()
    items = []
    for r in rows:
        d = dict(r)
        d["confidence"] = float(d["confidence"]) if d["confidence"] is not None else None
        d["fail_category"] = failure_category(d["fail_reason"]) if d["status"] == "failed" else None
        items.append(d)
    return {"total": total, "page": page, "size": size, "items": items}


async def item_detail(db: AsyncSession, item_id: str) -> dict | None:
    r = (await db.execute(text("""
        SELECT x.id::text id, x.student_id, s.nickname student_name, x.created_by_role, sb.name subject, x.source_type, x.source_note, x.stem_text, x.image_path,
               x.student_answer, x.student_note, x.question_type, x.difficulty, x.knowledge_point_ids, x.unmapped_kps, x.error_cause, x.primary_power,
               x.confidence, x.needs_attention, x.ai_solution, x.status, x.fail_reason, x.created_at, x.updated_at
        FROM wb_external_items x JOIN students s ON s.id = x.student_id JOIN subjects sb ON sb.id = x.subject_id WHERE x.id = CAST(:i AS uuid)"""), {"i": item_id})).mappings().first()
    if not r:
        return None
    d = dict(r)
    d["image"] = wrong_files.url(d.pop("image_path"))
    d["confidence"] = float(d["confidence"]) if d["confidence"] is not None else None
    ids = [i for i in d["knowledge_point_ids"] if isinstance(i, int)]
    names = {x[0]: x[1] for x in (await db.execute(text("SELECT id, name FROM knowledge_points WHERE id = ANY(:ids)"), {"ids": ids})).all()} if ids else {}
    d["knowledge_points"] = [{"id": i, "name": names.get(i, "")} for i in ids]
    d["tasks"] = [dict(t) for t in (await db.execute(text("SELECT id, status, stage, fail_reason, model, prompt_tokens, completion_tokens, cost_ms, created_at, finished_at FROM wb_recognition_tasks WHERE item_id = CAST(:i AS uuid) ORDER BY id DESC"), {"i": item_id})).mappings().all()]
    return d
