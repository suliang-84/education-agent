"""后台：试卷批改配置（06 §9.12）。后台只管配置，不查看、不批改学生的试卷"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.response import ok_response
from app.dependencies import get_current_admin, require_super_admin
from app.models.admin import AdminUser
from app.services import audit_service, exam_grading_config

router = APIRouter()


@router.get("/exam-grading/config", summary="试卷批改配置 + 默认值（全部管理员可看）")
async def get_config(_: AdminUser = Depends(get_current_admin), db: AsyncSession = Depends(get_db)):
    return ok_response({"config": await exam_grading_config.load(db), "defaults": dict(exam_grading_config.DEFAULTS)})


@router.put("/exam-grading/config", summary="保存试卷批改配置（仅超级管理员；只改传入的项，热更新）")
async def put_config(body: dict, admin: AdminUser = Depends(require_super_admin), db: AsyncSession = Depends(get_db)):
    before = await exam_grading_config.load(db)
    merged = {**before, **{k: v for k, v in body.items() if k in exam_grading_config.DEFAULTS}}
    try:
        after = await exam_grading_config.save(db, merged, admin.id)
    except ValueError as e:
        raise AppException(str(e))
    await audit_service.log(db, admin.id, "EXAM_UPDATE_CONFIG", target_type="config", target_id=exam_grading_config.KEY, detail={"before": before, "after": after})
    await db.commit()
    return ok_response(after)
