"""后台学习者端错题本（学生 / 家长）— 录入错题、分析与 AI 解答、我的错题本、今日复习（06 §6.5，07 §17）

学生只能操作本人，家长只能操作已绑定的子女（需传 student_id）；所有接口先 resolve 出目标学生，再按该学生取数。
"""
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.response import ok_response
from app.dependencies import get_current_student_or_parent
from app.models.student import Student
from app.services import exam_grading_config, wrong_cause_review, wrong_external, wrong_figure, wrong_files, wrong_access, wrong_actions, wrong_book_query, wrong_practice, wrong_review

router = APIRouter()
IMAGE_READ_LIMIT = wrong_external.IMAGE_MAX + 1


async def target_student(who: tuple[Student, str], student_id: int | None, db: AsyncSession) -> Student:
    user, role = who
    bound = {c["student_id"] for c in await wrong_book_query.bound_children(db, user.id)} if role == "PARENT" else set()
    try:
        sid = wrong_access.resolve_student(role, user.id, student_id, bound)
    except PermissionError as e:
        raise AppException(str(e), 403)
    except ValueError as e:
        raise AppException(str(e))
    stu = user if sid == user.id else (await db.execute(select(Student).where(Student.id == sid, Student.deleted_at.is_(None)))).scalar_one_or_none()
    if not stu:
        raise AppException("学生不存在", 404)
    return stu


