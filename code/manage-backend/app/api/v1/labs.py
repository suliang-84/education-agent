"""学习者端：实验室（docs 12 §9.1）。只读已启用的实验；规格是纯数据，由前端引擎渲染。学生 / 家长都能看。"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.response import ok_response
from app.dependencies import get_current_student_or_parent, get_current_web_student
from app.services import lab_ai, lab_service

router = APIRouter()


@router.get("", summary="实验目录（已启用）；学生按自己的年级自动过滤（通用实验和未设置年级的学生不受限），家长看全部")
async def labs(who=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    user, role = who
    grade = await lab_service.grade_name(db, user.grade) if role == "STUDENT" else None
    return ok_response({"items": await lab_service.student_list(db, grade), "grade": grade})


# ── 我的实验（学生自建，只有本人可见）：固定路径 /mine 必须写在 /{code} 之前 ──
class MineCreateReq(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    subject: str = Field(pattern="^(math|physics|chemistry)$")
    grade: str | None = Field(None, max_length=20)
    summary: str = Field("", max_length=120)


class MinePatchReq(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    subject: str | None = Field(None, pattern="^(math|physics|chemistry)$")
    grade: str | None = Field(None, max_length=20)
    summary: str | None = Field(None, max_length=120)


class MineCheckReq(BaseModel):
    report: dict


class MineChatReq(BaseModel):
    message: str = Field(min_length=1, max_length=lab_ai.MESSAGE_MAX)
    deep: bool = False
    fix: bool = False       # 自检没通过后页面自动发起的修复：不计入额度（后端会核实）


@router.get("/mine", summary="我的实验（自己创建的）")
async def mine_list(student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    return ok_response({"items": await lab_service.mine_list(db, student.id), "max": lab_service.MINE_MAX})


@router.post("/mine", summary="新建我的实验（只建基本信息，之后和 AI 对话生成）")
async def mine_create(body: MineCreateReq, student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    exp_id = await lab_service.mine_create(db, student.id, body.name.strip(), body.subject, (body.grade or "").strip() or None, body.summary.strip())
    await db.commit()
    return ok_response({"id": exp_id})


@router.get("/mine/{exp_id}", summary="我的实验详情（含版本列表）")
async def mine_detail(exp_id: int, student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    return ok_response(await lab_service.get_detail(db, exp_id, owner=student.id))


@router.patch("/mine/{exp_id}", summary="修改我的实验的基本信息")
async def mine_patch(exp_id: int, body: MinePatchReq, student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    fields = body.model_fields_set
    await lab_service.update_basic(db, None, exp_id, body.name and body.name.strip(), body.subject, body.grade and body.grade.strip(), body.summary and body.summary.strip(), None, fields, owner=student.id)
    await db.commit()
    return ok_response(None)


@router.delete("/mine/{exp_id}", summary="删除我的实验")
async def mine_delete(exp_id: int, student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    await lab_service.delete(db, None, exp_id, owner=student.id)
    await db.commit()
    return ok_response(None, "已删除")


@router.get("/mine/{exp_id}/play", summary="我的实验的可用规格（最近一次自检通过的版本）")
async def mine_play(exp_id: int, student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    return ok_response({"spec": await lab_service.mine_play_spec(db, student.id, exp_id)})


@router.get("/mine/{exp_id}/versions/{version_id}", summary="我的实验某个版本的规格与自检报告（预览用）")
async def mine_version(exp_id: int, version_id: int, student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    return ok_response(await lab_service.get_version(db, exp_id, version_id, owner=student.id))


@router.post("/mine/{exp_id}/versions/{version_id}/check", summary="回写前端框架自检的结果；自检通过的最新版本立即可用")
async def mine_check(exp_id: int, version_id: int, body: MineCheckReq, student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    st = await lab_service.record_check(db, None, exp_id, version_id, body.report, owner=student.id)
    await db.commit()
    return ok_response({"check_status": st})


@router.get("/mine/{exp_id}/ai", summary="AI 创建：对话记录与今日额度")
async def mine_ai_session(exp_id: int, student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    return ok_response(await lab_ai.get_session(db, exp_id, None, student_id=student.id))


@router.post("/mine/{exp_id}/ai/chat", summary="AI 创建：发一条要求，AI 生成 / 修改规格并产生新版本（计入学生每日额度）")
async def mine_ai_chat(exp_id: int, body: MineChatReq, student=Depends(get_current_web_student), db: AsyncSession = Depends(get_db)):
    out = await lab_ai.chat(db, None, exp_id, body.message, deep=body.deep, student_id=student.id, fix=body.fix)
    await db.commit()
    return ok_response(out)


@router.get("/{code}", summary="实验规格（已启用的版本）")
async def lab_spec(code: str, _=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    return ok_response({"spec": await lab_service.student_spec(db, code)})
