"""错题本 P0：掌握概率 + 间隔复习日程（纯函数，无数据库）"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.services import wrong_mastery as wm

NOW = datetime(2026, 11, 26, 10, 0, tzinfo=timezone.utc)


def test_new_record_starts_low_and_due_tomorrow():
    s = wm.new_record(NOW)
    assert s.mastery == pytest.approx(0.3)
    assert (s.streak, s.stage) == (0, 1)
    assert s.next_review_at == NOW + timedelta(days=1)
    assert s.status == "unreview"


def test_correct_raises_mastery():
    s = wm.apply_result(wm.new_record(NOW), "correct", NOW)
    assert s.mastery == pytest.approx(0.3 + 0.7 * 0.35)      # 0.545
    assert s.streak == 1


def test_wrong_lowers_mastery_and_resets_streak_and_stage():
    s = wm.WrongState(mastery=0.8, streak=2, stage=4, next_review_at=NOW, status="aha_achieved")
    r = wm.apply_result(s, "wrong", NOW)
    assert r.mastery == pytest.approx(0.8 * 0.6)
    assert r.streak == 0
    assert r.stage == 1 and r.next_review_at == NOW + timedelta(days=1)
    assert r.status == "unreview"


def test_unknown_lowers_more_than_wrong():
    s = wm.WrongState(mastery=0.6, streak=1, stage=2, next_review_at=NOW, status="unreview")
    assert wm.apply_result(s, "unknown", NOW).mastery == pytest.approx(0.6 * 0.5)
    assert wm.apply_result(s, "unknown", NOW).mastery < wm.apply_result(s, "wrong", NOW).mastery


def test_three_correct_in_a_row_masters_but_two_do_not():
    s = wm.new_record(NOW)
    s = wm.apply_result(s, "correct", NOW)
    s = wm.apply_result(s, "correct", NOW)
    assert s.status == "unreview" and s.mastery < 0.8
    s = wm.apply_result(s, "correct", NOW)                    # 第 3 次：0.808 + 连对奖励 0.05
    assert s.mastery == pytest.approx(0.8578, abs=1e-3)
    assert s.status == "aha_achieved"


def test_wrong_after_correct_breaks_the_streak_bonus():
    s = wm.new_record(NOW)
    s = wm.apply_result(s, "correct", NOW)
    s = wm.apply_result(s, "wrong", NOW)
    assert s.streak == 0
    s = wm.apply_result(s, "correct", NOW)
    assert s.streak == 1


def test_weight_scales_the_change():
    full = wm.apply_result(wm.new_record(NOW), "correct", NOW, weight=1.0)
    part = wm.apply_result(wm.new_record(NOW), "correct", NOW, weight=0.7)
    assert part.mastery == pytest.approx(0.3 + 0.7 * 0.35 * 0.7)
    assert 0.3 < part.mastery < full.mastery


def test_mastery_is_clamped():
    top = wm.WrongState(mastery=0.97, streak=5, stage=3, next_review_at=NOW, status="aha_achieved")
    assert wm.apply_result(top, "correct", NOW).mastery == pytest.approx(0.98)
    low = wm.WrongState(mastery=0.06, streak=0, stage=1, next_review_at=NOW, status="unreview")
    assert wm.apply_result(low, "unknown", NOW).mastery == pytest.approx(0.05)


def test_threshold_is_configurable():
    s = wm.WrongState(mastery=0.5, streak=0, stage=1, next_review_at=NOW, status="unreview")
    r = wm.apply_result(s, "correct", NOW, threshold=0.6)     # 0.5 -> 0.675
    assert r.status == "aha_achieved"


def test_correct_when_due_advances_stage_by_interval():
    s = wm.WrongState(mastery=0.5, streak=0, stage=1, next_review_at=NOW - timedelta(hours=1), status="unreview")
    r = wm.apply_result(s, "correct", NOW)
    assert r.stage == 2 and r.next_review_at == NOW + timedelta(days=2)
    r = wm.apply_result(replace(r, next_review_at=NOW), "correct", NOW)   # 再到期一次
    assert r.stage == 3 and r.next_review_at == NOW + timedelta(days=4)


def test_correct_before_due_changes_mastery_but_not_stage():
    due = NOW + timedelta(days=3)
    s = wm.WrongState(mastery=0.5, streak=0, stage=3, next_review_at=due, status="unreview")
    r = wm.apply_result(s, "correct", NOW)
    assert r.mastery > 0.5
    assert (r.stage, r.next_review_at) == (3, due)


def test_finishing_the_last_round_leaves_the_queue():
    s = wm.WrongState(mastery=0.9, streak=3, stage=6, next_review_at=NOW - timedelta(days=1), status="aha_achieved")
    r = wm.apply_result(s, "correct", NOW)
    assert r.next_review_at is None and r.stage == 6


def test_completed_item_stays_out_of_queue_on_correct_but_returns_on_wrong():
    s = wm.WrongState(mastery=0.9, streak=3, stage=6, next_review_at=None, status="aha_achieved")
    assert wm.apply_result(s, "correct", NOW).next_review_at is None
    r = wm.apply_result(s, "wrong", NOW)
    assert r.stage == 1 and r.next_review_at == NOW + timedelta(days=1)


def test_intervals_are_the_agreed_six_rounds():
    assert wm.REVIEW_INTERVALS == (1, 2, 4, 7, 15, 30)


# ── 与数据库行（ORM 对象）之间的转换 ──
from decimal import Decimal
from types import SimpleNamespace


def _row(**kw):
    base = dict(mastery_prob=Decimal("0.500"), correct_streak=1, review_stage=2, next_review_at=NOW,
                review_status="unreview", aha_at=None, last_review_at=None)
    base.update(kw)
    return SimpleNamespace(**base)


def test_state_from_row_maps_legacy_pending_statuses():
    for legacy in ("unreview", "reviewing", "pending_consolidation"):
        s = wm.state_from_row(_row(review_status=legacy))
        assert s.status == "unreview" and s.mastery == pytest.approx(0.5) and (s.streak, s.stage) == (1, 2)
    assert wm.state_from_row(_row(review_status="aha_achieved")).status == "aha_achieved"


def test_write_state_sets_fields_and_aha_time_on_becoming_mastered():
    row = _row()
    wm.write_state(row, wm.WrongState(0.86, 3, 3, NOW + timedelta(days=4), "aha_achieved"), NOW)
    assert float(row.mastery_prob) == pytest.approx(0.86) and row.correct_streak == 3 and row.review_stage == 3
    assert row.next_review_at == NOW + timedelta(days=4) and row.last_review_at == NOW
    assert row.review_status == "aha_achieved" and row.aha_at == NOW


def test_write_state_keeps_original_aha_time_while_still_mastered():
    first = NOW - timedelta(days=5)
    row = _row(review_status="aha_achieved", aha_at=first)
    wm.write_state(row, wm.WrongState(0.9, 4, 3, NOW, "aha_achieved"), NOW)
    assert row.aha_at == first


def test_write_state_clears_aha_time_when_falling_back_to_pending():
    row = _row(review_status="aha_achieved", aha_at=NOW - timedelta(days=5))
    wm.write_state(row, wm.WrongState(0.4, 0, 1, NOW + timedelta(days=1), "unreview"), NOW)
    assert row.review_status == "unreview" and row.aha_at is None
