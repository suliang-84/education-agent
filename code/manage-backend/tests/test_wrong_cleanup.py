"""错题本：未确认 / 已放弃的外部题自动清理的判定规则（纯函数）"""
from datetime import UTC, datetime, timedelta

from app.services import wrong_cleanup as wc

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def item(status, age_days, has_record=False, i="x"):
    return {"id": i, "status": status, "updated_at": NOW - timedelta(days=age_days), "has_record": has_record}


def ids(items):
    return [x["id"] for x in wc.select_purge(items, NOW)]


def test_unconfirmed_items_are_purged_after_7_days():
    assert ids([item("to_confirm", 7, i="a"), item("to_confirm", 6.9, i="b")]) == ["a"]
    assert ids([item("failed", 8, i="a")]) == ["a"]


def test_discarded_items_are_purged_after_1_day():
    assert ids([item("removed", 1, i="a"), item("removed", 0.5, i="b")]) == ["a"]


def test_in_progress_items_are_kept_unless_stuck_for_a_day():
    # 识别中 / 分析中 正常几十秒就结束；卡了一天以上说明任务丢了（服务重启等），也清掉
    assert ids([item("parsing", 0.01, i="a"), item("analyzing", 0.5, i="b")]) == []
    assert ids([item("parsing", 1.5, i="a"), item("analyzing", 2, i="b")]) == ["a", "b"]


def test_confirmed_items_are_never_purged():
    assert ids([item("confirmed", 400, has_record=True)]) == []


def test_items_with_a_wrong_record_are_never_purged_even_if_removed():
    assert ids([item("removed", 30, has_record=True), item("to_confirm", 30, has_record=True)]) == []


def test_thresholds_are_configurable():
    got = wc.select_purge([item("to_confirm", 3, i="a")], NOW, unconfirmed_days=2)
    assert [x["id"] for x in got] == ["a"]