# ── 首页 / 我的错题本 ──
@router.get("/overview", summary="错题本首页概览")
async def overview(student_id: int | None = None, subject_code: str | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    return ok_response(await wrong_book_query.overview(db, stu.id, subject_code))


@router.get("/items", summary="我的错题列表")
async def items(student_id: int | None = None, subject_code: str | None = None, status: str = "pending", source: str = "all", keyword: str | None = None,
                page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50), who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    return ok_response(await wrong_book_query.list_items(db, stu.id, subject_code, status, source, keyword, page, size))


@router.get("/items/{record_id}", summary="错题详情")
async def item_detail(record_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    return ok_response(await wrong_book_query.item_detail(db, stu.id, record_id))


class ItemPatchReq(BaseModel):
    note: str | None = None
    error_cause: str | None = None       # 传了才修改；错因必填，传 null 等同「不确定，让 AI 判断」
    error_cause_mode: str | None = None  # pick（从字典选）/ custom（手写）/ unsure（不确定）；不传按 error_cause 是否有值判断
    error_cause_text: str | None = None  # custom 时的手写原话


@router.patch("/items/{record_id}", summary="写笔记 / 修改错因")
async def patch_item(record_id: str, body: ItemPatchReq, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    if "note" in body.model_fields_set:
        await wrong_book_query.update_note(db, stu.id, record_id, body.note)
    if body.model_fields_set & {"error_cause", "error_cause_mode", "error_cause_text"}:
        await wrong_book_query.set_cause(db, stu.id, record_id, body.error_cause, body.error_cause_mode, body.error_cause_text)
    await db.commit()
    return ok_response(None)


@router.post("/items/{record_id}/cause-suggestion/accept", summary="采纳 AI 的错因修改建议")
async def accept_cause_suggestion(record_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    await wrong_book_query.accept_suggestion(db, stu.id, record_id)
    await db.commit()
    return ok_response(None)


@router.post("/items/{record_id}/cause-suggestion/ignore", summary="忽略 AI 的错因修改建议")
async def ignore_cause_suggestion(record_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    await wrong_book_query.ignore_suggestion(db, stu.id, record_id)
    await db.commit()
    return ok_response(None)


@router.post("/items/{record_id}/remove", summary="移出错题本（仅外部录入的题，软删除）")
async def remove_item(record_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    await wrong_actions.remove_item(db, stu.id, record_id)
    await db.commit()
    return ok_response(None)


@router.post("/items/{record_id}/mastered", summary="手动标记已掌握（不覆盖系统算出的掌握概率）")
async def mark_mastered(record_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    data = await wrong_actions.mark_mastered(db, stu.id, record_id)
    await db.commit()
    return ok_response(data)


# ── 今日复习 ──
@router.get("/review/today", summary="今日复习队列")
async def review_today(student_id: int | None = None, subject_code: str | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    return ok_response(await wrong_book_query.review_today(db, stu.id, subject_code))


class ResultReq(BaseModel):
    result: str


@router.post("/review/{record_id}/result", summary="提交复习结果（旧的自评接口，已被 submit 取代，过渡期保留）", deprecated=True)
async def review_result(record_id: str, body: ResultReq, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    data = await wrong_book_query.submit_review(db, stu.id, record_id, body.result)
    await db.commit()
    return ok_response(data)


class ReviewSubmitReq(BaseModel):
    student_answer: str | None = None          # 单选 'C'、多选 'CD'、判断 '对'、应用题 / 拍照题的作答文本
    student_answers: list[str] | None = None   # 填空题按空作答
    final_answer: str | None = None            # 应用题的「最终答案」一栏


@router.post("/review/{record_id}/submit", summary="今日复习：提交作答，系统判分并更新轮次 / 掌握度")
async def review_submit(record_id: str, body: ReviewSubmitReq, bg: BackgroundTasks, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    data = await wrong_review.submit(db, stu.id, record_id, body.student_answer, body.student_answers, body.final_answer)
    await db.commit()
    if data.get("judged") == "wrong":      # 做错：后台让 AI 结合这次作答重判错因（失败不影响答题；每天最多一次）
        bg.add_task(wrong_cause_review.reconsider, record_id)
    return ok_response(data)


@router.post("/review/{record_id}/reveal", summary="今日复习：查看答案（作答前查看记为不会做，提交后查看不改结果）")
async def review_reveal(record_id: str, bg: BackgroundTasks, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    data = await wrong_review.reveal(db, stu.id, record_id)
    await db.commit()
    if data.get("penalized"):              # 作答前直接看答案 = 不会做
        bg.add_task(wrong_cause_review.reconsider, record_id)
    return ok_response(data)


class SelfJudgeReq(BaseModel):
    result: str   # correct / wrong


@router.post("/review/{record_id}/self-judge", summary="今日复习：AI 判不了时对照答案自评")
async def review_self_judge(record_id: str, body: SelfJudgeReq, bg: BackgroundTasks, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    data = await wrong_review.self_judge(db, stu.id, record_id, body.result)
    await db.commit()
    if data.get("judged") == "wrong":
        bg.add_task(wrong_cause_review.reconsider, record_id)
    return ok_response(data)


# ── 举一反三 ──
@router.post("/items/{record_id}/similar", summary="举一反三：按这道错题的知识点出一组同类新题")
async def similar_start(record_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    data = await wrong_practice.start(db, stu.id, record_id)
    await db.commit()
    return ok_response(data)


class PracticeAnswerReq(ReviewSubmitReq):
    index: int                     # 这组里的第几道（从 0 开始）
    time_spent_sec: int = 0


@router.post("/items/{record_id}/similar/{session_id}/answer", summary="举一反三：提交一道题的作答，判分并回写原错题掌握度")
async def similar_answer(record_id: str, session_id: str, body: PracticeAnswerReq, bg: BackgroundTasks, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    data = await wrong_practice.answer(db, stu.id, record_id, session_id, body.index, body.student_answer, body.student_answers, body.final_answer, body.time_spent_sec)
    await db.commit()
    if data.get("is_correct") is False and not data.get("already_answered"):   # 举一反三里又做错
        bg.add_task(wrong_cause_review.reconsider, record_id)
    return ok_response(data)


@router.post("/items/{record_id}/similar/{session_id}/complete", summary="举一反三：结束这组练习")
async def similar_complete(record_id: str, session_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    data = await wrong_practice.complete(db, stu.id, record_id, session_id)
    await db.commit()
    return ok_response(data)


# ── 录入错题：识别 + 分析 + AI 解答 ──
@router.post("/external", summary="录入错题（拍照 / 手输），提交后异步识别分析并生成 AI 解答")
async def create_external(
    bg: BackgroundTasks,
    subject_code: str = Form(...),
    student_id: int | None = Form(None),
    stem_text: str | None = Form(None),
    student_answer: str | None = Form(None),
    student_note: str | None = Form(None),
    source_note: str | None = Form(None),
    image: UploadFile | None = File(None),
    who=Depends(get_current_student_or_parent),
    db: AsyncSession = Depends(get_db),
):
    stu = await target_student(who, student_id, db)
    raw = await image.read(IMAGE_READ_LIMIT) if image else None
    item = await wrong_external.create_item(db, who[0].id, who[1], stu, subject_code, source_note, stem_text, raw or None, student_answer, student_note)
    item_id = item.id
    await db.commit()
    bg.add_task(wrong_external.run_recognition, item_id)
    return ok_response({"item_id": item_id, "status": "parsing"})


async def _item_view(db: AsyncSession, student_id: int, item_id: str) -> dict:
    await wrong_external.owned_item(db, item_id, student_id)
    d = await wrong_external.get_item(db, item_id)
    cause = None
    if d.get("error_cause"):
        r = (await db.execute(text("SELECT label, power FROM wb_error_causes WHERE code = :c"), {"c": d["error_cause"]})).first()
        cause = {"code": d["error_cause"], "name": r[0] if r else d["error_cause"], "power": r[1] if r else None}
    low = []
    if d.get("confidence") is not None and d.get("needs_attention"):
        low.append("knowledge_points" if (d.get("unmapped_kps") or not d["knowledge_points"]) else "overall")
    causes = [{"code": c["code"], "name": c["label"], "power": c["power"], "desc": c["description"]} for c in await wrong_external._causes(db) if c["is_active"]]
    return {
        "id": d["id"], "status": d["status"], "fail_reason": d["fail_reason"], "subject": d["subject"], "source_note": d["source_note"],
        "stem_text": d["stem_text"], "image": wrong_files.url(d["image_path"]), "figure": wrong_figure.figure_view(d["figure_status"], d["figure_path"], d["has_figure"]), "student_answer": d["student_answer"], "student_note": d["student_note"],
        "knowledge_points": d["knowledge_points"], "unmapped_knowledge_points": d["unmapped_kps"], "question_type": d["question_type"], "difficulty": d["difficulty"],
        "error_cause": cause, "error_cause_mode": d.get("error_cause_mode"), "error_cause_text": d.get("error_cause_text"),
        "power_tip": wrong_book_query.power_tip(cause["power"] if cause else None), "primary_power": d["primary_power"],
        "confidence": d["confidence"], "needs_attention": d["needs_attention"], "low_confidence_fields": low,
        "ai_solution": d["ai_solution"], "kp_candidates": d["candidates"], "cause_options": causes,
        "created_at": d["created_at"],
    }


@router.get("/external", summary="我录入的题（识别中 / 待确认 / 失败）")
async def list_external(student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    res = await wrong_external.list_items(db, None, stu.id, 1, 50)
    items = [i for i in res["items"] if i["status"] in ("parsing", "analyzing", "to_confirm", "failed")]
    return ok_response({"items": items})


@router.get("/external/{item_id}", summary="查看识别分析进度与结果（前端轮询）")
async def get_external(item_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    return ok_response(await _item_view(db, stu.id, item_id))


@router.post("/external/{item_id}/figure/redraw", summary="重画这道题的配图（没生成 / 失败时用）；后台异步，前端轮询查看")
async def redraw_external_figure(item_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    item = await wrong_external.owned_item(db, item_id, stu.id, for_update=True)
    if not (await exam_grading_config.load(db)).get("figure_redraw", True):
        raise AppException("题图重画暂未开放", 403)
    if not item.image_path:
        raise AppException("这道题没有图片，无法生成配图")
    if item.figure_status == "pending":
        return ok_response({"figure_status": "pending"})
    await wrong_figure.mark_pending(db, item)
    await db.commit()
    wrong_figure.spawn(item_id)
    return ok_response({"figure_status": "pending"})


@router.patch("/external/{item_id}", summary="核对时修改识别结果")
async def patch_external(item_id: str, body: dict, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    await wrong_external.update_item(db, item_id, stu.id, body)
    await db.commit()
    return ok_response(await _item_view(db, stu.id, item_id))


@router.post("/external/{item_id}/confirm", summary="确认入本（录入者自己确认）")
async def confirm_external(item_id: str, body: dict | None = None, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    if body:
        await wrong_external.update_item(db, item_id, stu.id, body)
    rec = await wrong_external.confirm(db, item_id, stu.id)
    rid = rec.id
    await db.commit()
    return ok_response({"record_id": rid})


@router.post("/external/{item_id}/discard", summary="暂不入本")
async def discard_external(item_id: str, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    await wrong_external.discard(db, item_id, stu.id)
    await db.commit()
    return ok_response(None)


@router.post("/external/{item_id}/retry", summary="重新识别（不扣次数）")
async def retry_external(item_id: str, bg: BackgroundTasks, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    await wrong_external.retry(db, item_id, stu.id)
    await db.commit()
    bg.add_task(wrong_external.run_recognition, item_id)
    return ok_response({"item_id": item_id, "status": "parsing"})


class RegenReq(BaseModel):
    power_view: str | None = None


@router.post("/external/{item_id}/solution/regenerate", summary="换一种思路 / 重新生成 AI 解答")
async def regenerate_solution(item_id: str, body: RegenReq, student_id: int | None = None, who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    stu = await target_student(who, student_id, db)
    item = await wrong_external.owned_item(db, item_id, stu.id)
    if item.status not in ("to_confirm", "confirmed") or not (item.stem_text or "").strip():
        raise AppException("现在还不能生成解答")
    await wrong_external.generate_solution(db, item, body.power_view)
    await db.commit()
    return ok_response({"ai_solution": item.ai_solution})
