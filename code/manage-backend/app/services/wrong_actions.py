"""错题本：学习者端的两个操作——移出错题本、标记已掌握（docs 10 §5.5、06 §6.5）

- 移出：仅外部录入的题；软删除（外部题置 removed，错题记录保留，列表 / 复习 / 概览都按「外部题已确认」过滤所以看不到）。
  已生成错题记录的 removed 题不会被自动清理（见 wrong_cleanup），所以以后可以恢复。平台训练产生的错题不可移出，保护学习记录。
- 标记已掌握：状态置为已攻克，**不覆盖**系统算出来的掌握概率，复习日程也不动；只追加一条 method='manual' 的记录。
  之后孩子再作答，状态仍按掌握概率与阈值重新推出。
"""
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.student import WrongAnswerRecord
from app.services import wrong_mastery
from app.services.wrong_book_query import BASE_FROM


async def _visible_locked(db: AsyncSession, student_id: int, record_id: str) -> WrongAnswerRecord:
    """本人名下、列表里看得到的错题（平台题已启用 / 外部题已确认入本），并加行锁"""
    ok = (await db.execute(text(f"SELECT 1 {BASE_FROM} AND r.id = CAST(:rid AS uuid)"), {"sid": student_id, "rid": record_id})).first()
    rec = (await db.execute(select(WrongAnswerRecord).where(WrongAnswerRecord.id == record_id, WrongAnswerRecord.student_id == student_id).with_for_update())).scalar_one_or_none() if ok else None
    if not rec:
        raise AppException("错题不存在或已移出", 404, "WB-006")
    return rec


async def remove_item(db: AsyncSession, student_id: int, record_id: str) -> None:
    rec = await _visible_locked(db, student_id, record_id)
    if rec.external_item_id is None:
        raise AppException("这是训练里的题，不能移出错题本", 400, "WB-004")
    await db.execute(text("UPDATE wb_external_items SET status = 'removed', updated_at = now() WHERE id = :i AND status = 'confirmed'"), {"i": rec.external_item_id})


async def mark_mastered(db: AsyncSession, student_id: int, record_id: str) -> dict:
    rec = await _visible_locked(db, student_id, record_id)
    if rec.review_status == wrong_mastery.MASTERED:
        raise AppException("这道题已经是已攻克了", 400, "WB-019")
    now = datetime.now(UTC)
    rec.review_status = wrong_mastery.MASTERED
    rec.aha_at = now
    await db.execute(text("""INSERT INTO wb_review_logs (student_id, wrong_record_id, method, result, stage_before, stage_after, mastery_before, mastery_after)
        VALUES (:s, CAST(:r AS uuid), 'manual', 'correct', :st, :st, :m, :m)"""), {"s": student_id, "r": record_id, "st": rec.review_stage, "m": round(float(rec.mastery_prob), 3)})
    return {"status": "mastered", "mastery_prob": float(rec.mastery_prob)}
