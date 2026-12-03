"""错题本：AI 解答的提示词与结果解析（纯函数）"""
import json

import pytest

from app.services import wrong_solution as ws


def _raw(**kw):
    d = {"answer": "x = 4", "steps": ["先展开括号：2x + 6 = 14", "移项：2x = 8", "x = 4"], "pitfalls": ["括号里的 3 也要乘 2"], "diagnosis": "你的解法里 3 没有乘 2"}
    d.update(kw)
    return json.dumps(d, ensure_ascii=False)


def test_parse_normal():
    out = ws.parse_solution(_raw(), power_view="CONSTRUCT")
    assert out == {"answer": "x = 4", "steps": ["先展开括号：2x + 6 = 14", "移项：2x = 8", "x = 4"],
                   "pitfalls": ["括号里的 3 也要乘 2"], "diagnosis": "你的解法里 3 没有乘 2", "power_view": "CONSTRUCT"}


def test_parse_accepts_code_fence_and_extra_text():
    out = ws.parse_solution("好的：\n```json\n" + _raw() + "\n```", power_view=None)
    assert out["answer"] == "x = 4" and out["power_view"] is None


def test_steps_are_required():
    with pytest.raises(ValueError):
        ws.parse_solution(_raw(steps=[]), power_view=None)
    with pytest.raises(ValueError):
        ws.parse_solution(_raw(steps="直接得出"), power_view=None)


def test_lists_are_cleaned_and_limited():
    out = ws.parse_solution(_raw(steps=["  a  ", "", 3, "b"] + ["c"] * 20, pitfalls=["p"] * 9), power_view=None)
    assert out["steps"][:3] == ["a", "3", "b"] and len(out["steps"]) == 12
    assert len(out["pitfalls"]) == 3


def test_diagnosis_is_dropped_without_student_answer_flag_irrelevant_but_blank_becomes_none():
    assert ws.parse_solution(_raw(diagnosis="  "), power_view=None)["diagnosis"] is None
    assert ws.parse_solution(_raw(diagnosis=None), power_view=None)["diagnosis"] is None


def test_invalid_power_view_becomes_none():
    assert ws.parse_solution(_raw(), power_view="MAGIC")["power_view"] is None


def test_not_json_raises():
    with pytest.raises(ValueError):
        ws.parse_solution("我不会", power_view=None)


def test_build_messages_includes_student_info_and_power_view():
    m = ws.build_messages("数学", "初二", "解方程 2(x+3)=14", student_answer="x=5", student_note="括号怎么处理", power_view="DEDUCE")
    system, user = m[0]["content"], m[1]["content"]
    assert "数学" in system and "初二" in system
    assert "推演力" in system                      # 指定的视角
    assert "解方程 2(x+3)=14" in user and "x=5" in user and "括号怎么处理" in user
    assert "鼓励" in system and "弱" in system     # 学生可见：鼓励口吻，禁用「弱」字样


def test_build_messages_without_student_answer_asks_no_diagnosis():
    m = ws.build_messages("数学", "初二", "题", student_answer=None, student_note=None, power_view=None)
    assert "diagnosis" in m[0]["content"] and "留空" in m[0]["content"]
    assert "学生的错误解答" not in m[1]["content"]


def test_build_messages_needs_stem():
    with pytest.raises(ValueError):
        ws.build_messages("数学", "初二", "  ", None, None, None)


def test_prompt_demands_json_first():
    sys = ws.build_messages("数学", "初一", "x+1=2", None, None, None)[0]["content"]
    assert "第一个字符必须是 {" in sys
