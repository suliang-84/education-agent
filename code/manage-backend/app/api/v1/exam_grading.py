"""后台学习者端试卷批改（仅学生）— 上传、识别、校对、判分、改判与重判、入错题本、试卷管理（06 §6.6，13 号设计书 §7）

所有接口只认学生令牌（get_current_web_student），按当前学生取数，不接收 student_id；访问别人的试卷一律 404。
识别 / 判分在请求提交后由 BackgroundTasks 启动：先 commit，再 release_queue 放行排队任务，再把放行的任务交给后台执行。
"""
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.response import ok_response
from app.dependencies import get_current_web_student
from app.models.student import Student
from app.services import (
    exam_figure,
    exam_grading_config,
    exam_paper,
    exam_review,
    exam_runner,
    exam_to_wrong_book,
)

router = APIRouter()


class FigureRedrawReq(BaseModel):
    question_ids: list[str] | None = None


class RenameReq(BaseModel):
    title: str


class BatchDeleteReq(BaseModel):
    ids: list[str] = Field(max_length=50)


class RegradeReq(BaseModel):
    keep_overrides: bool = True


class OverrideReq(BaseModel):
    result: str


class RejudgeReq(BaseModel):
    student_note: str = ""


class RetryPagesReq(BaseModel):
    page_nos: list[int] | None = None


class ToWrongBookReq(BaseModel):
    question_ids: list[str] | None = None


async def _read_images(files: list[UploadFile], db: AsyncSession) -> list[bytes]:
    """读上传的图片：每张多读 1 字节用来发现超限，页数超限的多余文件不读（防止一次吃掉太多内存）"""
    cfg = await exam_grading_config.load(db)
    limit = cfg["max_image_mb"] * 1024 * 1024 + 1
    return [await f.read(limit) for f in files[: cfg["max_pages"] + 1]]


async def _commit_and_start(db: AsyncSession, bg: BackgroundTasks, student_id: int) -> None:
    """提交后放行该学生排队中的任务并交给后台执行（exam_runner.start 在调用时才取，测试可替换）"""
    await db.commit()
    starts = await exam_runner.release_queue(db, student_id)
    await db.commit()
    for paper_id, stage in starts:
        bg.add_task(exam_runner.start, paper_id, stage)


# ── 试卷 ──
@router.post("/papers", summary="上传试卷（多张图片，一张一页），提交后异步识别")
async def create_paper(
    bg: BackgroundTasks,
    subject_code: str = Form(...),
    title: str | None = Form(None),
    grade_code: str | None = Form(None),
    images: list[UploadFile] = File(...),
    student: Student = Depends(get_current_web_student),
    db: AsyncSession = Depends(get_db),
):
    paper = await exam_paper.create_paper(db, student, subject_code, title, grade_code, await _read_images(images, db))
    paper_id, status = paper.id, paper.status
    await _commit_and_start(db, bg, student.id)
    return ok_response({"paper_id": paper_id, "status": status})


