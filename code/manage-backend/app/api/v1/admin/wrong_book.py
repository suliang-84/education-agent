"""管理端：错题识别监控（06 §9.11.4）。

录入、识别、确认都是学生 / 家长在学习者端完成的，管理端不代录入、也没有确认队列；
这里只做监控和事后处理：成功率、失败原因、耗时、token 用量、趋势、额度触顶的学生，以及失败任务的重试。
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.response import ok_response
from app.dependencies import get_current_admin
from app.models.admin import AdminUser
from app.services import audit_service, wrong_external, wrong_monitor

router = APIRouter()
BJ = timezone(timedelta(hours=8))


@router.get("/wrong-book/monitor/stats", summary="错题识别监控：概览、趋势、失败原因")
async def monitor_stats(days: int = Query(7, ge=1, le=90), db: AsyncSession = Depends(get_db), _: AdminUser = Depends(get_current_admin)):
    return ok_response(await wrong_monitor.stats(db, days, datetime.now(BJ).date()))


@router.get("/wrong-book/monitor/tasks", summary="错题识别任务列表")
async def monitor_tasks(
    status: str | None = Query(None, pattern="^(queued|running|done|failed)$"),
    stage: str | None = Query(None, pattern="^(recognize|analyze)$"),
    keyword: str | None = None, days: int = Query(7, ge=1, le=90), page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db), _: AdminUser = Depends(get_current_admin),
):
    return ok_response(await wrong_monitor.list_tasks(db, status, stage, keyword, days, page, size))


@router.get("/wrong-book/monitor/items/{item_id}", summary="外部题详情（原图为临时签名链接）")
async def monitor_item(item_id: str, db: AsyncSession = Depends(get_db), _: AdminUser = Depends(get_current_admin)):
    try:
        d = await wrong_monitor.item_detail(db, item_id)
    except Exception:       # item_id 不是合法 UUID 时数据库会报错，当作不存在
        d = None
    if not d:
        raise AppException("条目不存在", 404)
    return ok_response(d)


@router.post("/wrong-book/monitor/items/{item_id}/retry", summary="替学生重试识别失败的题（不扣学生额度）")
async def monitor_retry(item_id: str, bg: BackgroundTasks, request: Request, db: AsyncSession = Depends(get_db), admin: AdminUser = Depends(get_current_admin)):
    row = (await db.execute(text("SELECT student_id, status FROM wb_external_items WHERE id::text = :i"), {"i": item_id})).first()
    if not row:
        raise AppException("条目不存在", 404)
    if row[1] != "failed":
        raise AppException("只有识别失败的题可以重试")
    await wrong_external.retry(db, item_id, row[0])
    await audit_service.log(db, admin.id, "WB_RETRY_RECOGNITION", "wb_external_items", item_id, {"student_id": row[0]}, request.client.host if request.client else None)
    await db.commit()
    bg.add_task(wrong_external.run_recognition, item_id)
    return ok_response({"item_id": item_id, "status": "parsing"})
