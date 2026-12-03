"""管理端：实验管理（docs 12 §5.4 / §9.2）。

所有管理员可看（列表、详情、版本规格）；新增、编辑、提交审核、审核、启用、停用、删除只有超级管理员。
规格由前端框架自检后连同检查报告一起提交；每次改动都写审计日志。
"""
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.response import ok_response
from app.dependencies import get_current_admin, require_super_admin
from app.models.admin import AdminUser
from app.services import audit_service, lab_ai, lab_service

router = APIRouter(prefix="/labs")


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/stats", summary="实验管理：各状态 / 学科数量")
async def stats(db: AsyncSession = Depends(get_db), _: AdminUser = Depends(get_current_admin)):
    return ok_response(await lab_service.stats(db))


@router.get("", summary="实验列表")
async def list_labs(subject: str | None = Query(None, pattern="^(math|physics|chemistry)$"), status: str | None = Query(None, pattern="^(draft|in_review|approved|published|offline)$"),
                    keyword: str | None = None, page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=100),
                    db: AsyncSession = Depends(get_db), _: AdminUser = Depends(get_current_admin)):
    return ok_response(await lab_service.list_experiments(db, subject, status, keyword, page, size))


class LabCreateReq(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    subject: str
    grade: str | None = Field(None, max_length=20)
    summary: str = Field("", max_length=120)
    sort_order: int | None = Field(None, ge=0, le=100000)      # 不传 = 自动排到最后（当前最大排序值 + 10）
    spec: dict | None = None              # 不传 = 只建基本信息，随后进入 AI 创建页生成
    check_report: dict | None = None      # 前端框架自检的结果 {ok, issues}


@router.post("", summary="新增实验（带规格 = 直接写入初版；不带 = 只建基本信息，之后 AI 生成）")
async def create_lab(body: LabCreateReq, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    exp_id = await lab_service.create(db, admin.id, body.name.strip(), body.subject, (body.grade or "").strip() or None, body.summary.strip(), body.sort_order, body.spec, body.check_report)
    await audit_service.log(db, admin.id, "LAB_CREATE", "lab_experiments", str(exp_id), {"name": body.name}, _ip(request))
    await db.commit()
    return ok_response({"id": exp_id})


@router.get("/{exp_id}", summary="实验详情（含版本列表，不含规格）")
async def lab_detail(exp_id: int, db: AsyncSession = Depends(get_db), _: AdminUser = Depends(get_current_admin)):
    return ok_response(await lab_service.get_detail(db, exp_id))


@router.get("/{exp_id}/versions/{version_id}", summary="版本的规格与检查报告（用于预览）")
async def lab_version(exp_id: int, version_id: int, db: AsyncSession = Depends(get_db), _: AdminUser = Depends(get_current_admin)):
    return ok_response(await lab_service.get_version(db, exp_id, version_id))


class LabPatchReq(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    subject: str | None = None
    grade: str | None = Field(None, max_length=20)
    summary: str | None = Field(None, max_length=120)
    sort_order: int | None = Field(None, ge=0, le=100000)


@router.patch("/{exp_id}", summary="编辑基本信息（名称、学科、年级、简介、排序）")
async def patch_lab(exp_id: int, body: LabPatchReq, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    fields = body.model_fields_set
    await lab_service.update_basic(db, admin.id, exp_id, body.name and body.name.strip(), body.subject, body.grade and body.grade.strip(), body.summary and body.summary.strip(), body.sort_order, fields)
    await audit_service.log(db, admin.id, "LAB_UPDATE", "lab_experiments", str(exp_id), body.model_dump(exclude_unset=True), _ip(request))
    await db.commit()
    return ok_response(None)


class LabVersionReq(BaseModel):
    spec: dict
    check_report: dict | None = None
    change_note: str | None = Field(None, max_length=200)


@router.post("/{exp_id}/versions", summary="新增版本（修改规格，生成新版本，旧版本保留）")
async def add_version(exp_id: int, body: LabVersionReq, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    vid = await lab_service.new_version(db, admin.id, exp_id, body.spec, body.check_report, body.change_note)
    await audit_service.log(db, admin.id, "LAB_VERSION_CREATE", "lab_experiments", str(exp_id), {"version_id": vid}, _ip(request))
    await db.commit()
    return ok_response({"version_id": vid})


@router.post("/{exp_id}/versions/{version_id}/submit", summary="提交审核（自检通过后）")
async def submit_version(exp_id: int, version_id: int, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    await lab_service.submit_review(db, admin.id, exp_id, version_id)
    await audit_service.log(db, admin.id, "LAB_SUBMIT_REVIEW", "lab_experiments", str(exp_id), {"version_id": version_id}, _ip(request))
    await db.commit()
    return ok_response(None)


class LabReviewReq(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str | None = Field(None, max_length=500)
    checked: int = Field(0, ge=0, le=20)      # 审核清单勾选的项数；通过需要全部勾选


@router.post("/{exp_id}/versions/{version_id}/review", summary="审核：通过 / 驳回（驳回必须填原因）")
async def review_version(exp_id: int, version_id: int, body: LabReviewReq, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    result = await lab_service.review(db, admin.id, exp_id, version_id, body.decision, body.note, body.checked)
    await audit_service.log(db, admin.id, "LAB_REVIEW", "lab_experiments", str(exp_id), {"version_id": version_id, "decision": body.decision, "note": body.note}, _ip(request))
    await db.commit()
    return ok_response({"review_status": result})


class LabPublishReq(BaseModel):
    version_id: int | None = None      # 不传 = 当前版本（停用后重新启用 = 上次启用的版本）


@router.post("/{exp_id}/publish", summary="启用：把审核通过的版本设为学生可见")
async def publish_lab(exp_id: int, body: LabPublishReq, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    vid = await lab_service.publish(db, admin.id, exp_id, body.version_id)
    await audit_service.log(db, admin.id, "LAB_PUBLISH", "lab_experiments", str(exp_id), {"version_id": vid}, _ip(request))
    await db.commit()
    return ok_response({"version_id": vid})


@router.post("/{exp_id}/offline", summary="停用：学生端不再可见（不删除）")
async def offline_lab(exp_id: int, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    await lab_service.set_offline(db, admin.id, exp_id)
    await audit_service.log(db, admin.id, "LAB_OFFLINE", "lab_experiments", str(exp_id), None, _ip(request))
    await db.commit()
    return ok_response(None)


@router.delete("/{exp_id}", summary="删除实验（软删除；已启用的必须先停用）")
async def delete_lab(exp_id: int, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    await lab_service.delete(db, admin.id, exp_id)
    await audit_service.log(db, admin.id, "LAB_DELETE", "lab_experiments", str(exp_id), None, _ip(request))
    await db.commit()
    return ok_response(None)


class LabCheckReq(BaseModel):
    report: dict       # 前端框架自检的结果 {ok, issues}


@router.post("/{exp_id}/versions/{version_id}/check", summary="回写框架自检结果（AI 生成的版本在预览页自检后调用）")
async def check_version(exp_id: int, version_id: int, body: LabCheckReq, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    st = await lab_service.record_check(db, admin.id, exp_id, version_id, body.report)
    await db.commit()
    return ok_response({"check_status": st})


@router.get("/{exp_id}/ai", summary="AI 创建：对话记录与今日额度")
async def ai_session(exp_id: int, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(get_current_admin)):
    return ok_response(await lab_ai.get_session(db, exp_id, admin.id))


class LabAiChatReq(BaseModel):
    message: str = Field(min_length=1, max_length=lab_ai.MESSAGE_MAX)
    fix: bool = False       # 自检没通过后页面自动发起的修复：不计入额度（后端会核实）
    deep: bool = False      # 深度思考：开启推理模型的长思考，更慢更贵，适合很复杂的实验；默认关闭


@router.post("/{exp_id}/ai/chat", summary="AI 创建：发一条要求，AI 生成 / 修改规格并产生新版本（计入每日额度）")
async def ai_chat(exp_id: int, body: LabAiChatReq, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(require_super_admin)):
    out = await lab_ai.chat(db, admin.id, exp_id, body.message, deep=body.deep, fix=body.fix)
    await audit_service.log(db, admin.id, "LAB_AI_GENERATE", "lab_experiments", str(exp_id), {"version_id": out["version_id"], "mode": out["mode"], "tokens": out["tokens"], "deep": body.deep}, _ip(request))
    await db.commit()
    return ok_response(out)
