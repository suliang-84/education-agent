"""举一反三：针对一道错题，按它的知识点出一组同类新题，作答后回写原错题掌握度并记入训练统计（docs 10 §5.7）

- 选题：与原题相同知识点、难度相近、后台已启用、孩子最近没做过的优先，不含原题本身；一组 PRACTICE_SIZE 道。
- 作答：一道一道提交，规则判分（与小程序训练同一套 answer_judge，保证画像统计口径一致）；标准答案提交后才返回。
- 记录：每组建一个 training_sessions（ERROR_QUESTIONS，question_snapshot.practice_for = 原错题 id）+ 每题一条 training_answer_records，
  所以画像的答题统计、预警都会算进去；答错的新题也和训练一样进错题本（wrong_training）。
- 回写：每道题的结果按权重 ×0.7 更新原错题的掌握度（wb_review_logs, method='practice'）。
"""
import json
import uuid
from datetime import UTC, datetime

from loguru import logger
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.knowledge import KnowledgePoint
from app.models.question import Question
from app.models.student import FivePowerProfile, WrongAnswerRecord
from app.models.training import TrainingAnswerRecord, TrainingSession
from app.services import wrong_book_config, wrong_mastery, wrong_training
from app.services.answer_judge import judge_answer
from app.services.question_picker import pick_questions
from app.services.question_pool import kp_overlap, pool_filters
from app.services.wrong_book_query import mastery_text
from app.services.wrong_review import answer_display, input_spec

PRACTICE_SIZE = 3          # 一组几道
PRACTICE_WEIGHT = 0.7      # 举一反三的新题对原错题掌握度的权重（同一道题是 1.0）
AVOID_RECENT = 30          # 尽量避开最近做过的题数


def difficulty_ratio(difficulties: list[str | None], origin: str | None) -> dict[str, float]:
    """难度相近：与原题同档的权重 3，其他档 1（纯函数）"""
    return {d: (3.0 if d == origin else 1.0) for d in {d for d in difficulties if d}}


def split_kps(raw: list | None) -> tuple[list[int], list[str]]:
    """题目的知识点既可能是 ID（数字），也可能是历史遗留的名称（字符串）；返回 (ID 列表, 名称列表)，去重保序"""
    ids: list[int] = []
    names: list[str] = []
    for k in raw or []:
        if isinstance(k, bool):
            continue
        if isinstance(k, int) and k not in ids:
            ids.append(k)
        elif isinstance(k, str) and k.strip() and k.strip() not in names:
            names.append(k.strip())
    return ids, names


def question_payload(index: int, q: Question) -> dict:
    """下发给前端的题：不含标准答案"""
    spec = input_spec(q.stem or "", q.question_type, q.answer, False)
    return {"index": index, "question_id": q.id, "question_type": q.question_type, "difficulty": q.difficulty, **spec}


async def _lock(db: AsyncSession, student_id: int, record_id: str) -> WrongAnswerRecord:
    rec = (await db.execute(select(WrongAnswerRecord).where(WrongAnswerRecord.id == record_id, WrongAnswerRecord.student_id == student_id).with_for_update())).scalar_one_or_none()
    if not rec:
        raise AppException("错题不存在", 404, "WB-006")
    return rec


async def _origin(db: AsyncSession, record_id: str) -> dict:
    r = (await db.execute(text("""SELECT r.question_id, COALESCE(q.knowledge_point_ids, x.knowledge_point_ids) kps, COALESCE(q.difficulty, x.difficulty) difficulty
        FROM wrong_answer_records r LEFT JOIN questions q ON q.id = r.question_id LEFT JOIN wb_external_items x ON x.id = r.external_item_id
        WHERE r.id = CAST(:rid AS uuid)"""), {"rid": record_id})).mappings().one()
    return dict(r)


async def _recent_ids(db: AsyncSession, student_id: int) -> list[int]:
    rows = (await db.execute(text("""SELECT a.question_id FROM training_answer_records a JOIN training_sessions s ON s.id = a.session_id
        WHERE s.student_id = :s ORDER BY a.created_at DESC LIMIT :n"""), {"s": student_id, "n": AVOID_RECENT * 3})).scalars().all()
    out: list[int] = []
    for qid in rows:
        if qid not in out:
            out.append(qid)
        if len(out) >= AVOID_RECENT:
            break
    return out


