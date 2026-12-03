"""实验中心：管理端的实验目录、版本、审核、启用 / 停用（docs 12 §5.4、§15.5）。

规格（spec）是纯数据，由前端引擎渲染；后端只做结构校验（防止存进明显不对的东西），
「表达式合法 / 数值稳定」这类框架自检在前端完成，结果（check_report）随版本提交存档，作为提交审核的前提。
纯函数（check_spec_basic / merge_meta / report_status / can_* / status_after_new_version / card_summary）可单测；其余是数据库操作。
"""
import copy
import json
import random
import re
import string
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException

SPEC_MAX_BYTES = 64 * 1024
LESSONS_MAX = 12
SUBJECTS = ("math", "physics", "chemistry")
STATUSES = ("draft", "in_review", "approved", "published", "offline")
CHECKLIST_COUNT = 7             # 审核清单共 7 项，必须全部勾选才能通过（docs 12 §15.5）
CODE_RE = re.compile(r"^[a-z][a-z0-9-]{1,39}$")


# ── 纯函数 ──
def check_spec_basic(spec) -> list[str]:
    """后端对规格的结构校验：只拦明显不对的；表达式 / 数值稳定性由前端自检"""
    if not isinstance(spec, dict):
        return ["规格必须是 JSON 对象"]
    errs: list[str] = []
    try:
        if len(json.dumps(spec, ensure_ascii=False).encode()) > SPEC_MAX_BYTES:
            errs.append(f"规格过大（上限 {SPEC_MAX_BYTES // 1024} KB）")
    except (TypeError, ValueError):
        return ["规格无法序列化"]
    if not re.fullmatch(r"1\.\d+", str(spec.get("schema_version", ""))):
        errs.append("schema_version 必须是 1.x")
    meta = spec.get("meta")
    if not isinstance(meta, dict) or not CODE_RE.match(str(meta.get("code", ""))):
        errs.append("meta.code 必须是小写字母开头、由小写字母 / 数字 / 连字符组成的 2～40 位标识")
    lessons = spec.get("lessons")
    if not isinstance(lessons, list) or not 1 <= len(lessons) <= LESSONS_MAX:
        errs.append(f"lessons 必须是 1～{LESSONS_MAX} 个课时")
        return errs
    for i, l in enumerate(lessons):
        if not isinstance(l, dict):
            errs.append(f"lessons[{i}] 必须是对象"); continue
        for k, t in (("id", str), ("title", str), ("explain", str), ("params", list), ("state", dict), ("equations", list), ("scene", list), ("readouts", list)):
            if not isinstance(l.get(k), t):
                errs.append(f"lessons[{i}].{k} 缺失或类型不对")
        qs = l.get("quests")
        if qs is not None and (not isinstance(qs, list) or len(qs) != 3 or any(not isinstance(q, dict) or not isinstance(q.get("ask"), str) or not isinstance(q.get("check"), str) for q in qs)):
            errs.append(f"lessons[{i}].quests 必须正好 3 道题，每道题要有 ask 和 check")
    return errs


def merge_meta(spec: dict, name: str, subject: str, grade: str | None) -> dict:
    """管理页填的名称 / 学科 / 年级是权威值：写入规格的 meta，保证目录和播放页显示一致（不改原对象）"""
    out = copy.deepcopy(spec)
    out["meta"] = {**out.get("meta", {}), "name": name, "subject": subject}
    if grade:
        out["meta"]["grade"] = grade
    else:
        out["meta"].pop("grade", None)
    return out


def report_status(report) -> str:
    """前端自检报告 → pass / fail / none"""
    if not isinstance(report, dict) or "ok" not in report:
        return "none"
    return "pass" if report.get("ok") is True and not report.get("issues") else "fail"


def can_submit(check_status: str, review_status: str) -> None:
    if check_status != "pass":
        raise ValueError("自检通过后才能提交审核")
    if review_status == "pending":
        raise ValueError("这个版本已经在审核中")
    if review_status == "approved":
        raise ValueError("这个版本已经审核通过，可以直接启用")


def can_review(review_status: str, decision: str, note: str | None, checked: int) -> None:
    if review_status != "pending":
        raise ValueError("只有待审核的版本可以审核")
    if decision not in ("approve", "reject"):
        raise ValueError("decision 只能是 approve / reject")
    if decision == "reject" and not (note or "").strip():
        raise ValueError("驳回必须填写原因")
    if decision == "approve" and checked != CHECKLIST_COUNT:
        raise ValueError(f"审核清单共 {CHECKLIST_COUNT} 项，需要全部勾选才能通过")


