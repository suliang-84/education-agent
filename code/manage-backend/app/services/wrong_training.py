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


async def apply_training_result(db: AsyncSession, student_id: int, question_id: int, session_id: str,
                                student_answer: str | None, is_correct: bool) -> WrongAnswerRecord | None:
    """返回被新建 / 更新的错题记录；没有动错题本（答对且本来不在错题本）返回 None。调用方负责 commit"""
    wrong = (await db.execute(select(WrongAnswerRecord).where(
        WrongAnswerRecord.student_id == student_id, WrongAnswerRecord.question_id == question_id))).scalar_one_or_none()
    if wrong is None and is_correct:
        return None
    now = datetime.now(UTC)
    wb = await wrong_book_config.load(db)         # 后台「错题本」配置：已攻克阈值、复习间隔
    if wrong is None:
        wrong = WrongAnswerRecord(id=str(uuid.uuid4()), student_id=student_id, question_id=question_id, source_module="training",
                                  source_session_id=session_id, student_answer=student_answer, review_status=wrong_book.PENDING, created_at=now)
        wrong_mastery.write_state(wrong, wrong_mastery.new_record(now, wb["threshold"], wb["intervals"]), now)
        db.add(wrong)
    else:
        state = wrong_mastery.apply_result(wrong_mastery.state_from_row(wrong), "correct" if is_correct else "wrong", now,
                                           threshold=wb["threshold"], intervals=wb["intervals"])
        wrong_mastery.write_state(wrong, state, now)
        if not is_correct:                        # 再次答错：更新为最近一次的作答
            wrong.student_answer = student_answer
            wrong.source_session_id = session_id
    return wrong
