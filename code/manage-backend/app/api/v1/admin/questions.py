"""题库管理路由 — §9.1"""
import asyncio
import base64
import io
from fastapi import APIRouter, Depends, Query, UploadFile, File, Form, HTTPException
from PIL import Image, ImageOps
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.question import Question

from app.core.response import ok_response
from app.core.llm import chat_vision
from app.dependencies import get_current_admin, get_db
from app.models.admin import AdminUser
from app.schemas.questions import QuestionCreateReq, PublishPayload, RejectReq, SetActiveReq, ContentUpdateReq, ReviewSaveReq, BatchIdsReq
from app.services.question_no import break_subquestions
from app.services import audit_service, exam_figure, exam_grading_config, exam_runner, questions_service, wrong_files

router = APIRouter()


@router.post("/questions/recognize-image", summary="识别图片中的题目文字")
async def recognize_image(
    file: UploadFile = File(...),
    _: AdminUser = Depends(get_current_admin),
):
    """上传图片，调用大模型视觉能力识别其中的文字内容，返回题目文本。"""
    allowed = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    content_type = file.content_type or "image/jpeg"
    if content_type not in allowed:
        raise HTTPException(status_code=400, detail="仅支持 JPG / PNG / WEBP / GIF 格式")

    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片大小不能超过 10MB")

    image_base64 = base64.b64encode(data).decode("utf-8")
    try:
        text = await chat_vision(image_base64, content_type)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"图片识别失败：{str(e)}")

    return ok_response({"stem": break_subquestions(text)}, "识别成功")