def can_publish(review_status: str) -> None:
    if review_status != "approved":
        raise ValueError("只有审核通过的版本可以启用")


def status_after_new_version(status: str) -> str:
    """新版本写入后：正在审核 / 待启用的实验回到草稿（旧的待审核版本被新版本取代）；已启用 / 已停用不变"""
    return "draft" if status in ("in_review", "approved") else status


def can_delete(status: str) -> None:
    if status == "published":
        raise ValueError("已启用的实验不能删除，请先停用")


def card_summary(spec: dict) -> dict:
    """目录卡片用的摘要：课时数、第一课时的讲解 / 任务、知识点"""
    lessons = spec.get("lessons") or [{}]
    first = lessons[0] if isinstance(lessons[0], dict) else {}
    task = first.get("task") if isinstance(first.get("task"), dict) else None
    kps = spec.get("suggested_kps") if isinstance(spec.get("suggested_kps"), list) else []
    return {"lessons": len(spec.get("lessons") or []), "explain": first.get("explain", ""), "goal": task.get("goal") if task else None,
            "tasks": sum(1 for l in spec.get("lessons") or [] if isinstance(l, dict) and l.get("task")), "kps": [str(k) for k in kps][:10]}


# ── 数据库 ──
async def _subject_id(db: AsyncSession, code: str) -> int:
    sid = (await db.execute(text("SELECT id FROM subjects WHERE lower(code) = :c"), {"c": code})).scalar()
    if not sid:
        raise AppException("学科不存在")
    return sid


def _j(v) -> str | None:
    return json.dumps(v, ensure_ascii=False) if v is not None else None


_LIST_BASE = """
    SELECT e.id, e.code, e.name, lower(s.code) subject, e.grade, e.summary, e.status, e.sort_order, e.updated_at, e.created_at,
           cv.id cv_id, cv.version_no cv_no, cv.check_status cv_check, cv.review_status cv_review, pv.version_no pv_no,
           COALESCE(pv.spec, cv.spec) spec
    FROM lab_experiments e JOIN subjects s ON s.id = e.subject_id
    LEFT JOIN lab_experiment_versions cv ON cv.id = e.current_version_id
    LEFT JOIN lab_experiment_versions pv ON pv.id = e.published_version_id
    WHERE e.deleted_at IS NULL"""
_LIST_SELECT = _LIST_BASE + " AND e.owner_student_id IS NULL"        # 管理端 / 公共目录：不含学生自建的实验


def _item(r) -> dict:
    spec = r["spec"] or {}
    return {"id": r["id"], "code": r["code"], "name": r["name"], "subject": r["subject"], "grade": r["grade"], "summary": r["summary"], "status": r["status"],
            "sort_order": r["sort_order"], "updated_at": r["updated_at"], "created_at": r["created_at"],
            "current_version": {"id": r["cv_id"], "no": r["cv_no"], "check_status": r["cv_check"], "review_status": r["cv_review"]} if r["cv_id"] else None,
            "published_version_no": r["pv_no"], **card_summary(spec)}


async def list_experiments(db: AsyncSession, subject: str | None, status: str | None, keyword: str | None, page: int, size: int) -> dict:
    where, p = "", {}
    if subject:
        where += " AND lower(s.code) = :subj"; p["subj"] = subject
    if status:
        where += " AND e.status = :st"; p["st"] = status
    if keyword:
        where += " AND (e.name ILIKE :kw OR e.code ILIKE :kw)"; p["kw"] = f"%{keyword}%"
    total = (await db.execute(text(f"SELECT count(*) FROM lab_experiments e JOIN subjects s ON s.id = e.subject_id WHERE e.deleted_at IS NULL AND e.owner_student_id IS NULL{where}"), p)).scalar_one()
    rows = (await db.execute(text(f"{_LIST_SELECT}{where} ORDER BY e.sort_order, e.id LIMIT :n OFFSET :o"), {**p, "n": size, "o": (page - 1) * size})).mappings().all()
    return {"total": total, "page": page, "size": size, "items": [_item(r) for r in rows]}