async def start(db: AsyncSession, student_id: int, record_id: str) -> dict:
    await _lock(db, student_id, record_id)
    origin = await _origin(db, record_id)
    kp_ids, kp_names = split_kps(origin["kps"])
    if kp_names:   # 名称 → ID；池里的题可能用 ID，也可能同样用名称，两种都要匹配
        kp_ids += [i for i in (await db.execute(select(KnowledgePoint.id).where(KnowledgePoint.name.in_(kp_names)))).scalars().all() if i not in kp_ids]
    kps: list = kp_ids + kp_names
    if not kps:
        raise AppException("这道题还没有关联知识点，暂时没法举一反三", 400, "TRAIN-002")
    pool_q = select(Question.id, Question.question_type, Question.difficulty).where(*pool_filters(), kp_overlap(kps))
    if origin["question_id"]:
        pool_q = pool_q.where(Question.id != origin["question_id"])
    pool = [{"id": r.id, "question_type": r.question_type, "difficulty": r.difficulty} for r in (await db.execute(pool_q)).all()]
    ids = pick_questions(pool, PRACTICE_SIZE, difficulty_ratio=difficulty_ratio([p["difficulty"] for p in pool], origin["difficulty"]),
                         avoid_ids=await _recent_ids(db, student_id))
    by_id = {q.id: q for q in (await db.execute(select(Question).where(Question.id.in_(ids)))).scalars().all()} if ids else {}
    questions = [by_id[i] for i in ids if i in by_id]
    if not questions:
        raise AppException("这个知识点暂时没有可练的新题", 400, "TRAIN-002")

    # 之前没做完的举一反三记为已放弃（不动小程序里正在进行的训练）
    await db.execute(text("""UPDATE training_sessions SET session_status = 'abandoned', ended_at = now()
        WHERE student_id = :s AND session_status = 'active' AND question_snapshot->>'practice_for' IS NOT NULL"""), {"s": student_id})
    profile = (await db.execute(select(FivePowerProfile).where(FivePowerProfile.student_id == student_id, FivePowerProfile.is_latest == True))).scalar_one_or_none()  # noqa: E712
    snap = ({"INSIGHT": profile.insight_final, "CONSTRUCT": profile.construct_final, "DEDUCE": profile.deduce_final, "ADAPT": profile.adapt_final,
             "MIGRATE": profile.migrate_final, "primary_weakness": profile.primary_weakness, "preferred_force": profile.preferred_force} if profile else {})
    session = TrainingSession(
        id=str(uuid.uuid4()), student_id=student_id, config_version_id=1, training_dimension="ERROR_QUESTIONS", knowledge_point_id=kp_ids[0] if kp_ids else None,
        training_mode=(profile.recommended_mode if profile else None) or "TRAIN_WEAKNESS", training_focus_power=profile.primary_weakness if profile else None,
        preferred_force=profile.preferred_force if profile else None, five_power_snapshot=snap,
        question_snapshot={"question_ids": [q.id for q in questions], "total": len(questions), "practice_for": record_id},
        session_status="active", total_questions=len(questions), started_at=datetime.now(UTC))
    db.add(session)
    return {"session_id": session.id, "total": len(questions), "questions": [question_payload(i, q) for i, q in enumerate(questions)]}


async def _session(db: AsyncSession, student_id: int, record_id: str, session_id: str, *, active: bool = True) -> TrainingSession:
    s = (await db.execute(select(TrainingSession).where(TrainingSession.id == session_id, TrainingSession.student_id == student_id))).scalar_one_or_none()
    if not s or (s.question_snapshot or {}).get("practice_for") != record_id:
        raise AppException("练习不存在", 404)
    if active and s.session_status != "active":
        raise AppException("这组练习已经结束了", 409)
    return s


async def _existing(db: AsyncSession, session_id: str, index: int) -> TrainingAnswerRecord | None:
    return (await db.execute(select(TrainingAnswerRecord).where(TrainingAnswerRecord.session_id == session_id, TrainingAnswerRecord.question_index == index))).scalar_one_or_none()