@router.get("/papers", summary="我的试卷列表（筛选 / 搜索 / 排序 / 分页）")
async def list_papers(
    subject_code: str | None = Query(None),
    status: str | None = Query(None, description="可逗号分隔多个"),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    keyword: str | None = Query(None),
    sort: str = Query("created_desc"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    student: Student = Depends(get_current_web_student),
    db: AsyncSession = Depends(get_db),
):
    return ok_response(await exam_paper.list_papers(db, student.id, subject_code=subject_code, status=status, date_from=date_from, date_to=date_to,
                                                    keyword=keyword, sort=sort, page=page, limit=limit))


@router.post("/papers/batch-delete", summary="批量删除试卷（软删除，不影响已入本的错题）")
async def batch_delete(body: BatchDeleteReq, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    n = await exam_paper.delete_papers(db, student.id, body.ids)
    await db.commit()
    return ok_response({"deleted": n})


@router.get("/papers/{paper_id}", summary="试卷详情（页图、逐题内容与判定；前端轮询用）")
async def paper_detail(paper_id: str, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    return ok_response(await exam_paper.paper_detail(db, await exam_paper.owned_paper(db, paper_id, student.id)))


@router.patch("/papers/{paper_id}", summary="修改试卷名称")
async def rename(paper_id: str, body: RenameReq, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    paper = await exam_paper.rename_paper(db, paper_id, student.id, body.title)
    out = {"id": paper.id, "title": paper.title}
    await db.commit()
    return ok_response(out)


@router.delete("/papers/{paper_id}", summary="删除试卷（软删除，页图保留，已入本的错题不受影响）")
async def delete_paper(paper_id: str, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    await exam_paper.owned_paper(db, paper_id, student.id)
    n = await exam_paper.delete_papers(db, student.id, [paper_id])
    await db.commit()
    return ok_response({"deleted": n})


@router.post("/papers/{paper_id}/retry", summary="失败的试卷重试（按失败阶段）")
async def retry(paper_id: str, bg: BackgroundTasks, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    paper = await exam_review.retry(db, paper_id, student.id)
    status = paper.status
    await _commit_and_start(db, bg, student.id)
    return ok_response({"status": status})


@router.post("/papers/{paper_id}/regrade", summary="重新批改（让 AI 重新判分，可选保留学生改判）")
async def regrade(paper_id: str, bg: BackgroundTasks, body: RegradeReq | None = None, student: Student = Depends(get_current_web_student),
                  db: AsyncSession = Depends(get_db)):
    paper = await exam_review.regrade(db, paper_id, student.id, (body or RegradeReq()).keep_overrides)
    status = paper.status
    await _commit_and_start(db, bg, student.id)
    return ok_response({"status": status})


@router.post("/papers/{paper_id}/figures/redraw", summary="重画含图题的图（缺省 = 全部还没做过 / 失败的含图题）；后台异步，返回已排队的题数")
async def redraw_figures(paper_id: str, bg: BackgroundTasks, body: FigureRedrawReq | None = None, student: Student = Depends(get_current_web_student),
                         db: AsyncSession = Depends(get_db)):
    paper = await exam_paper.owned_paper(db, paper_id, student.id)
    if not (await exam_grading_config.load(db)).get("figure_redraw", True):
        raise AppException("题图重画功能暂未开放", 400, "EXAM-013")
    n = await exam_figure.mark_pending(db, paper.id, body.question_ids if body else None, retry=True)
    pid = paper.id
    await db.commit()
    if n:
        bg.add_task(exam_figure.run_paper, pid)
    return ok_response({"pending": n})


@router.post("/papers/{paper_id}/confirm", summary="确认校对并开始判分")
async def confirm(paper_id: str, bg: BackgroundTasks, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    paper = await exam_review.confirm(db, paper_id, student.id)
    status = paper.status
    await _commit_and_start(db, bg, student.id)
    return ok_response({"status": status})


@router.post("/papers/{paper_id}/pages", summary="待校对时补传页（只识别新页并追加题目）")
async def add_pages(paper_id: str, bg: BackgroundTasks, images: list[UploadFile] = File(...), student: Student = Depends(get_current_web_student),
                    db: AsyncSession = Depends(get_db)):
    paper = await exam_review.add_pages(db, student, paper_id, await _read_images(images, db))
    out = {"status": paper.status, "page_count": paper.page_count}
    await _commit_and_start(db, bg, student.id)
    return ok_response(out)


@router.post("/papers/{paper_id}/pages/retry", summary="待校对时重试识别失败的页（缺省 = 全部失败的页）")
async def retry_pages(paper_id: str, bg: BackgroundTasks, body: RetryPagesReq | None = None, student: Student = Depends(get_current_web_student),
                      db: AsyncSession = Depends(get_db)):
    paper = await exam_review.retry_pages(db, paper_id, student.id, (body or RetryPagesReq()).page_nos)
    status = paper.status
    await _commit_and_start(db, bg, student.id)
    return ok_response({"status": status})


# ── 题目：校对 ──
async def _question_out(db: AsyncSession, paper_id: str, student_id: int, qid: str) -> dict:
    paper = await exam_paper.owned_paper(db, paper_id, student_id)
    return await exam_review.payload(db, paper, qid)


@router.patch("/papers/{paper_id}/questions/{question_id}", summary="校对：修改题干 / 作答 / 题型（仅待校对）")
async def update_question(paper_id: str, question_id: str, body: dict, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    q = await exam_review.update_question(db, paper_id, student.id, question_id, body)
    out = await _question_out(db, paper_id, student.id, q.id)
    await db.commit()
    return ok_response(out)


@router.post("/papers/{paper_id}/questions", summary="校对：新增遗漏的题（仅待校对）")
async def add_question(paper_id: str, body: dict, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    q = await exam_review.add_question(db, paper_id, student.id, body)
    out = await _question_out(db, paper_id, student.id, q.id)
    await db.commit()
    return ok_response(out)


@router.delete("/papers/{paper_id}/questions/{question_id}", summary="校对：删除误识别的题（仅待校对）")
async def delete_question(paper_id: str, question_id: str, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    await exam_review.delete_question(db, paper_id, student.id, question_id)
    await db.commit()
    return ok_response({"deleted": 1})


# ── 题目：改判与重判 ──
@router.post("/papers/{paper_id}/questions/{question_id}/override", summary="学生改判 / 对无法判定的题自评")
async def override(paper_id: str, question_id: str, body: OverrideReq, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    out = await exam_review.override(db, paper_id, student.id, question_id, body.result)
    await db.commit()
    return ok_response(out)


@router.post("/papers/{paper_id}/questions/{question_id}/rejudge", summary="带补充说明请 AI 重判（同步，受次数限制）")
async def rejudge(paper_id: str, question_id: str, body: RejudgeReq, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    out = await exam_review.rejudge(db, paper_id, student.id, question_id, body.student_note)
    await db.commit()
    return ok_response(out)


@router.post("/papers/{paper_id}/questions/{question_id}/correct", summary="修正识别内容并让 AI 重判这一题（仅已批改，计入重判次数）")
async def correct_question(paper_id: str, question_id: str, body: dict, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    out = await exam_review.correct(db, paper_id, student.id, question_id, body)
    await db.commit()
    return ok_response(out)


# ── 入错题本 ──
@router.post("/papers/{paper_id}/questions/{question_id}/to-wrong-book", summary="单题加入错题本")
async def to_wrong_book(paper_id: str, question_id: str, student: Student = Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    record_id = await exam_to_wrong_book.add_one(db, student, paper_id, question_id)
    await db.commit()
    return ok_response({"wrong_record_id": record_id})


@router.post("/papers/{paper_id}/to-wrong-book", summary="批量加入错题本（缺省 = 全部可入本且未入本的题）")
async def to_wrong_book_many(paper_id: str, body: ToWrongBookReq | None = None, student: Student = Depends(get_current_web_student),
                             db: AsyncSession = Depends(get_db)):
    out = await exam_to_wrong_book.add_many(db, student, paper_id, (body or ToWrongBookReq()).question_ids)
    await db.commit()
    return ok_response(out)