async def stats(db: AsyncSession) -> dict:
    rows = (await db.execute(text("SELECT status, count(*) FROM lab_experiments WHERE deleted_at IS NULL AND owner_student_id IS NULL GROUP BY status"))).all()
    by = {s: 0 for s in STATUSES}
    by.update({r[0]: r[1] for r in rows})
    subj = (await db.execute(text("SELECT lower(s.code), count(*) FROM lab_experiments e JOIN subjects s ON s.id = e.subject_id WHERE e.deleted_at IS NULL AND e.owner_student_id IS NULL GROUP BY 1"))).all()
    return {"total": sum(by.values()), "by_status": by, "by_subject": {r[0]: r[1] for r in subj}}


async def _exp(db: AsyncSession, exp_id: int, lock: bool = False, owner: int | None = None) -> dict:
    """取实验。owner=None：只能取公共实验（管理端）；owner=学生 id：只能取这位学生自建的实验。别人的 / 不匹配的一律当作不存在"""
    r = (await db.execute(text(f"SELECT * FROM lab_experiments WHERE id = :i AND deleted_at IS NULL AND owner_student_id IS NOT DISTINCT FROM :o{' FOR UPDATE' if lock else ''}"), {"i": exp_id, "o": owner})).mappings().first()
    if not r:
        raise AppException("实验不存在", 404)
    return dict(r)


async def get_detail(db: AsyncSession, exp_id: int, owner: int | None = None) -> dict:
    r = (await db.execute(text(f"{_LIST_BASE} AND e.id = :i AND e.owner_student_id IS NOT DISTINCT FROM :o"), {"i": exp_id, "o": owner})).mappings().first()
    if not r:
        raise AppException("实验不存在", 404)
    vs = (await db.execute(text("""SELECT v.id, v.version_no, v.schema_version, v.change_note, v.check_status, v.review_status, v.review_note, v.reviewed_at, v.created_at,
            a.display_name reviewer, c.display_name creator FROM lab_experiment_versions v
            LEFT JOIN admin_users a ON a.id = v.reviewed_by LEFT JOIN admin_users c ON c.id = v.created_by
            WHERE v.experiment_id = :i ORDER BY v.version_no DESC"""), {"i": exp_id})).mappings().all()
    exp = (await db.execute(text("SELECT current_version_id, published_version_id FROM lab_experiments WHERE id = :i"), {"i": exp_id})).one()
    return {**_item(r), "current_version_id": exp[0], "published_version_id": exp[1], "versions": [dict(v) for v in vs]}


async def get_version(db: AsyncSession, exp_id: int, version_id: int, owner: int | None = None) -> dict:
    r = (await db.execute(text("""SELECT id, experiment_id, version_no, schema_version, spec, change_note, check_status, check_report, review_status, review_note
        FROM lab_experiment_versions WHERE id = :v AND experiment_id = :e"""), {"v": version_id, "e": exp_id})).mappings().first()
    if not r:
        raise AppException("版本不存在", 404)
    await _exp(db, exp_id, owner=owner)
    return dict(r)


async def _insert_version(db: AsyncSession, exp_id: int, spec: dict, report, note: str | None, admin_id: int | None) -> int:
    no = (await db.execute(text("SELECT COALESCE(max(version_no), 0) + 1 FROM lab_experiment_versions WHERE experiment_id = :e"), {"e": exp_id})).scalar_one()
    return (await db.execute(text("""INSERT INTO lab_experiment_versions (experiment_id, version_no, schema_version, spec, change_note, check_status, check_report, created_by)
        VALUES (:e, :n, :sv, CAST(:spec AS jsonb), :note, :cs, CAST(:rep AS jsonb), :by) RETURNING id"""),
                                  {"e": exp_id, "n": no, "sv": str(spec.get("schema_version", "1.0")), "spec": _j(spec), "note": (note or None) and note[:200],
                                   "cs": report_status(report), "rep": _j(report), "by": admin_id})).scalar_one()


def new_code() -> str:
    """没有规格时自动生成实验标识（之后 AI 生成的规格会沿用它）"""
    return "lab-" + "".join(random.choices(string.ascii_lowercase + string.digits, k=6))


