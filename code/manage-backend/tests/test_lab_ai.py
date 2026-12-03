"""AI 创建实验：回复解析、JSON Patch、提示词拼装、额度（纯函数）"""
import copy
import json

import pytest

from app.services import lab_ai as ai
from app.services.lab_ai_prompt import CORE, KIT_CHEM, KIT_CIRCUIT, KIT_FIELD, SYSTEM_PROMPT, build_system_prompt, select_kits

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
    assert first[0]["role"] == "system" and first[0]["content"].startswith(CORE)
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
    for part in ("ball", "box", "cylinder", "cone", "torus", "plane", "grid", "axes", "spring", "arrow", "label", "curve", "path", "arc", "lever", "line", "polyline", "group",
                 "battery", "resistor", "bulb", "switch", "meter", "flow", "vessel", "lamp", "bubbles", "stand", "particles", "vectorfield", "tone"):
        assert f'"part":"{part}"' in SYSTEM_PROMPT, part
    for rule in ("可交互", "phenolphthalein", "cuso4", "dropper", "stream", "sediment", "indicator", "drag", "tap", "material", "glass", "JSON Pointer", "不要用 $", "schema_version", "records_at_least", "不支持"):
        assert rule in SYSTEM_PROMPT, rule


def test_kits_are_only_attached_when_relevant():
    assert select_kits("physics", ["做一个弹簧振子"]) == []
    assert select_kits("physics", ["串联电路里灯泡的亮度"]) == ["circuit"]
    assert select_kits("chemistry", ["酸碱中和滴定"]) == ["chem"]
    assert select_kits("chemistry", ["做一个实验"]) == ["chem"]                       # 化学学科默认带仪器套件
    assert select_kits("physics", ["分子热运动与温度"]) == ["field"]
    assert select_kits("physics", ["电场线与点电荷"]) == ["field"]
    assert select_kits("physics", ["音调与响度"]) == ["field"]
    assert select_kits("physics", ["加热水到沸腾，看气泡"]) == ["chem"]
    assert select_kits("physics", ["加热烧杯里的水，观察温度变化"]) == ["chem", "field"]    # 同时涉及仪器和温度
    # 改稿时，当前规格里已经用到的部件也会带上对应套件（即使这次的要求里没提）
    assert select_kits("physics", ["把亮度调大一点"], '{"part": "bulb", "pos": [0,0,0]}') == ["circuit"]


def test_the_prompt_stays_small_for_simple_experiments_and_never_drops_the_core():
    simple = build_system_prompt("physics", ["做一个弹簧振子"])
    full = build_system_prompt("physics", ["串联电路 烧杯 分子 电场 声音"])
    assert simple.startswith(CORE) and full.startswith(CORE) and CORE in SYSTEM_PROMPT
    assert KIT_CIRCUIT not in simple and KIT_CHEM not in simple and KIT_FIELD not in simple
    assert KIT_CIRCUIT in full and KIT_CHEM in full and KIT_FIELD in full
    assert len(simple) < len(full) * 0.8                                            # 简单实验省下五分之一以上的输入
    for must in ("events", "switch", "group", "if(c,a,b)", "scale"):
        assert must in simple, must                                                  # 通用能力永远在


def test_prompt_teaches_the_three_quests_and_the_judging_convention():
    for must in ("quests（新实验必须写", "正好 3 道", "值 > 0 为通过", "tol - abs", "min(条件1, 条件2", "measure", "由浅入深", "做不出来", "把 ask 里提到的所有条件都写进去", "不要重复同一种操作"):
        assert must in CORE, must
    assert "新实验不要写" in CORE                     # 旧版 task 不再推荐


def test_prompt_teaches_the_learning_flow():
    for must in ("intro", "demo", "say", "level", "setup", "开始做题", "备料", "basic / advanced / challenge", "hint", "原理提示"):
        assert must in CORE, must


def test_sanitize_text_covers_intro_demo_and_setup():
    s = copy.deepcopy(SPEC)
    l = s["lessons"][0]
    l["intro"] = {"purpose": "验证 $v^2$", "principle": "$x\\le 3$", "materials": ["弹簧 $k$"]}
    l["demo"] = [{"say": "周期 $T=2\\pi\\sqrt{m/k}$"}]
    l["quests"] = [{"ask": "a", "check": "1", "setup": {"set": {"m": 1}, "note": "令 $x\\le 3$"}}]
    out = ai.sanitize_text(s)["lessons"][0]
    assert "$" not in out["intro"]["purpose"] + out["intro"]["principle"] + out["intro"]["materials"][0]
    assert "$" not in out["demo"][0]["say"] and "π" in out["demo"][0]["say"]
    assert "$" not in out["quests"][0]["setup"]["note"] and "≤" in out["quests"][0]["setup"]["note"]


def test_sanitize_text_covers_the_quests():
    s = copy.deepcopy(SPEC)
    s["lessons"][0]["quests"] = [{"ask": "令 $x\\le 3$", "check": "1 - x", "summary": "$v^2$", "hint": "因为 $v^2$", "measure": {"label": "角 $\\theta$", "expr": "x"}}] * 3
    q = ai.sanitize_text(s)["lessons"][0]["quests"][0]
    assert "$" not in q["hint"] and "$" not in q["ask"] and "≤" in q["ask"] and "v²" in q["summary"] and "θ" in q["measure"]["label"] and q["check"] == "1 - x"


def test_prompt_forbids_chinese_names_and_asks_for_ascii():
    assert "绝对不能含汉字" in CORE and "F_buoy" in CORE


def test_auto_fix_only_when_check_failed_and_within_limit():
    ai.can_auto_fix("fail", 0)
    ai.can_auto_fix("fail", ai.MAX_AUTO_FIX - 1)
    for status, n in (("pass", 0), ("none", 0), ("fail", ai.MAX_AUTO_FIX)):
        with pytest.raises(ValueError):
            ai.can_auto_fix(status, n)


def test_prompt_makes_the_model_a_senior_3d_modeller_with_materials_and_detail():
    for must in ("资深 3D 建模师", "建模规范", "bevel", "marble", "tile", "grass", "立足之处", "不要用一个球 / 一个盒子代表一件器具", "不少于 8 个部件"):
        assert must in CORE, must
