"""复习 / 练习做错后的错因重判：决策规则与提示词拼装（纯函数）"""
import pytest

from app.services import wrong_cause_review as r


@pytest.mark.parametrize("current,source,pending,new,conf,want", [
    # 没有结论
    ("model", "ai", None, None, 0.9, "none"),
    # 一致：保持，清掉待定
    ("model", "ai", "misread", "model", 0.9, "keep"),
    ("model", "student", None, "model", 0.9, "keep"),
    # 当前没有错因（不确定）：把握够就写入
    (None, "ai", None, "model", 0.55, "apply"),
    (None, "ai", None, "model", 0.54, "none"),
    # AI 已有错因：高把握直接改；连续两次同一个新错因也改；否则存待定
    ("model", "ai", None, "misread", 0.8, "apply"),
    ("model", "ai", "misread", "misread", 0.6, "apply"),
    ("model", "ai", "careless", "misread", 0.7, "suggest"),
    ("model", "ai", None, "misread", 0.59, "none"),
    # 学生选的：AI 只能给建议，不直接改
    ("model", "student", None, "misread", 0.95, "suggest"),
    ("model", "student", None, "misread", 0.6, "suggest"),
    ("model", "student", None, "misread", 0.5, "none"),
])
def test_decide(current, source, pending, new, conf, want):
    assert r.decide(current, source, pending, new, conf) == want


def test_a_student_pick_is_never_applied_directly():
    for conf in (0.6, 0.8, 0.99):
        assert r.decide("model", "student", "misread", "misread", conf) == "suggest"


@pytest.mark.parametrize("v,want", [
    (None, ""), ("C", "C"), (["55", "145"], "55 / 145"), ({"text": "步骤", "final_answer": "12"}, "步骤 最终答案：12"), ({"final_answer": "12"}, "最终答案：12"),
])
def test_answer_text(v, want):
    assert r.answer_text(v) == want


def test_build_content_has_current_cause_and_recent_attempts():
    out = r.build_content("【题目】x", "审题遗漏", [{"method": "review", "result": "wrong", "student_answer": "B"}, {"method": "practice", "result": "unknown", "student_answer": None}])
    assert "【当前认定的错因】审题遗漏" in out
    assert "- 今日复习做错：B" in out and "- 举一反三不会做：（未作答）" in out
    assert "暂无" in r.build_content("【题目】x", None, [])
    assert "最近几次" not in r.build_content("【题目】x", None, [])