async def create(db: AsyncSession, admin_id: int | None, name: str, subject: str, grade: str | None, summary: str, sort_order: int | None, spec: dict | None, report, owner: int | None = None) -> int:
    """新增实验。带规格 = 直接写入初版；不带规格 = 只建基本信息，随后进入 AI 创建页生成"""
    if subject not in SUBJECTS:
        raise AppException("学科只能是 math / physics / chemistry")
    if spec is not None:
        errs = check_spec_basic(spec)
        if errs:
            raise AppException("规格不合法：" + "；".join(errs[:5]))
        code = spec["meta"]["code"]
        spec = merge_meta(spec, name, subject, grade)
    else:
        code = new_code()
    if (await db.execute(text("SELECT 1 FROM lab_experiments WHERE code = :c AND deleted_at IS NULL"), {"c": code})).first():
        raise AppException(f"实验标识 {code} 已存在，请换一个（规格里的 meta.code）")
    if sort_order is None:       # 不指定排序：新实验放到最后
        sort_order = (await db.execute(text("SELECT COALESCE(max(sort_order), 0) + 10 FROM lab_experiments WHERE deleted_at IS NULL AND owner_student_id IS NULL"))).scalar_one()
    exp_id = (await db.execute(text("""INSERT INTO lab_experiments (code, name, subject_id, grade, summary, sort_order, created_by, updated_by, owner_student_id)
        VALUES (:c, :n, :s, :g, :sum, :so, :by, :by, :o) RETURNING id"""),
                                {"c": code, "n": name, "s": await _subject_id(db, subject), "g": grade, "sum": summary, "so": sort_order, "by": admin_id, "o": owner})).scalar_one()
    if spec is not None:
        vid = await _insert_version(db, exp_id, spec, report, "初版", admin_id)
        await db.execute(text("UPDATE lab_experiments SET current_version_id = :v WHERE id = :i"), {"v": vid, "i": exp_id})
    return exp_id


async def record_check(db: AsyncSession, admin_id: int | None, exp_id: int, version_id: int, report, owner: int | None = None) -> str:
    """回写前端框架自检的结果（AI 生成的版本在预览页里自检后调用）；已提交审核 / 已通过的版本不能改报告"""
    e = await _exp(db, exp_id, lock=owner is not None, owner=owner)
    v = await _version_row(db, exp_id, version_id)
    if v["review_status"] in ("pending", "approved"):
        raise AppException("这个版本已经提交审核，不能再改检查结果")
    st = report_status(report)
    if st == "none":
        raise AppException("检查报告格式不对")
    await db.execute(text("UPDATE lab_experiment_versions SET check_status = :s, check_report = CAST(:r AS jsonb) WHERE id = :v"), {"s": st, "r": _j(report), "v": version_id})
    if owner is not None and e["current_version_id"] == version_id:        # 学生自建：免审核，最新版本自检通过就直接可用；没通过保持上一个可用版本不变
        if st == "pass":
            await db.execute(text("UPDATE lab_experiments SET published_version_id = :v, status = 'published', updated_at = now() WHERE id = :i"), {"v": version_id, "i": exp_id})
        elif not e["published_version_id"]:
            await db.execute(text("UPDATE lab_experiments SET status = 'draft', updated_at = now() WHERE id = :i"), {"i": exp_id})
    return st


async def update_basic(db: AsyncSession, admin_id: int, exp_id: int, name: str | None, subject: str | None, grade: str | None, summary: str | None, sort_order: int | None, fields: set[str], owner: int | None = None) -> None:
    e = await _exp(db, exp_id, lock=True, owner=owner)
    sets, p = ["updated_by = :by", "updated_at = now()"], {"i": exp_id, "by": admin_id}
    if "name" in fields and name:
        sets.append("name = :n"); p["n"] = name
    if "subject" in fields and subject:
        if subject not in SUBJECTS:
            raise AppException("学科只能是 math / physics / chemistry")
        sets.append("subject_id = :s"); p["s"] = await _subject_id(db, subject)
    if "grade" in fields:
        sets.append("grade = :g"); p["g"] = grade or None
    if "summary" in fields:
        sets.append("summary = :sum"); p["sum"] = summary or ""
    if "sort_order" in fields and sort_order is not None:
        sets.append("sort_order = :so"); p["so"] = sort_order
    await db.execute(text(f"UPDATE lab_experiments SET {', '.join(sets)} WHERE id = :i"), p)
    return None


