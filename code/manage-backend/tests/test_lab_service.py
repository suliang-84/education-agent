"""实验中心：规格结构校验、审核 / 启用 / 删除规则（纯函数）"""
import copy

import pytest

from app.services import lab_service as ls

LESSON = {"id": "l1", "title": "t", "explain": "e", "params": [], "state": {}, "equations": [], "scene": [], "readouts": []}
SPEC = {"schema_version": "1.0", "meta": {"code": "spring-oscillator", "name": "弹簧振子", "subject": "physics"}, "lessons": [LESSON], "suggested_kps": ["简谐运动"]}


def test_valid_spec_passes():
    assert ls.check_spec_basic(SPEC) == []


@pytest.mark.parametrize("mutate,expect", [
    (lambda s: s.update(schema_version="2.0"), "schema_version"),
    (lambda s: s["meta"].update(code="Bad Code"), "meta.code"),
    (lambda s: s["meta"].update(code="a"), "meta.code"),
    (lambda s: s.update(lessons=[]), "lessons"),
    (lambda s: s.update(lessons=[LESSON] * 13), "lessons"),
    (lambda s: s["lessons"][0].pop("equations"), "equations"),
    (lambda s: s["lessons"][0].update(params="x"), "params"),
])
def test_invalid_specs_are_rejected(mutate, expect):
    s = copy.deepcopy(SPEC); mutate(s)
    assert any(expect in e for e in ls.check_spec_basic(s))


def test_non_object_and_oversized_specs():
    assert ls.check_spec_basic([1]) == ["规格必须是 JSON 对象"]
    big = copy.deepcopy(SPEC); big["x"] = "字" * 40000
    assert any("过大" in e for e in ls.check_spec_basic(big))


def test_merge_meta_makes_the_form_values_authoritative_without_mutating():
    out = ls.merge_meta(SPEC, "新名字", "math", "高二")
    assert out["meta"] == {"code": "spring-oscillator", "name": "新名字", "subject": "math", "grade": "高二"}
    assert SPEC["meta"]["name"] == "弹簧振子" and "grade" not in SPEC["meta"]
    assert "grade" not in ls.merge_meta(SPEC, "x", "math", None)["meta"]


@pytest.mark.parametrize("report,want", [({"ok": True, "issues": []}, "pass"), ({"ok": True}, "pass"), ({"ok": False, "issues": [{"path": "a"}]}, "fail"),
                                          ({"ok": True, "issues": [{"path": "a"}]}, "fail"), (None, "none"), ({}, "none"), ("x", "none")])
def test_report_status(report, want):
    assert ls.report_status(report) == want


def test_submit_needs_a_passing_check_and_a_free_version():
    ls.can_submit("pass", "none"); ls.can_submit("pass", "rejected")
    for check, review, msg in [("none", "none", "自检"), ("fail", "none", "自检"), ("pass", "pending", "审核中"), ("pass", "approved", "已经审核通过")]:
        with pytest.raises(ValueError, match=msg):
            ls.can_submit(check, review)


def test_review_rules():
    ls.can_review("pending", "approve", None, 7)
    ls.can_review("pending", "reject", "公式有误", 0)
    with pytest.raises(ValueError, match="驳回必须填写原因"):
        ls.can_review("pending", "reject", "  ", 0)
    with pytest.raises(ValueError, match="全部勾选"):
        ls.can_review("pending", "approve", None, 6)
    with pytest.raises(ValueError, match="只有待审核"):
        ls.can_review("none", "approve", None, 7)
    with pytest.raises(ValueError, match="decision"):
        ls.can_review("pending", "maybe", None, 7)


def test_only_approved_versions_can_be_published():
    ls.can_publish("approved")
    for s in ("none", "pending", "rejected"):
        with pytest.raises(ValueError):
            ls.can_publish(s)


@pytest.mark.parametrize("status,want", [("in_review", "draft"), ("approved", "draft"), ("draft", "draft"), ("published", "published"), ("offline", "offline")])
def test_a_new_version_supersedes_pending_review(status, want):
    assert ls.status_after_new_version(status) == want


def test_published_experiments_cannot_be_deleted():
    with pytest.raises(ValueError, match="先停用"):
        ls.can_delete("published")
    for s in ("draft", "in_review", "approved", "offline"):
        ls.can_delete(s)


def test_card_summary():
    s = copy.deepcopy(SPEC); s["lessons"][0]["task"] = {"goal": "找规律", "done_when": {"records_at_least": 3}, "summary": "x"}
    assert ls.card_summary(s) == {"lessons": 1, "explain": "e", "goal": "找规律", "tasks": 1, "kps": ["简谐运动"]}
    assert ls.card_summary({"lessons": []})["lessons"] == 0


def test_quests_must_be_exactly_three_complete_questions():
    ok = copy.deepcopy(SPEC); q = {"ask": "把入射角调到 30°", "check": "1"}
    ok["lessons"][0]["quests"] = [q, q, q]
    assert ls.check_spec_basic(ok) == []
    for bad in ([q, q], [q] * 4, [q, q, {"ask": "x"}], [q, q, {"check": "1"}], "x"):
        s = copy.deepcopy(SPEC); s["lessons"][0]["quests"] = bad
        assert any("quests" in e for e in ls.check_spec_basic(s)), bad


def test_grade_filter_for_public_labs():
    from app.services.lab_service import grade_matches as m
    assert m("初二", "初二") and m(" 初二", "初二 ")
    assert not m("高一", "初二")
    assert m(None, "初二") and m("", "初二")        # 实验没写年级：通用
    assert m("高一", None)                          # 学生没设置年级：不过滤