@router.post("/questions/recognize-figure", summary="识别图片中的配图并重画成系统风格（和试卷批改同一套），同步返回；没有配图 / 画不出来时返回 status=none / failed")
async def recognize_figure(
    file: UploadFile = File(...),
    stem: str = Form(""),
    db: AsyncSession = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    """校验通过的图保存在私有存储，返回 figure_path（保存题目时带上）和临时预览地址。费时较长（几十秒到两分钟）。"""
    cfg = await exam_grading_config.load(db)
    if not cfg.get("figure_redraw", True):
        return ok_response({"status": "disabled", "figure_path": None, "url": None})
    data = await file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片大小不能超过 10MB")
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:       # noqa: BLE001
        raise HTTPException(status_code=400, detail="无法读取这张图片")
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((exam_figure.MAX_SIDE, exam_figure.MAX_SIDE))
    do_call = exam_runner.make_call("grade_figure", cfg)
    res = await exam_figure.redraw(do_call, [im], "1", (stem or "")[:40].replace("\n", " "))
    if res.status != "ok" or not res.png:
        return ok_response({"status": "failed" if res.reason != "not_found" else "none", "figure_path": None, "url": None})
    path = exam_figure._save_png(res.png)
    return ok_response({"status": "ok", "figure_path": path, "url": wrong_files.url(path), "kind": res.kind})


@router.get("/knowledge-tree", summary="五级知识体系树")
async def get_knowledge_tree(
    db: AsyncSession = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    tree = await questions_service.get_knowledge_tree(db)
    return ok_response({"tree": tree})


@router.get("/questions", summary="题目列表")
async def list_questions(
    subject_id: int | None = Query(None),
    grade_id: int | None = Query(None),
    semester_id: int | None = Query(None),
    chapter_id: int | None = Query(None),
    knowledge_point_id: int | None = Query(None),
    status: str | None = Query(None),
    difficulty: str | None = Query(None),
    question_type: str | None = Query(None, description="题目类型：SINGLE_CHOICE / MULTIPLE_CHOICE / FILL_BLANK / TRUE_FALSE / APPLICATION"),
    is_active: bool | None = Query(None),
    keyword: str | None = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    params = dict(
        subject_id=subject_id, grade_id=grade_id, semester_id=semester_id,
        chapter_id=chapter_id, knowledge_point_id=knowledge_point_id,
        status=status, difficulty=difficulty, question_type=question_type, is_active=is_active, keyword=keyword,
        page=page, limit=limit,
    )
    data = await questions_service.get_list(db, params)
    items = [_question_to_dict(q) for q in data['list']]
    return ok_response({**data, 'list': items})



@router.get("/questions/stats", summary="题目状态统计")
async def question_stats(
    db: AsyncSession = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    result = (await db.execute(
        select(
            func.count().label('total'),
            func.sum(case((Question.status == 'draft', 1), else_=0)).label('draft'),
            func.sum(case((Question.status == 'analyzing', 1), else_=0)).label('analyzing'),
            func.sum(case((Question.status == 'pending_review', 1), else_=0)).label('pending_review'),
            func.sum(case((Question.status == 'published', 1), else_=0)).label('published'),
            func.sum(case((Question.status == 'archived', 1), else_=0)).label('archived'),
        ).where(Question.deleted_at.is_(None))
    )).one()
    return ok_response({
        'total': result.total or 0,
        'draft': result.draft or 0,
        'analyzing': result.analyzing or 0,
        'pending_review': result.pending_review or 0,
        'published': result.published or 0,
        'archived': result.archived or 0,
    })


@router.post("/questions/batch-analyze", summary="批量触发大模型分析")
async def batch_analyze(
    body: BatchIdsReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    ids = questions_service.normalize_batch_ids(body.question_ids)
    data, tasks = await questions_service.batch_analyze(db, ids)
    await audit_service.log(db, current_admin.id, "BATCH_ANALYZE_QUESTION", target_type="questions",
                            detail={"question_ids": ids, **{k: data[k] for k in ("success_count", "skipped_count", "failed_count")}})
    await db.commit()
    for qid, qround in tasks:
        asyncio.create_task(questions_service.run_analysis(qid, current_admin.id, qround))
    return ok_response(data, "批量分析任务已提交")


@router.post("/questions/batch-publish", summary="批量发布（使用最新大模型分析结果）")
async def batch_publish(
    body: BatchIdsReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    ids = questions_service.normalize_batch_ids(body.question_ids)
    data = await questions_service.batch_publish(db, ids)
    await audit_service.log(db, current_admin.id, "BATCH_PUBLISH_QUESTION", target_type="questions",
                            detail={"question_ids": ids, **{k: data[k] for k in ("success_count", "skipped_count", "failed_count")}})
    await db.commit()
    return ok_response(data, "批量发布完成")


@router.post("/questions/batch-delete", summary="批量软删除草稿题目")
async def batch_delete(
    body: BatchIdsReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    ids = questions_service.normalize_batch_ids(body.question_ids)
    data = await questions_service.batch_delete(db, ids)
    await audit_service.log(db, current_admin.id, "BATCH_DELETE_QUESTION", target_type="questions",
                            detail={"question_ids": ids, **{k: data[k] for k in ("success_count", "skipped_count", "failed_count")}})
    await db.commit()
    return ok_response(data, "批量删除完成")


@router.post("/questions/batch-activate", summary="批量启用训练题")
async def batch_activate(
    body: BatchIdsReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    ids = questions_service.normalize_batch_ids(body.question_ids)
    data = await questions_service.batch_set_active(db, ids, True)
    await audit_service.log(db, current_admin.id, "BATCH_ACTIVATE_QUESTION", target_type="questions",
                            detail={"question_ids": ids, **{k: data[k] for k in ("success_count", "skipped_count", "failed_count")}})
    await db.commit()
    return ok_response(data, "批量启用完成")


@router.post("/questions/batch-deactivate", summary="批量停用训练题")
async def batch_deactivate(
    body: BatchIdsReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    ids = questions_service.normalize_batch_ids(body.question_ids)
    data = await questions_service.batch_set_active(db, ids, False)
    await audit_service.log(db, current_admin.id, "BATCH_DEACTIVATE_QUESTION", target_type="questions",
                            detail={"question_ids": ids, **{k: data[k] for k in ("success_count", "skipped_count", "failed_count")}})
    await db.commit()
    return ok_response(data, "批量停用完成")


@router.get("/questions/{question_id}", summary="题目详情（含分析结果）")
async def get_question(
    question_id: int,
    db: AsyncSession = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    data = await questions_service.get_one(db, question_id)
    q = data['question']
    ana = data['latest_analysis']
    ana_dict = _analysis_to_dict(ana) if ana else None
    if ana_dict:
        ana_dict.update(await _resolve_ai_nodes(db, ana))
    return ok_response({
        **_question_to_dict(q),
        'latest_analysis': ana_dict,
    })


@router.post("/questions", summary="录入题目")
async def create_question(
    body: QuestionCreateReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    q = await questions_service.create(db, body, current_admin.id)
    qid, qstatus = q.id, q.status
    await audit_service.log(db, current_admin.id, "CREATE_QUESTION",
                            target_type="questions", target_id=str(qid))
    await db.commit()
    return ok_response({"question_id": qid, "status": qstatus}, "题目已保存为草稿")


@router.post("/questions/{question_id}/analyze", summary="触发大模型分析")
async def analyze_question(
    question_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    # 第一步：立即将状态改为 analyzing 并提交，前端可感知
    q = await questions_service.set_analyzing(db, question_id)
    qid, qround = q.id, q.analysis_round
    await audit_service.log(db, current_admin.id, "ANALYZE_QUESTION",
                            target_type="questions", target_id=str(qid))
    await db.commit()

    # 第二步：后台异步跑 LLM，传入已确认的 round 值避免时序问题
    asyncio.create_task(questions_service.run_analysis(question_id, current_admin.id, qround))

    return ok_response({"question_id": qid, "status": "analyzing", "analysis_round": qround}, "分析任务已提交，请稍候")


@router.post("/questions/{question_id}/publish", summary="发布题目（审核通过）")
async def publish_question(
    question_id: int,
    body: PublishPayload,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    q = await questions_service.publish(db, question_id, body, current_admin.id)
    qid, qstatus = q.id, q.status
    await audit_service.log(db, current_admin.id, "PUBLISH_QUESTION",
                            target_type="questions", target_id=str(qid))
    await db.commit()
    return ok_response({"question_id": qid, "status": qstatus, "embedding_status": q.embedding_status}, "题目已发布")


@router.patch("/questions/{question_id}/review", summary="保存审核页编辑结果（不改变状态）")
async def save_question_review(
    question_id: int,
    body: ReviewSaveReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    q = await questions_service.save_review(db, question_id, body)
    qid, qstatus = q.id, q.status
    await audit_service.log(db, current_admin.id, "SAVE_QUESTION_REVIEW",
                            target_type="questions", target_id=str(qid))
    await db.commit()
    return ok_response({"question_id": qid, "status": qstatus}, "审核结果已保存")


@router.post("/questions/{question_id}/reject", summary="驳回题目（自动重新分析）")
async def reject_question(
    question_id: int,
    body: RejectReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    q = await questions_service.reject(db, question_id, body.rejection_reason, current_admin.id)
    qid, qstatus, qround = q.id, q.status, q.analysis_round
    await audit_service.log(db, current_admin.id, "REJECT_QUESTION",
                            target_type="questions", target_id=str(qid))
    await db.commit()
    return ok_response({"question_id": qid, "status": qstatus, "analysis_round": qround}, "已驳回并重新触发分析")


@router.patch("/questions/{question_id}/status", summary="下架题目")
async def archive_question(
    question_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    q = await questions_service.archive(db, question_id)
    qid, qstatus = q.id, q.status
    await audit_service.log(db, current_admin.id, "ARCHIVE_QUESTION",
                            target_type="questions", target_id=str(qid))
    await db.commit()
    return ok_response({"question_id": qid, "status": qstatus}, "题目已下架")


@router.patch("/questions/{question_id}/active", summary="切换题目启用状态（停用/启用）")
async def set_question_active(
    question_id: int,
    body: SetActiveReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    q = await questions_service.set_active(db, question_id, body.is_active)
    action = "ACTIVATE_QUESTION" if body.is_active else "DEACTIVATE_QUESTION"
    await audit_service.log(db, current_admin.id, action,
                            target_type="questions", target_id=str(q.id))
    await db.commit()
    msg = "题目已启用" if body.is_active else "题目已停用"
    return ok_response({"question_id": q.id, "is_active": q.is_active}, msg)


@router.patch("/questions/{question_id}/content", summary="修改已发布/已停用题目内容")
async def update_question_content(
    question_id: int,
    body: ContentUpdateReq,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    q = await questions_service.update_content(db, question_id, body)
    qid = q.id
    await audit_service.log(db, current_admin.id, "UPDATE_QUESTION_CONTENT",
                            target_type="questions", target_id=str(qid))
    await db.commit()
    return ok_response({"question_id": qid}, "题目内容已保存")


@router.delete("/questions/{question_id}", summary="软删除草稿题目")
async def delete_question(
    question_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    await questions_service.delete(db, question_id)
    await audit_service.log(db, current_admin.id, "DELETE_QUESTION",
                            target_type="questions", target_id=str(question_id))
    await db.commit()
    return ok_response(None, "题目已删除")


# ── 序列化辅助 ────────────────────────────────────────────────

def _question_to_dict(q) -> dict:
    return {
        "id": q.id,
        "stem": q.stem,
        "image_url": q.image_url,
        "figure_url": wrong_files.url(q.figure_path),        # AI 重画的配图（临时地址，30 分钟有效）
        "subject_id": q.subject_id,
        "grade_id": q.grade_id,
        "semester_id": q.semester_id,
        "chapter_id": q.chapter_id,
        "knowledge_point_ids": q.knowledge_point_ids,
        "question_type": q.question_type,
        "answer": q.answer,
        "difficulty": q.difficulty,
        "solution": q.solution,
        "common_error": q.common_error,
        "power_solutions": q.power_solutions,
        "five_power_weights": q.five_power_weights,
        "primary_power": q.primary_power,
        "transfer_direction": q.transfer_direction,
        "status": q.status,
        "is_active": q.is_active,
        "analysis_round": q.analysis_round,
        "embedding_status": q.embedding_status,
        "created_by": q.created_by,
        "created_at": q.created_at,
        "updated_at": q.updated_at,
    }


async def _resolve_ai_nodes(db: AsyncSession, a) -> dict:
    """把分析记录里的 ai_*_id 解析为 {id, name} 嵌套对象，供审核页回显"""
    from app.models.knowledge import Subject, Grade, Semester, Chapter, KnowledgePoint

    async def one(model, pk):
        if not pk:
            return None
        row = (await db.execute(select(model).where(model.id == pk))).scalar_one_or_none()
        return {"id": row.id, "name": row.name} if row else None

    kp_ids = [int(i) for i in (a.ai_knowledge_point_ids or []) if str(i).isdigit()]
    kps = []
    if kp_ids:
        rows = (await db.execute(
            select(KnowledgePoint).where(KnowledgePoint.id.in_(kp_ids))
        )).scalars().all()
        by_id = {r.id: r for r in rows}
        kps = [{"id": i, "name": by_id[i].name} for i in kp_ids if i in by_id]

    return {
        "ai_subject":  await one(Subject,  a.ai_subject_id),
        "ai_grade":    await one(Grade,    a.ai_grade_id),
        "ai_semester": await one(Semester, a.ai_semester_id),
        "ai_chapter":  await one(Chapter,  a.ai_chapter_id),
        "ai_knowledge_points": kps,
    }


def _analysis_to_dict(a) -> dict:
    return {
        "id": a.id,
        "round": a.round,
        "rejection_reason_used": a.rejection_reason_used,
        "ai_subject_id": a.ai_subject_id,
        "ai_grade_id": a.ai_grade_id,
        "ai_semester_id": a.ai_semester_id,
        "ai_chapter_id": a.ai_chapter_id,
        "ai_knowledge_point_ids": a.ai_knowledge_point_ids,
        "ai_question_type": a.ai_question_type,
        "ai_answer": a.ai_answer,
        "ai_difficulty": a.ai_difficulty,
        "ai_solution": a.ai_solution,
        "ai_common_error": a.ai_common_error,
        "ai_power_solutions": a.ai_power_solutions,
        "ai_five_power_weights": a.ai_five_power_weights,
        "ai_transfer_directions": a.ai_transfer_directions,
        "analysis_status": a.analysis_status,
        "created_at": a.created_at,
    }
