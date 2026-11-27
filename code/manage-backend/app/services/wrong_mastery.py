"""错题本：掌握概率 + 间隔复习日程（纯函数，不碰数据库）

掌握概率 p ∈ [0.05, 0.98]：
    做对：p += (1 − p) × 0.35 × 权重；连续做对 ≥ 3 次再 +0.05
    做错：p ×= 1 − 0.40 × 权重，连续做对清零
    不会：p ×= 1 − 0.50 × 权重，连续做对清零
    p ≥ 阈值（默认 0.8）即「已攻克」，否则「待攻克」。
复习日程：1 / 2 / 4 / 7 / 15 / 30 天共 6 轮。做对且已到期 → 进入下一轮；做错 / 不会 → 回到第 1 轮；
    做对但还没到期只更新概率，不推进轮次（避免连点刷轮次）；第 6 轮做对且到期 → 移出复习队列（next_review_at 为 None）。
    逾期不惩罚（只是到期时间已过）。
所有数值是初始值，见《10_错题本产品设计说明书》§8，上线后用真实数据校准。
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

PENDING = "unreview"
MASTERED = "aha_achieved"

REVIEW_INTERVALS = (1, 2, 4, 7, 15, 30)
INITIAL_MASTERY = 0.3
MASTERY_THRESHOLD = 0.8
MASTERY_MIN, MASTERY_MAX = 0.05, 0.98
W_CORRECT, W_WRONG, W_UNKNOWN = 0.35, 0.40, 0.50
STREAK_BONUS_AT, STREAK_BONUS = 3, 0.05

Result = Literal["correct", "wrong", "unknown"]


@dataclass(frozen=True)
class WrongState:
    mastery: float
    streak: int
    stage: int                        # 1~6：正在进行的复习轮次
    next_review_at: datetime | None   # None = 不在复习队列（6 轮已完成）
    status: str                       # unreview / aha_achieved


def _status(mastery: float, threshold: float) -> str:
    return MASTERED if mastery >= threshold else PENDING


def new_record(now: datetime, threshold: float = MASTERY_THRESHOLD, intervals=REVIEW_INTERVALS) -> WrongState:
    """第一次答错进入错题本：概率 0.3，1 天后第 1 轮复习"""
    return WrongState(INITIAL_MASTERY, 0, 1, now + timedelta(days=intervals[0]), _status(INITIAL_MASTERY, threshold))


def apply_result(state: WrongState, result: Result, now: datetime, weight: float = 1.0,
                 threshold: float = MASTERY_THRESHOLD, intervals=REVIEW_INTERVALS) -> WrongState:
    """一次作答 / 复习之后的新状态。weight：同一道题 1.0，举一反三的新题 0.7"""
    if result == "correct":
        mastery = state.mastery + (1 - state.mastery) * W_CORRECT * weight
        streak = state.streak + 1
        if streak >= STREAK_BONUS_AT:
            mastery += STREAK_BONUS
        stage, nxt = state.stage, state.next_review_at
        if nxt is not None and now >= nxt:                 # 已到期的复习做对了 → 下一轮
            if state.stage >= len(intervals):
                nxt = None
            else:
                stage = state.stage + 1
                nxt = now + timedelta(days=intervals[stage - 1])
    else:
        mastery = state.mastery * (1 - (W_WRONG if result == "wrong" else W_UNKNOWN) * weight)
        streak = 0
        stage, nxt = 1, now + timedelta(days=intervals[0])
    mastery = min(MASTERY_MAX, max(MASTERY_MIN, mastery))
    return replace(state, mastery=mastery, streak=streak, stage=stage, next_review_at=nxt, status=_status(mastery, threshold))


def state_from_row(row) -> WrongState:
    """从错题记录（ORM 行）取出当前状态；历史遗留的 reviewing / pending_consolidation 视同待攻克"""
    return WrongState(
        mastery=float(row.mastery_prob),
        streak=int(row.correct_streak),
        stage=int(row.review_stage),
        next_review_at=row.next_review_at,
        status=MASTERED if row.review_status == MASTERED else PENDING,
    )


def write_state(row, state: WrongState, now: datetime) -> None:
    """把新状态写回错题记录。aha_at：变成已攻克时记下时间，已攻克期间保持原时间，退回待攻克时清空"""
    row.mastery_prob = round(state.mastery, 3)
    row.correct_streak = state.streak
    row.review_stage = state.stage
    row.next_review_at = state.next_review_at
    row.last_review_at = now
    was_mastered = row.review_status == MASTERED
    row.review_status = state.status
    if state.status == MASTERED:
        row.aha_at = row.aha_at if was_mastered and row.aha_at else now
    else:
        row.aha_at = None
