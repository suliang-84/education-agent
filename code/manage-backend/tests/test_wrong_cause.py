"""错题本：平台训练错题的 AI 错因判断（纯函数）"""
import json

import pytest

from app.services import wrong_cause as wc

CAUSES = [("misread", "审题遗漏", "没读懂条件"), ("model", "不会建模", "不知道怎么列式"), ("careless", "计算粗心", "抄错数 / 算错数")]
CODES = {c for c, _, _ in CAUSES}


def raw(**kw):
    d = {"cause": "careless", "reason": "两步都对，只是最后一步算错了数", "confidence": 0.82}
    d.update(kw)
    return json.dumps(d, ensure_ascii=False)


def test_parse_normal():
    assert wc.parse_result(raw(), CODES, 0.6) == {"cause": "careless", "reason": "两步都对，只是最后一步算错了数", "confidence": 0.82}


def test_parse_accepts_code_fence_and_extra_text():
    assert wc.parse_result("分析如下：\n```json\n" + raw() + "\n```", CODES, 0.6)["cause"] == "careless"


@pytest.mark.parametrize("bad", ["我不知道", "[]", '{"cause": "careless"', ""])
def test_parse_garbage_returns_none(bad):
    assert wc.parse_result(bad, CODES, 0.6) is None


def test_unknown_cause_returns_none():
    assert wc.parse_result(raw(cause="magic"), CODES, 0.6) is None
    assert wc.parse_result(raw(cause=None), CODES, 0.6) is None


def test_low_confidence_is_dropped_rather_than_guessed():
    # 宁缺毋滥：把握不大就不标，比标错好
    assert wc.parse_result(raw(confidence=0.4), CODES, 0.6) is None
    assert wc.parse_result(raw(confidence=0.6), CODES, 0.6) is not None
    assert wc.parse_result(raw(confidence="很高"), CODES, 0.6) is None
    assert wc.parse_result(raw(confidence=True), CODES, 0.6) is None


def test_reason_is_trimmed_and_limited():
    out = wc.parse_result(raw(reason="  " + "字" * 200 + "  "), CODES, 0.6)
    assert len(out["reason"]) == wc.REASON_MAX
    assert wc.parse_result(raw(reason=None), CODES, 0.6)["reason"] is None
    assert wc.parse_result(raw(reason="  "), CODES, 0.6)["reason"] is None


def test_confidence_is_clamped():
    assert wc.parse_result(raw(confidence=1.7), CODES, 0.6)["confidence"] == 1.0


def test_build_messages_lists_causes_and_tells_the_model_to_abstain():
    m = wc.build_messages("数学", "初二", "题目内容……学生作答：B", CAUSES)
    system, user = m[0]["content"], m[1]["content"]
    assert "数学" in system and "初二" in system
    for code, label, _ in CAUSES:
        assert code in system and label in system
    assert "confidence" in system and "不要编造" in system
    assert user == "题目内容……学生作答：B"


def test_build_messages_needs_content():
    with pytest.raises(ValueError):
        wc.build_messages("数学", "初二", "  ", CAUSES)


def test_student_choice_is_never_overwritten():
    assert wc.can_overwrite("student") is False
    assert wc.can_overwrite("ai") is True
    assert wc.can_overwrite(None) is True


def test_needs_diagnosis_only_when_empty_and_not_student_set():
    assert wc.needs_diagnosis(None, None) is True
    assert wc.needs_diagnosis("", None) is True
    assert wc.needs_diagnosis("careless", "ai") is False
    assert wc.needs_diagnosis("careless", "student") is False
    assert wc.needs_diagnosis(None, "student") is False      # 学生主动清空过 → 不再替他判断
