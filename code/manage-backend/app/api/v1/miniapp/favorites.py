"""小程序端题目收藏 / 收藏夹

- 答题页右上角五角星：POST /favorites 收藏，DELETE /favorites/{question_id} 取消收藏（都是幂等的）
- 收藏夹页：GET /favorites/outline 「收藏夹 → 单元 → 知识点」统计树（只含当前学期）
- 点任意一级进入训练：POST /training/session，training_dimension=FAVORITES
"""
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.response import ok_response
from app.dependencies import get_current_student
from app.models.knowledge import Grade, Subject
from app.models.question import Question
from app.models.student import QuestionFavorite, Student
from app.services import wrong_files, wrong_scope, wrong_training

router = APIRouter()


class FavoriteReq(BaseModel):
    question_id: int


@router.post("", summary="收藏题目")
async def add_favorite(
    body: FavoriteReq,
    student: Student = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    if not (await db.execute(select(Question.id).where(Question.id == body.question_id))).first():
        raise AppException("题目不存在", 404)
    exists = (await db.execute(
        select(QuestionFavorite.id).where(
            QuestionFavorite.student_id == student.id, QuestionFavorite.question_id == body.question_id
        )
    )).first()
    if not exists:
        db.add(QuestionFavorite(student_id=student.id, question_id=body.question_id, created_at=datetime.now(UTC)))
        await db.commit()
    return ok_response({"question_id": body.question_id, "is_favorite": True}, "已收藏")


@router.delete("/{question_id}", summary="取消收藏")
async def remove_favorite(
    question_id: int,
    student: Student = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        delete(QuestionFavorite).where(
            QuestionFavorite.student_id == student.id, QuestionFavorite.question_id == question_id
        )
    )
    await db.commit()
    return ok_response({"question_id": question_id, "is_favorite": False}, "已取消收藏")


@router.get("/status", summary="查询一批题目是否已收藏")
async def favorite_status(
    question_ids: str = Query(..., description="题目 id，逗号分隔"),
    student: Student = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    ids = [int(x) for x in question_ids.split(",") if x.strip().isdigit()]
    rows = (await db.execute(
        select(QuestionFavorite.question_id).where(
            QuestionFavorite.student_id == student.id, QuestionFavorite.question_id.in_(ids)
        )
    )).scalars().all() if ids else []
    return ok_response({"favorite_ids": list(rows)})


@router.get("/count", summary="收藏题数（入口卡片显示用）")
async def favorite_count(
    subject_code: str = Query(...),
    student: Student = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """题目去重；资料里有年级学期时只算当前学期，与收藏夹页最外层一致"""
    if student.grade and student.semester:
        return ok_response({"count": (await wrong_scope.favorites_outline(db, student, subject_code))["count"]})
    qs = await wrong_scope.favorite_questions(db, student.id, subject_code)
    return ok_response({"count": len({q[0] for q in qs})})


@router.get("/outline", summary="收藏夹：单元 → 知识点统计树")
async def favorites_outline(
    subject_code: str = Query(...),
    student: Student = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    grade_rows = (await db.execute(
        select(Grade).join(Subject, Grade.subject_id == Subject.id).where(Subject.code == subject_code)
    )).scalars().all()
    grade_options = sorted(
        ({"code": g.code, "name": g.name} for g in grade_rows),
        key=lambda x: int(x["code"][1:]) if x["code"][1:].isdigit() else 99,
    )
    base = {
        "need_profile": False,
        "grade": None,
        "semester": None,
        "grade_options": grade_options,
        "semester_options": [{"code": c, "name": n} for c, n in wrong_scope.SEMESTER_NAMES.items()],
        "tree": {"count": 0, "chapters": []},
    }
    if not student.grade or not student.semester:
        return ok_response({**base, "need_profile": True})
    g = next((x for x in grade_rows if x.code == student.grade), None)
    base["grade"] = {"code": student.grade, "name": g.name if g else student.grade}
    base["semester"] = {
        "code": student.semester,
        "name": wrong_scope.SEMESTER_NAMES.get(student.semester, student.semester),
    }
    base["tree"] = await wrong_scope.favorites_outline(db, student, subject_code)
    return ok_response(base)


# ── 「我的收藏夹」（网页端）：概览、筛选列表、详情、加入错题本 ─────────────────────────
_POOL = "q.status = 'published' AND q.is_active"


@router.get("/mine/overview", summary="我的收藏夹：概览（总数、已在错题本的数量、各学科数量）")
async def mine_overview(student: Student = Depends(get_current_student), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(text(f"""
        SELECT sb.code, sb.name, count(*) n, count(w.id) in_book
        FROM question_favorites f JOIN questions q ON q.id = f.question_id AND {_POOL}
        LEFT JOIN subjects sb ON sb.id = q.subject_id
        LEFT JOIN wrong_answer_records w ON w.student_id = f.student_id AND w.question_id = q.id
        WHERE f.student_id = :sid GROUP BY 1, 2"""), {"sid": student.id})).mappings().all()
    return ok_response({"total": sum(r["n"] for r in rows), "in_book": sum(r["in_book"] for r in rows),
                        "by_subject": {r["code"]: {"name": r["name"], "count": r["n"]} for r in rows if r["code"]}})


@router.get("/mine/items", summary="我的收藏夹：收藏的题（按学科 / 是否已在错题本 / 题干关键字筛选，分页）")
async def mine_items(
    subject_code: str | None = None,
    in_book: str = Query("all", pattern="^(all|yes|no)$"),
    keyword: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(12, ge=1, le=50),
    student: Student = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    where, p = ["f.student_id = :sid"], {"sid": student.id}
    if subject_code:
        where.append("sb.code = :sc"); p["sc"] = subject_code
    if keyword and keyword.strip():
        where.append("q.stem ILIKE :kw"); p["kw"] = f"%{keyword.strip()}%"
    if in_book == "yes":
        where.append("w.id IS NOT NULL")
    elif in_book == "no":
        where.append("w.id IS NULL")
    base = f"""FROM question_favorites f JOIN questions q ON q.id = f.question_id AND {_POOL}
        LEFT JOIN subjects sb ON sb.id = q.subject_id
        LEFT JOIN wrong_answer_records w ON w.student_id = f.student_id AND w.question_id = q.id
        WHERE {' AND '.join(where)}"""
    total = (await db.execute(text(f"SELECT count(*) {base}"), p)).scalar_one()
    rows = (await db.execute(text(f"""SELECT q.id, left(q.stem, 160) stem_preview, q.question_type, q.difficulty, q.primary_power power, q.knowledge_point_ids kps,
            sb.code subject_code, sb.name subject, f.created_at favorited_at, (w.id IS NOT NULL) in_book {base}
        ORDER BY f.created_at DESC, f.id DESC LIMIT :n OFFSET :o"""), {**p, "n": size, "o": (page - 1) * size})).mappings().all()
    ids = {i for r in rows for i in (r["kps"] or []) if isinstance(i, int)}
    names = {r[0]: r[1] for r in (await db.execute(text("SELECT id, name FROM knowledge_points WHERE id = ANY(:ids)"), {"ids": list(ids)})).all()} if ids else {}
    items = [{"question_id": r["id"], "stem_preview": r["stem_preview"], "question_type": r["question_type"], "difficulty": r["difficulty"], "power": r["power"],
              "knowledge_points": [{"id": i, "name": names.get(i, "")} for i in (r["kps"] or []) if isinstance(i, int)],
              "subject": r["subject"], "subject_code": r["subject_code"], "favorited_at": r["favorited_at"], "in_wrong_book": r["in_book"]} for r in rows]
    return ok_response({"items": items, "total": total, "page": page, "size": size})


@router.get("/mine/{question_id}", summary="我的收藏夹：收藏题详情（题干、选项、标准答案与解析）")
async def mine_detail(question_id: int, student: Student = Depends(get_current_student), db: AsyncSession = Depends(get_db)):
    from app.services.wrong_review import answer_display, input_spec
    q = (await db.execute(select(Question).where(Question.id == question_id))).scalar_one_or_none()
    fav = (await db.execute(select(QuestionFavorite.created_at).where(QuestionFavorite.student_id == student.id, QuestionFavorite.question_id == question_id))).first()
    if not q or not fav:
        raise AppException("这道题不在你的收藏夹里", 404)
    sub = (await db.execute(text("SELECT code, name FROM subjects WHERE id = :s"), {"s": q.subject_id})).first()
    kp_ids = [i for i in (q.knowledge_point_ids or []) if isinstance(i, int)]
    kps = [{"id": r[0], "name": r[1]} for r in (await db.execute(text("SELECT id, name FROM knowledge_points WHERE id = ANY(:ids)"), {"ids": kp_ids})).all()] if kp_ids else []
    spec = input_spec(q.stem or "", q.question_type, q.answer, False)
    ref = answer_display(q.answer, None, None, q.solution)
    in_book = q.id in await wrong_training.in_book(db, student.id, [q.id])
    return ok_response({"question_id": q.id, "stem": spec["stem"], "options": spec["options"], "question_type": q.question_type, "difficulty": q.difficulty, "power": q.primary_power,
                        "subject": sub[1] if sub else None, "subject_code": sub[0] if sub else None, "knowledge_points": kps,
                        "image": q.image_url, "figure": wrong_files.url(q.figure_path), "favorited_at": fav[0], "in_wrong_book": in_book,
                        "correct_answer": ref["correct_answer"], "solution_text": ref["solution_text"], "common_error": q.common_error})


@router.post("/mine/{question_id}/wrong-book", summary="把收藏的这道题加入错题本（已在本里不重复建，幂等）")
async def mine_add_wrong(question_id: int, background: BackgroundTasks, student: Student = Depends(get_current_student), db: AsyncSession = Depends(get_db)):
    if not (await db.execute(select(QuestionFavorite.id).where(QuestionFavorite.student_id == student.id, QuestionFavorite.question_id == question_id))).first():
        raise AppException("这道题不在你的收藏夹里", 404)
    wrong, created = await wrong_training.add_to_book(db, student.id, question_id, f"favorite:{question_id}", None)
    await db.commit()
    return ok_response({"record_id": wrong.id, "created": created}, "已加入错题本" if created else "这道题已经在错题本里")
