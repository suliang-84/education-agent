"""错题本 P1：可配置项（已攻克阈值 / 复习间隔 / 每日复习上限）的校验与合并"""
from datetime import datetime, timedelta, timezone

import pytest

from app.services import wrong_book_config as cfg
from app.services import wrong_mastery as wm

NOW = datetime(2026, 11, 26, 10, 0, tzinfo=timezone.utc)


def test_defaults():
    c = cfg.merge(None)
    assert c == {"threshold": 0.8, "intervals": [1, 2, 4, 7, 15, 30], "daily_review_cap": 20,
                 "external_enabled": True, "daily_recognition_cap": 20, "confidence_threshold": 0.7}


def test_merge_keeps_unspecified_defaults_and_ignores_unknown_keys():
    c = cfg.merge({"threshold": 0.7, "bogus": 1})
    assert c["threshold"] == 0.7 and c["intervals"] == [1, 2, 4, 7, 15, 30] and "bogus" not in c


@pytest.mark.parametrize("bad", [0.59, 0.96, "x", None])
def test_threshold_must_be_between_0_6_and_0_95(bad):
    with pytest.raises(ValueError):
        cfg.validate({**cfg.merge(None), "threshold": bad})


@pytest.mark.parametrize("bad", [[], [0, 1], [2, 1], [1, 1], list(range(1, 14)), [1, 400], ["a"], "1,2"])
def test_intervals_must_be_positive_increasing_days_within_limits(bad):
    with pytest.raises(ValueError):
        cfg.validate({**cfg.merge(None), "intervals": bad})


@pytest.mark.parametrize("bad", [0, 201, "x"])
def test_daily_cap_range(bad):
    with pytest.raises(ValueError):
        cfg.validate({**cfg.merge(None), "daily_review_cap": bad})


def test_valid_config_passes():
    cfg.validate({**cfg.merge(None), "threshold": 0.9, "intervals": [1, 3, 7], "daily_review_cap": 50})


def test_mastery_uses_custom_intervals():
    s = wm.new_record(NOW, intervals=[3, 9])
    assert s.next_review_at == NOW + timedelta(days=3)
    r = wm.apply_result(wm.WrongState(0.5, 0, 1, NOW - timedelta(hours=1), "unreview"), "correct", NOW, intervals=[3, 9])
    assert r.stage == 2 and r.next_review_at == NOW + timedelta(days=9)
    done = wm.apply_result(wm.WrongState(0.5, 0, 2, NOW - timedelta(hours=1), "unreview"), "correct", NOW, intervals=[3, 9])
    assert done.next_review_at is None            # 只有 2 轮，第 2 轮做完就移出


@pytest.mark.parametrize("bad", [0, 501, "x", True])
def test_daily_recognition_cap_range(bad):
    with pytest.raises(ValueError):
        cfg.validate({**cfg.merge(None), "daily_recognition_cap": bad})


@pytest.mark.parametrize("bad", [0.29, 0.96, "x"])
def test_confidence_threshold_range(bad):
    with pytest.raises(ValueError):
        cfg.validate({**cfg.merge(None), "confidence_threshold": bad})


@pytest.mark.parametrize("bad", ["yes", 1, None])
def test_external_switch_must_be_boolean(bad):
    with pytest.raises(ValueError):
        cfg.validate({**cfg.merge(None), "external_enabled": bad})