async def answer(db: AsyncSession, student_id: int, record_id: str, session_id: str, index: int, student_answer: str | None,
                 student_answers: list[str] | None, final_answer: str | None, time_spent_sec: int = 0) -> dict:
    rec = await _lock(db, student_id, record_id)
    session = await _session(db, student_id, record_id, session_id)
    qids = (session.question_snapshot or {}).get("question_ids") or []
    if index < 0 or index >= len(qids):
        raise AppException("题目序号不对", 400)
    question = (await db.execute(select(Question).where(Question.id == qids[index]))).scalar_one()
    shown = answer_display(question.answer, None, None, question.solution)

    prior = await _existing(db, session_id, index)
    if prior:   # 重复提交（连点 / 网络重试）：返回已有结果，不再改掌握度
        return {"already_answered": True, "is_correct": bool(prior.is_correct), **shown}
    if not (student_answer or "").strip() and not any((a or "").strip() for a in (student_answers or [])) and not (final_answer or "").strip():
        raise AppException("先写下你的答案再提交", 400, "WB-018")

    ok = judge_answer(question.answer, question.question_type, student_answer, student_answers=student_answers, final_answer=final_answer)
    shown_text = student_answer if student_answer else (" / ".join(student_answers) if student_answers else final_answer)
    now = datetime.now(UTC)
    db.add(TrainingAnswerRecord(session_id=session_id, question_id=question.id, question_index=index, power_type=question.primary_power or "UNKNOWN",
                                student_answer=shown_text, is_correct=ok, answer_quality=1.0 if ok else 0.0, time_spent_sec=max(0, min(int(time_spent_sec or 0), 32000)),
                                hint_level_used=0, rag_generated=False, generation_status=None, answered_at=now, created_at=now))
    # 新题本身：和训练一样，答错进错题本、答对已在本里的题上升
    await wrong_training.apply_training_result(db, student_id, question.id, session_id, shown_text, ok)

    # 回写原错题：权重 ×0.7
    cfg = await wrong_book_config.load(db)
    before = wrong_mastery.state_from_row(rec)
    after = wrong_mastery.apply_result(before, "correct" if ok else "wrong", now, weight=PRACTICE_WEIGHT, threshold=cfg["threshold"], intervals=cfg["intervals"])
    wrong_mastery.write_state(rec, after, now)
    await db.execute(text("""INSERT INTO wb_review_logs (student_id, wrong_record_id, method, result, stage_before, stage_after, mastery_before, mastery_after, student_answer, judged_by)
        VALUES (:s, CAST(:r AS uuid), 'practice', :res, :sb, :sa, :mb, :ma, CAST(:ans AS jsonb), 'rule')"""),
                     {"s": student_id, "r": record_id, "res": "correct" if ok else "wrong", "sb": before.stage, "sa": after.stage, "mb": round(before.mastery, 3), "ma": round(after.mastery, 3),
                      "ans": json.dumps(shown_text, ensure_ascii=False)})
    try:
        await db.flush()
    except IntegrityError:   # 并发的重复提交：另一个请求刚写入了同一题
        await db.rollback()
        prior = await _existing(db, session_id, index)
        if prior:
            return {"already_answered": True, "is_correct": bool(prior.is_correct), **shown}
        raise
    return {"already_answered": False, "is_correct": ok, **shown, "mastery_before": round(before.mastery, 3), "mastery_after": round(after.mastery, 3),
            "stage_before": before.stage, "stage_after": after.stage, "status": "mastered" if after.status == wrong_mastery.MASTERED else "pending",
            "next_review_at": after.next_review_at, "mastery_text": mastery_text(after.mastery, cfg["threshold"], after.stage, after.status)}


async def complete(db: AsyncSession, student_id: int, record_id: str, session_id: str) -> dict:
    """结束这组练习：一道都没答记为放弃；答了的记为完成（没答完算提前结束），并刷新学习信息摘要"""
    session = await _session(db, student_id, record_id, session_id, active=False)
    records = (await db.execute(select(TrainingAnswerRecord).where(TrainingAnswerRecord.session_id == session_id))).scalars().all()
    total, correct = len(records), sum(1 for r in records if r.is_correct)
    if session.session_status == "active":
        session.session_status = "completed" if total else "abandoned"
        session.correct_count = correct
        session.ended_at = datetime.now(UTC)
        session.is_early_end = total < (session.total_questions or PRACTICE_SIZE)
        await db.commit()
        if total:
            try:   # 训练结果会改变学习状态：刷新「学习信息摘要」（失败不影响结束练习）
                from app.services import users_service
                await users_service.regenerate_learning_summary(db, student_id)
                await db.commit()
            except Exception as e:
                logger.warning(f"举一反三：刷新学习信息摘要失败 student={student_id}: {e}")
    return {"session_id": session_id, "total_questions": session.total_questions, "answered": total, "correct_count": correct}
