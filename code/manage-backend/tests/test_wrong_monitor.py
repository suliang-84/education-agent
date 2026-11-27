"""错题识别监控：趋势补零、成功率、失败原因归类（纯函数）"""
from datetime import date

from app.services import wrong_monitor as wm

TODAY = date(2026, 11, 27)


def test_trend_fills_missing_days_oldest_first():
    rows = [{"day": date(2026, 11, 25), "total": 4, "failed": 1, "tokens": 900}]
    out = wm.fill_trend(rows, days=3, today=TODAY)
    assert [d["date"] for d in out] == ["2026-11-25", "2026-11-26", "2026-11-27"]
    assert out[0] == {"date": "2026-11-25", "total": 4, "failed": 1, "tokens": 900}
    assert out[1] == {"date": "2026-11-26", "total": 0, "failed": 0, "tokens": 0}


def test_trend_ignores_days_out_of_range():
    out = wm.fill_trend([{"day": date(2026, 10, 1), "total": 9, "failed": 0, "tokens": 1}], days=3, today=TODAY)
    assert sum(d["total"] for d in out) == 0


def test_success_rate():
    assert wm.success_rate(done=8, failed=2) == 80.0
    assert wm.success_rate(done=0, failed=0) is None
    assert wm.success_rate(done=1, failed=2) == 33.3


def test_failure_category_groups_free_text_reasons():
    assert wm.failure_category("当前 AI 模型可能不支持识别图片：请配置支持视觉的模型（LLM_VISION_*）") == "模型不支持图片"
    assert wm.failure_category("识别超时") == "超时"
    assert wm.failure_category("没有识别出有效内容：没有识别出题干") == "识别不出题目"
    assert wm.failure_category("AI 服务未配置") == "AI 服务未配置"
    assert wm.failure_category("AI 服务异常：ReadTimeout") == "AI 服务异常"
    assert wm.failure_category(None) == "未知"
    assert wm.failure_category("别的什么原因") == "其他"


def test_group_failures_counts_by_category_sorted():
    out = wm.group_failures([("识别超时", 3), ("AI 服务异常：X", 2), ("AI 服务异常：Y", 4), (None, 1)])
    assert out == [{"category": "AI 服务异常", "count": 6}, {"category": "超时", "count": 3}, {"category": "未知", "count": 1}]
