"""学习者端：实验室（docs 12 §9.1）。只读已启用的实验；规格是纯数据，由前端引擎渲染。学生 / 家长都能看。"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.response import ok_response
from app.dependencies import get_current_student_or_parent
from app.services import lab_service

router = APIRouter()


@router.get("", summary="实验目录（已启用）")
async def labs(_=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    return ok_response({"items": await lab_service.student_list(db)})


@router.get("/{code}", summary="实验规格（已启用的版本）")
async def lab_spec(code: str, _=Depends(get_current_student_or_parent), db: AsyncSession = Depends(get_db)):
    return ok_response({"spec": await lab_service.student_spec(db, code)})
