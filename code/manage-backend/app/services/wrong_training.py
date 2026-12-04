"""平台题答完之后对错题本的更新（小程序训练、网页举一反三共用）。

同一学生同一道题只有一条错题记录（合并去重）。
答错：新建（掌握概率 0.3）或概率下降并回到待攻克；答对已在错题本里的题：概率上升，达到阈值才算已攻克。
没有记录且答对不用建。状态由掌握概率推出，规则见 wrong_mastery。
"""
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.student import WrongAnswerRecord
from app.services import wrong_book, wrong_book_config, wrong_mastery


def _new_record(student_id: int, question_id: int, session_id: str, student_answer: str | None, now: datetime, wb: dict) -> WrongAnswerRecord:
    rec = WrongAnswerRecord(id=str(uuid.uuid4()), student_id=student_id, question_id=question_id, source_module="training",
                            source_session_id=session_id, student_answer=student_answer, review_status=wrong_book.PENDING, created_at=now)
    wrong_mastery.write_state(rec, wrong_mastery.new_record(now, wb["threshold"], wb["intervals"]), now)
    return rec


async def apply_training_result(db: AsyncSession, student_id: int, question_id: int, session_id: str,
                                student_answer: str | None, is_correct: bool, create_if_missing: bool = True) -> WrongAnswerRecord | None:
    """返回被新建 / 更新的错题记录；没有动错题本返回 None。调用方负责 commit。
    create_if_missing=False（训练答题）：答错也不自动新建，学生点「加入错题本」才入本（add_to_book）；已在错题本里的题照常更新掌握度。
    举一反三仍用默认的自动新建"""
    wrong = (await db.execute(select(WrongAnswerRecord).where(
        WrongAnswerRecord.student_id == student_id, WrongAnswerRecord.question_id == question_id))).scalar_one_or_none()
    if wrong is None and (is_correct or not create_if_missing):
        return None
    now = datetime.now(UTC)
    wb = await wrong_book_config.load(db)         # 后台「错题本」配置：已攻克阈值、复习间隔
    if wrong is None:
        wrong = _new_record(student_id, question_id, session_id, student_answer, now, wb)
        db.add(wrong)
    else:
        state = wrong_mastery.apply_result(wrong_mastery.state_from_row(wrong), "correct" if is_correct else "wrong", now,
                                           threshold=wb["threshold"], intervals=wb["intervals"])
        wrong_mastery.write_state(wrong, state, now)
        if not is_correct:                        # 再次答错：更新为最近一次的作答
            wrong.student_answer = student_answer
            wrong.source_session_id = session_id
    return wrong


async def add_to_book(db: AsyncSession, student_id: int, question_id: int, session_id: str, student_answer: str | None) -> tuple[WrongAnswerRecord, bool]:
    """学生手动把一道题加入错题本（训练答错后点「加入错题本」、收藏夹里点「加入错题本」）。已在本里不重复建。返回 (记录, 是否新建)。调用方负责 commit"""
    wrong = (await db.execute(select(WrongAnswerRecord).where(
        WrongAnswerRecord.student_id == student_id, WrongAnswerRecord.question_id == question_id))).scalar_one_or_none()
    if wrong is not None:
        return wrong, False
    wb = await wrong_book_config.load(db)
    wrong = _new_record(student_id, question_id, session_id, student_answer, datetime.now(UTC), wb)
    db.add(wrong)
    await db.flush()
    return wrong, True


async def in_book(db: AsyncSession, student_id: int, question_ids: list[int]) -> set[int]:
    """这些题里哪些已在该学生的错题本里"""
    if not question_ids:
        return set()
    rows = (await db.execute(select(WrongAnswerRecord.question_id).where(
        WrongAnswerRecord.student_id == student_id, WrongAnswerRecord.question_id.in_(question_ids)))).scalars().all()
    return set(rows)
