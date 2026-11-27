from app.services import wrong_review as wr
from app.services import wrong_review_judge as j


# ── 判分模式 ──
def test_judge_mode():
    assert j.judge_mode("SINGLE_CHOICE", False) == "rule"
    assert j.judge_mode("FILL_BLANK", False) == "rule"
    assert j.judge_mode("APPLICATION", False) == "ai"
    assert j.judge_mode("SINGLE_CHOICE", True) == "ai"      # 拍照题一律 AI
    assert j.judge_mode(None, False) == "ai"


def test_rule_judge_choice_fill():
    assert j.rule_judge({"type": "SINGLE_CHOICE", "correct": "C"}, "SINGLE_CHOICE", "c", None)
    assert not j.rule_judge({"type": "SINGLE_CHOICE", "correct": "C"}, "SINGLE_CHOICE", "B", None)
    assert j.rule_judge({"type": "MULTIPLE_CHOICE", "correct": ["A", "B"]}, "MULTIPLE_CHOICE", "BA", None)
    assert j.rule_judge({"type": "TRUE_FALSE", "correct": True}, "TRUE_FALSE", "正确", None)
    fill = {"type": "FILL_BLANK", "correct": ["1.4×10⁹", "55"]}
    assert j.rule_judge(fill, "FILL_BLANK", None, ["1.4 x 10^9", " 55 "])
    assert not j.rule_judge(fill, "FILL_BLANK", None, ["1.4×10⁹", "56"])


def test_answer_is_empty():
    assert j.answer_is_empty("SINGLE_CHOICE", "", None)
    assert j.answer_is_empty("FILL_BLANK", None, ["", "  "])
    assert not j.answer_is_empty("FILL_BLANK", None, ["", "5"])
    assert not j.answer_is_empty("APPLICATION", "x=3", None)


def test_stored_answer():
    assert j.stored_answer(None, ["a", None]) == ["a", ""]
    assert j.stored_answer(" C ", None) == "C"
    assert j.stored_answer("  ", None) is None


# ── AI 输出解析 ──
def test_parse_verdict():
    assert j.parse_verdict('{"verdict": "correct", "reason": "答案一致"}') == ("correct", "答案一致")
    assert j.parse_verdict('```json\n{"verdict": "wrong", "reason": "漏了单位"}\n```') == ("wrong", "漏了单位")
    assert j.parse_verdict('好的：{"verdict": "unsure"}')[0] == "unsure"
    assert j.parse_verdict('{"verdict": "maybe"}') is None
    assert j.parse_verdict("不是 JSON") is None
    assert len(j.parse_verdict('{"verdict":"correct","reason":"' + "长" * 300 + '"}')[1]) == j.REASON_MAX


def test_reference_text():
    app = {"type": "APPLICATION", "final_answer": "60°和120°", "key_steps": ["设x", "解得x=60"]}
    t = j.reference_text(app, None, None)
    assert "60°和120°" in t and "设x" in t
    assert "A. 2<x<8" in j.reference_text(None, None, {"answer": "A. 2<x<8"})
    assert j.reference_text(None, None, None) == ""


async def test_ai_judge_without_reference_degrades():
    assert await j.ai_judge("题", "", "我的答案") is None      # 没有参照答案 → 不调用 AI，降级自评
    assert await j.ai_judge("题", "标准答案：1", "  ") is None


# ── 前端答题区规格 ──
def test_input_spec():
    stem = "下列正确的是（ ）\nA. 甲\nB. 乙\nC. 丙"
    s = wr.input_spec(stem, "SINGLE_CHOICE", {"correct": "C"}, False)
    assert s["answer_mode"] == "single" and s["stem"] == "下列正确的是（ ）" and [o["key"] for o in s["options"]] == ["A", "B", "C"]
    assert wr.input_spec("题干没有选项", "MULTIPLE_CHOICE", {"correct": ["A"]}, False)["answer_mode"] == "text"   # 拆不出选项 → 文本框
    assert wr.input_spec("判断", "TRUE_FALSE", {"correct": True}, False)["answer_mode"] == "judge"
    b = wr.input_spec("填 ___ 和 ___", "FILL_BLANK", {"correct": ["1", "2"]}, False)
    assert b["answer_mode"] == "blank" and b["blank_count"] == 2
    assert wr.input_spec(stem, "SINGLE_CHOICE", None, True)["answer_mode"] == "text"      # 拍照题只给文本框
    assert "correct" not in str(wr.input_spec(stem, "SINGLE_CHOICE", {"correct": "C"}, False))   # 不泄露答案


# ── 查看答案时的展示 ──
def test_answer_display():
    assert wr.answer_display({"type": "TRUE_FALSE", "correct": False}, None, None)["correct_answer"] == "错"
    assert wr.answer_display({"type": "FILL_BLANK", "correct": ["55", "145"]}, None, None)["correct_answer"] == "55、145"
    assert wr.answer_display({"type": "MULTIPLE_CHOICE", "correct": ["A", "C"]}, None, None)["correct_answer"] == "AC"
    d = wr.answer_display({"type": "APPLICATION", "final_answer": "60°", "key_steps": ["设x", "解得"]}, None, None)
    assert d["correct_answer"] == "60°" and d["ai_solution"]["steps"] == ["设x", "解得"]
    assert wr.answer_display(None, " 42 ", {"steps": []})["correct_answer"] == "42"
