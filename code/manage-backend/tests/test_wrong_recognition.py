"""错题本 P2：识别结果的解析与校验（大模型输出 → 受约束的结构化结果；纯函数）"""
import json

import pytest

from app.services import wrong_recognition as wr

KPS = [(163, "余角与补角"), (159, "线段的比较与运算")]
CAUSES = {"misread", "model", "careless"}


def reply(**kw):
    d = {"stem": "已知线段AB=6，点C在AB上，且AC=2CB，求AC。", "question_type": "FILL_BLANK", "difficulty": "basic",
         "knowledge_points": ["线段的比较与运算"], "answer": "4", "solution": "AC=2CB，AB=AC+CB=3CB=6，CB=2，AC=4。",
         "student_answer": "3", "error_cause": "model", "primary_power": "CONSTRUCT", "confidence": 0.9}
    d.update(kw)
    return json.dumps(d, ensure_ascii=False)


def test_parses_a_clean_reply():
    r = wr.parse_result(reply(), KPS, CAUSES)
    assert r["stem"].startswith("已知线段AB=6")
    assert r["knowledge_point_ids"] == [159]
    assert (r["question_type"], r["difficulty"], r["error_cause"], r["primary_power"]) == ("FILL_BLANK", "basic", "model", "CONSTRUCT")
    assert r["confidence"] == pytest.approx(0.9) and r["unmapped_knowledge_points"] == []


def test_accepts_markdown_fences_and_surrounding_text():
    raw = "好的，识别结果如下：\n```json\n" + reply() + "\n```\n希望有帮助"
    assert wr.parse_result(raw, KPS, CAUSES)["stem"]


def test_knowledge_points_only_from_candidates_by_id_or_name():
    r = wr.parse_result(reply(knowledge_points=[163, "线段的比较与运算", "编造的知识点", 99999]), KPS, CAUSES)
    assert r["knowledge_point_ids"] == [163, 159]                      # 顺序保持，去重
    assert r["unmapped_knowledge_points"] == ["编造的知识点", 99999]     # 映射不到的单独列出，让人工确认


def test_unknown_values_become_none_instead_of_being_trusted():
    r = wr.parse_result(reply(question_type="ESSAY", difficulty="hard", error_cause="nope", primary_power="MAGIC"), KPS, CAUSES)
    assert (r["question_type"], r["difficulty"], r["error_cause"], r["primary_power"]) == (None, None, None, None)


def test_confidence_is_clamped_and_defaults():
    assert wr.parse_result(reply(confidence=7), KPS, CAUSES)["confidence"] == 1.0
    assert wr.parse_result(reply(confidence=-1), KPS, CAUSES)["confidence"] == 0.0
    assert wr.parse_result(reply(confidence="high"), KPS, CAUSES)["confidence"] == 0.5


def test_stem_is_required():
    with pytest.raises(ValueError):
        wr.parse_result(reply(stem="  "), KPS, CAUSES)
    with pytest.raises(ValueError):
        wr.parse_result("这不是 JSON", KPS, CAUSES)
    with pytest.raises(ValueError):
        wr.parse_result("[1, 2]", KPS, CAUSES)


def test_low_confidence_needs_attention():
    assert wr.needs_attention(wr.parse_result(reply(confidence=0.5), KPS, CAUSES), threshold=0.7)
    assert not wr.needs_attention(wr.parse_result(reply(confidence=0.9), KPS, CAUSES), threshold=0.7)
    r = wr.parse_result(reply(confidence=0.95, knowledge_points=["编造"]), KPS, CAUSES)
    assert wr.needs_attention(r, threshold=0.7)                          # 知识点映射不上，也要人工看


def test_messages_carry_candidates_and_image():
    m = wr.build_messages("数学", "初一", KPS, [("misread", "审题遗漏")], text=None, image_data_url="data:image/png;base64,AAAA")
    assert m[0]["role"] == "system" and "余角与补角" in m[0]["content"] and "misread" in m[0]["content"]
    user = m[1]["content"]
    assert user[0]["type"] == "image_url" and user[0]["image_url"]["url"].startswith("data:image/png")
    m2 = wr.build_messages("数学", "初一", KPS, [], text="3x+6=21 求x", image_data_url=None)
    assert m2[1]["content"] == "3x+6=21 求x"


def test_messages_need_some_input():
    with pytest.raises(ValueError):
        wr.build_messages("数学", "初一", KPS, [], text=None, image_data_url=None)


@pytest.mark.parametrize("lean", [False, True])
def test_prompt_forbids_reasoning_and_formats_cleanly(lean):
    """难题上模型会把推理写进正文、用尽 token 也没写到 JSON：提示词必须明令直接输出 JSON；精简版不要答案 / 解析"""
    sys = wr.build_messages("数学", "初一", KPS, [("misread", "审题遗漏")], text="x", image_data_url=None, lean=lean)[0]["content"]
    assert "第一个字符必须是 {" in sys and "不要" in sys
    assert ("\n- answer：" in sys) is (not lean) and ("\n- solution：" in sys) is (not lean)


def test_prose_reply_has_no_json_and_lean_reply_parses():
    with pytest.raises(ValueError):
        wr.parse_result("让我分析一下规律。第 n 项 = (-2)^{n}，所以……", KPS, CAUSES)
    lean = json.dumps({"stem": "观察三行数……", "question_type": "APPLICATION", "difficulty": "challenge", "knowledge_points": [], "confidence": 0.9}, ensure_ascii=False)
    assert wr.parse_result(lean, KPS, CAUSES)["answer"] is None