async def new_version(db: AsyncSession, admin_id: int | None, exp_id: int, spec: dict, report, note: str | None, owner: int | None = None) -> int:
    e = await _exp(db, exp_id, lock=True, owner=owner)
    errs = check_spec_basic(spec)
    if errs:
        raise AppException("规格不合法：" + "；".join(errs[:5]))
    if spec["meta"]["code"] != e["code"]:
        raise AppException(f"规格里的 meta.code 必须保持为 {e['code']}（实验标识不能改）")
    subj = (await db.execute(text("SELECT lower(code) FROM subjects WHERE id = :s"), {"s": e["subject_id"]})).scalar()
    spec = merge_meta(spec, e["name"], subj, e["grade"])
    vid = await _insert_version(db, exp_id, spec, report, note, admin_id)
    # 新版本取代还在审核中的旧版本
    await db.execute(text("UPDATE lab_experiment_versions SET review_status = 'none' WHERE experiment_id = :i AND review_status = 'pending' AND id <> :v"), {"i": exp_id, "v": vid})
    await db.execute(text("UPDATE lab_experiments SET current_version_id = :v, status = :st, updated_by = :by, updated_at = now() WHERE id = :i"),
                     {"v": vid, "st": status_after_new_version(e["status"]), "by": admin_id, "i": exp_id})
    return vid


async def _version_row(db: AsyncSession, exp_id: int, version_id: int) -> dict:
    r = (await db.execute(text("SELECT id, check_status, review_status FROM lab_experiment_versions WHERE id = :v AND experiment_id = :e FOR UPDATE"), {"v": version_id, "e": exp_id})).mappings().first()
    if not r:
        raise AppException("版本不存在", 404)
    return dict(r)


async def submit_review(db: AsyncSession, admin_id: int, exp_id: int, version_id: int) -> None:
    e = await _exp(db, exp_id, lock=True)
    v = await _version_row(db, exp_id, version_id)
    try:
        can_submit(v["check_status"], v["review_status"])
    except ValueError as ex:
        raise AppException(str(ex))
    await db.execute(text("UPDATE lab_experiment_versions SET review_status = 'pending', review_note = NULL, reviewed_by = NULL, reviewed_at = NULL WHERE id = :v"), {"v": version_id})
    if e["status"] in ("draft", "approved") and e["current_version_id"] == version_id:
        await db.execute(text("UPDATE lab_experiments SET status = 'in_review', updated_at = now() WHERE id = :i"), {"i": exp_id})


async def review(db: AsyncSession, admin_id: int, exp_id: int, version_id: int, decision: str, note: str | None, checked: int) -> str:
    e = await _exp(db, exp_id, lock=True)
    v = await _version_row(db, exp_id, version_id)
    try:
        can_review(v["review_status"], decision, note, checked)
    except ValueError as ex:
        raise AppException(str(ex))
    new = "approved" if decision == "approve" else "rejected"
    await db.execute(text("UPDATE lab_experiment_versions SET review_status = :r, review_note = :n, reviewed_by = :by, reviewed_at = now() WHERE id = :v"),
                     {"r": new, "n": (note or None) and note[:500], "by": admin_id, "v": version_id})
    if e["status"] == "in_review" and e["current_version_id"] == version_id:
        await db.execute(text("UPDATE lab_experiments SET status = :s, updated_at = now() WHERE id = :i"), {"s": "approved" if new == "approved" else "draft", "i": exp_id})
    return new


async def publish(db: AsyncSession, admin_id: int, exp_id: int, version_id: int | None) -> int:
    """启用：把一个审核通过的版本设为学生可见版本（不传版本 = 当前版本，停用后重新启用则用上次上架的版本）"""
    e = await _exp(db, exp_id, lock=True)
    vid = version_id or (e["published_version_id"] if e["status"] == "offline" and e["published_version_id"] else e["current_version_id"])
    if not vid:
        raise AppException("没有可启用的版本")
    v = await _version_row(db, exp_id, vid)
    try:
        can_publish(v["review_status"])
    except ValueError as ex:
        raise AppException(str(ex))
    await db.execute(text("UPDATE lab_experiments SET published_version_id = :v, status = 'published', updated_by = :by, updated_at = now() WHERE id = :i"), {"v": vid, "by": admin_id, "i": exp_id})
    return vid


