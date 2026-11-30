"""AI 创建实验：回复解析、JSON Patch、提示词拼装、额度（纯函数）"""
import copy
import json

import pytest

from app.services import lab_ai as ai
from app.services.lab_ai_prompt import SYSTEM_PROMPT

SPEC = {"schema_version": "1.0", "meta": {"code": "demo", "name": "x", "subject": "physics"},
        "lessons": [{"id": "l1", "title": "t", "explain": "e", "steps": ["a"], "params": [{"key": "m", "label": "质量", "min": 0.1, "max": 2, "default": 0.5}],
                     "state": {}, "equations": [], "scene": [{"part": "ball", "pos": [0, 0, 0]}], "readouts": []}]}


def test_parse_reply_with_a_full_spec_and_with_a_patch():
    r = ai.parse_reply('```json\n' + json.dumps({"reply": "好了", "assumptions": "无摩擦", "change_note": "初版", "spec": SPEC}) + '\n```')
    assert r["spec"]["meta"]["code"] == "demo" and r["patch"] is None and r["assumptions"] == "无摩擦"
    p = ai.parse_reply(json.dumps({"reply": "改了", "patch": [{"op": "replace", "path": "/lessons/0/title", "value": "新"}]}) + "（多余的话）")
    assert p["patch"] and p["spec"] is None


@pytest.mark.parametrize("raw", ["不是 JSON", "", '{"reply": "x"}', '{"spec": {}}', '{"patch": []}', "[1,2]"])
def test_parse_reply_rejects_unusable_output(raw):
    with pytest.raises(ValueError):
        ai.parse_reply(raw)


def test_apply_patch_replace_add_remove_without_mutating_the_original():
    orig = copy.deepcopy(SPEC)
    out = ai.apply_patch(SPEC, [
        {"op": "replace", "path": "/lessons/0/params/0/max", "value": 3},
        {"op": "add", "path": "/lessons/0/scene/-", "value": {"part": "box", "pos": [1, 0, 0], "size": [1, 1, 1]}},
        {"op": "add", "path": "/lessons/0/steps/0", "value": "先看一遍"},
        {"op": "remove", "path": "/lessons/0/readouts"},
        {"op": "add", "path": "/suggested_kps", "value": ["杠杆"]},
    ])
    assert out["lessons"][0]["params"][0]["max"] == 3 and len(out["lessons"][0]["scene"]) == 2
    assert out["lessons"][0]["steps"] == ["先看一遍", "a"] and "readouts" not in out["lessons"][0] and out["suggested_kps"] == ["杠杆"]
    assert SPEC == orig


@pytest.mark.parametrize("ops,msg", [
    ([{"op": "replace", "path": "/meta/code", "value": "hack"}], "不能修改"),
    ([{"op": "replace", "path": "/schema_version", "value": "2.0"}], "不能修改"),
    ([{"op": "replace", "path": "/lessons/5/title", "value": "x"}], "不存在或越界"),
    ([{"op": "replace", "path": "/lessons/0/nope", "value": 1}], "不存在或越界"),
    ([{"op": "remove", "path": "/lessons/0/nope"}], "不存在或越界"),
    ([{"op": "move", "path": "/a"}], "op 只能是"),
    ([{"op": "add", "path": "lessons", "value": 1}], "路径不合法"),
    ([], "非空数组"),
    ([{"op": "add", "path": "/suggested_kps", "value": 1}] * 61, "最多"),
])
def test_apply_patch_rejects_bad_operations(ops, msg):
    with pytest.raises(ValueError, match=msg):
        ai.apply_patch(SPEC, ops)


def test_sanitize_text_turns_latex_into_plain_symbols_but_leaves_expressions_alone():
    s = copy.deepcopy(SPEC)
    s["lessons"][0].update(explain="周期 $T=2\\pi\\sqrt{m/k}$", steps=["令 $x\\le 3$"], task={"goal": "求 $v^2$", "summary": "ok", "done_when": {"records_at_least": 3}})
    s["lessons"][0]["equations"] = [{"d": "x", "expr": "-k*x/m"}]
    out = ai.sanitize_text(s)
    assert "$" not in out["lessons"][0]["explain"] and "π" in out["lessons"][0]["explain"] and "≤" in out["lessons"][0]["steps"][0] and "v²" in out["lessons"][0]["task"]["goal"]
    assert out["lessons"][0]["equations"] == s["lessons"][0]["equations"]


def test_build_messages_first_generation_and_edit():
    exp = {"code": "demo", "name": "弹簧", "subject": "physics", "grade": "高一", "summary": "s"}
    first = ai.build_messages([], None, "做一个弹簧振子", exp)
    assert first[0]["role"] == "system" and first[0]["content"] == SYSTEM_PROMPT
    assert "首次生成" in first[-1]["content"] and "【当前规格】" not in first[-1]["content"] and "做一个弹簧振子" in first[-1]["content"] and "demo" in first[-1]["content"]
    hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(20)]
    edit = ai.build_messages(hist, SPEC, "弹簧再粗一点", exp)
    assert "【当前规格】" in edit[-1]["content"] and "patch" in edit[-1]["content"]
    assert len(edit) == 1 + ai.HISTORY_TURNS * 2 + 1                      # 只带最近几轮
    assert edit[1]["content"] == "m8"


def test_quota_and_fix_request():
    assert ai.quota_left(0) == ai.DAILY_LIMIT and ai.quota_left(ai.DAILY_LIMIT) == 0 and ai.quota_left(999) == 0
    out = ai.fix_request([{"path": "lessons[0].equations[0].expr", "message": "未声明的名字「zz」"}, {"path": "", "message": "模拟发散"}])
    assert "lessons[0].equations[0].expr" in out and "整体" in out and "patch" in out


def test_system_prompt_documents_every_part_and_the_safety_rules():
    for part in ("ball", "box", "plane", "grid", "axes", "spring", "arrow", "label", "curve", "lever", "line"):
        assert f'"part":"{part}"' in SYSTEM_PROMPT, part
    for rule in ("JSON Pointer", "不要用 $", "schema_version", "records_at_least", "不支持"):
        assert rule in SYSTEM_PROMPT, rule
