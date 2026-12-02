"""试卷批改：整卷识别的解析、约束与跨页合并（纯函数）"""
import json

import pytest

from app.services import exam_recognition as er


def raw(questions, note=""):
    return json.dumps({"questions": questions, "page_note": note}, ensure_ascii=False)


def q(**kw):
    base = {"no": "1", "section": "", "type": "SINGLE_CHOICE", "stem": "1+1=（ ）\nA. 1 B. 2", "student_answer": "B",
            "is_blank": False, "has_figure": False, "continues_from_prev": False, "continues_to_next": False, "confidence": 0.9}
    base.update(kw)
    return base


def test_build_messages_has_image_and_types():
    msgs = er.build_messages("数学", "八年级", 2, 4, "data:image/jpeg;base64,xx")
    assert msgs[0]["role"] == "system" and "第 2 页，共 4 页" in msgs[0]["content"] and "SINGLE_CHOICE" in msgs[0]["content"]
    assert msgs[1]["content"][0]["image_url"]["url"].startswith("data:image/jpeg")


def test_parse_page_cleans_fields():
    page = er.parse_page(raw([q(stem="3. 已知 $x^2\\le 4$，求 x", student_answer="$-2\\le x\\le 2$", section="一、选择题", confidence=1.5)]))
    item = page["questions"][0]
    assert item["stem_text"] == "已知 x²≤4，求 x"          # 去题号 + LaTeX 转普通符号
    assert item["student_answer"] == "-2≤x≤2"
    assert item["section_title"] == "一、选择题"
    assert item["recog_confidence"] == 1.0 and item["needs_check"] is False
    assert item["is_blank"] is False


def test_parse_page_blank_is_decided_by_answer_text():
    page = er.parse_page(raw([q(student_answer="", is_blank=False), q(student_answer="B", is_blank=True)]))
    assert [x["is_blank"] for x in page["questions"]] == [True, False]


def test_parse_page_low_confidence_needs_check_and_unknown_type():
    page = er.parse_page(raw([q(confidence=0.4, type="WEIRD")]), attention_threshold=0.7)
    item = page["questions"][0]
    assert item["needs_check"] is True and item["question_type"] is None


def test_parse_page_drops_items_without_stem_and_tolerates_fence():
    text = "```json\n" + raw([q(stem=""), q(stem="2+2=（ ）")], "本页有总分栏") + "\n```"
    page = er.parse_page(text)
    assert len(page["questions"]) == 1 and page["page_note"] == "本页有总分栏"


@pytest.mark.parametrize("bad", ["不是 JSON", json.dumps({"foo": 1}), json.dumps({"questions": "x"})])
def test_parse_page_rejects_bad_output(bad):
    with pytest.raises(ValueError):
        er.parse_page(bad)


def test_merge_pages_numbers_across_pages():
    p1 = er.parse_page(raw([q(stem="第一题"), q(stem="第二题")]))
    p2 = er.parse_page(raw([q(stem="第三题")]))
    qs = er.merge_pages([p1, p2])
    assert [(x["seq_no"], x["page_no"], x["stem_text"]) for x in qs] == [(1, 1, "第一题"), (2, 1, "第二题"), (3, 2, "第三题")]
    assert "continues_to_next" not in qs[0]


def test_merge_pages_joins_paired_cross_page_question():
    p1 = er.parse_page(raw([q(stem="如图，在△ABC 中，", student_answer="", continues_to_next=True, confidence=0.9)]))
    p2 = er.parse_page(raw([q(stem="求证：AB=AC", student_answer="证明略", continues_from_prev=True, has_figure=True, confidence=0.6),
                            q(stem="下一题")]))
    qs = er.merge_pages([p1, p2])
    assert len(qs) == 2
    assert qs[0]["stem_text"] == "如图，在△ABC 中，\n求证：AB=AC"
    assert qs[0]["page_no"] == 1 and qs[0]["student_answer"] == "证明略" and qs[0]["is_blank"] is False
    assert qs[0]["has_figure"] is True and qs[0]["recog_confidence"] == 0.6 and qs[0]["needs_check"] is True
    assert qs[1]["seq_no"] == 2 and qs[1]["page_no"] == 2


def test_merge_pages_keeps_unpaired_continuations_separate():
    p1 = er.parse_page(raw([q(stem="上页最后一题")]))                              # 没有 continues_to_next
    p2 = er.parse_page(raw([q(stem="本页第一题的后半截", continues_from_prev=True)]))
    assert len(er.merge_pages([p1, p2])) == 2


def test_cap_questions():
    items = [{"seq_no": i} for i in range(1, 6)]
    kept, truncated = er.cap_questions(items, 3)
    assert len(kept) == 3 and truncated is True
    kept, truncated = er.cap_questions(items, 5)
    assert len(kept) == 5 and truncated is False


def test_system_prompt_explains_cross_page_options():
    """真实试卷：上一页最后一题的选项被排到下一页顶部，模型曾把它当成「题干未显示」的新题。提示词必须讲清楚这种情况"""
    system = er.build_messages("数学", "八年级", 2, 7, "data:image/jpeg;base64,xx")[0]["content"]
    assert "最顶部" in system and "continues_from_prev" in system and "continues_to_next" in system
    assert "不要编造" in system and "题干未显示" in system