async def set_offline(db: AsyncSession, admin_id: int, exp_id: int) -> None:
    e = await _exp(db, exp_id, lock=True)
    if e["status"] != "published":
        raise AppException("只有已启用的实验可以停用")
    await db.execute(text("UPDATE lab_experiments SET status = 'offline', updated_by = :by, updated_at = now() WHERE id = :i"), {"by": admin_id, "i": exp_id})


async def delete(db: AsyncSession, admin_id: int | None, exp_id: int, owner: int | None = None) -> None:
    e = await _exp(db, exp_id, lock=True, owner=owner)
    try:
        if owner is None:
            can_delete(e["status"])             # 学生自建的实验随时可以删
    except ValueError as ex:
        raise AppException(str(ex))
    await db.execute(text("UPDATE lab_experiments SET deleted_at = :t, updated_by = :by WHERE id = :i"), {"t": datetime.now(UTC), "by": admin_id, "i": exp_id})


# ── 学生端：只读已启用的版本 ──
def grade_matches(lab_grade: str | None, student_grade: str | None) -> bool:
    """公共实验按学生年级过滤：实验没写年级（通用）→ 都能看；学生没设置年级 → 都能看；否则必须同一个年级"""
    return not lab_grade or not student_grade or lab_grade.strip() == student_grade.strip()


async def grade_name(db: AsyncSession, grade_code: str | None) -> str | None:
    """学生档案里存的是年级代码（G8），实验里写的是年级名称（初二）"""
    if not grade_code:
        return None
    return (await db.execute(text("SELECT name FROM grades WHERE code = :c LIMIT 1"), {"c": grade_code})).scalar()


async def student_list(db: AsyncSession, student_grade: str | None = None) -> list[dict]:
    rows = (await db.execute(text(f"{_LIST_SELECT} AND e.status = 'published' AND pv.id IS NOT NULL ORDER BY e.sort_order, e.id"))).mappings().all()
    rows = [r for r in rows if grade_matches(r["grade"], student_grade)]
    out = []
    for r in rows:
        it = _item(r)
        for k in ("status", "current_version", "published_version_no", "created_at", "updated_at", "sort_order"):
            it.pop(k, None)
        out.append(it)
    return out


async def student_spec(db: AsyncSession, code: str) -> dict:
    r = (await db.execute(text("""SELECT pv.spec FROM lab_experiments e JOIN lab_experiment_versions pv ON pv.id = e.published_version_id
        WHERE e.code = :c AND e.status = 'published' AND e.deleted_at IS NULL"""), {"c": code})).first()
    if not r:
        raise AppException("实验不存在或已停用", 404)
    return r[0]


# ── 学生自建实验：只有创建者本人能看到和使用 ──
MINE_MAX = 20                   # 每位学生最多自建多少个实验（删除后可再建）


async def mine_list(db: AsyncSession, student_id: int) -> list[dict]:
    rows = (await db.execute(text(f"{_LIST_BASE} AND e.owner_student_id = :o ORDER BY e.updated_at DESC, e.id DESC"), {"o": student_id})).mappings().all()
    out = []
    for r in rows:
        it = _item(r)
        for k in ("sort_order", "created_at"):
            it.pop(k, None)
        it["playable"] = r["pv_no"] is not None              # 有自检通过的版本才能做实验
        out.append(it)
    return out


async def mine_create(db: AsyncSession, student_id: int, name: str, subject: str, grade: str | None, summary: str) -> int:
    n = (await db.execute(text("SELECT count(*) FROM lab_experiments WHERE owner_student_id = :o AND deleted_at IS NULL"), {"o": student_id})).scalar_one()
    if n >= MINE_MAX:
        raise AppException(f"最多自建 {MINE_MAX} 个实验，请先删除不用的")
    return await create(db, None, name, subject, grade, summary, 0, None, None, owner=student_id)


async def mine_play_spec(db: AsyncSession, student_id: int, exp_id: int) -> dict:
    """自己的实验里「可用的版本」（最近一次自检通过的）；还没有可用版本时 404"""
    await _exp(db, exp_id, owner=student_id)
    r = (await db.execute(text("""SELECT pv.spec FROM lab_experiments e JOIN lab_experiment_versions pv ON pv.id = e.published_version_id
        WHERE e.id = :i"""), {"i": exp_id})).first()
    if not r:
        raise AppException("这个实验还没有可用的版本，先去和 AI 描述一下想做什么", 404)
    return r[0]
