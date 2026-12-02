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


# ── 页码 / 题号：识别后据此判别页序、整理题目顺序 ──
def raw_page(questions, **top):
    return json.dumps({"questions": questions, "page_note": "", **top}, ensure_ascii=False)


def test_parse_page_reads_printed_page_number_and_total():
    page = er.parse_page(raw_page([q()], page_number=2, page_total=8))
    assert (page["page_number"], page["page_total"]) == (2, 8)
    assert er.parse_page(raw_page([q()], page_number="第 3 页", page_total="共 8 页"))["page_number"] == 3      # 模型写成文字也认
    page = er.parse_page(raw_page([q()]))
    assert (page["page_number"], page["page_total"]) == (None, None)                                       # 没印页码
    for bad in (0, -1, 1000, True, "无", None, 2.5):
        assert er.parse_page(raw_page([q()], page_number=bad))["page_number"] is None


def test_parse_page_keeps_the_papers_own_question_number():
    items = [q(no="3"), q(no="第5题", stem="b"), q(no="", stem="c"), q(no="三", stem="d"), q(no=12, stem="e")]
    assert [x["paper_no"] for x in er.parse_page(raw_page(items))["questions"]] == ["3", "5", None, None, "12"]


def test_merge_pages_keeps_paper_no_of_the_first_part():
    p1 = er.parse_page(raw_page([q(no="7", stem="如图，", student_answer="", continues_to_next=True)]))
    p2 = er.parse_page(raw_page([q(no="", stem="求证", continues_from_prev=True)]))
    assert er.merge_pages([p1, p2])[0]["paper_no"] == "7"


def test_system_prompt_asks_for_printed_page_number_and_question_number():
    system = er.build_messages("数学", "八年级", 1, 7, "data:image/jpeg;base64,xx")[0]["content"]
    assert "page_number" in system and "page_total" in system and "印着的页码" in system


def pg(i, printed=None, first=None):
    return {"id": i, "printed_no": printed, "first_q_no": first}


def test_order_pages_by_printed_page_number():
    scrambled = [pg("a", 3), pg("b", 1), pg("c", 2)]                         # 上传顺序：印着第 3、1、2 页
    assert er.order_pages(scrambled) == ["b", "c", "a"]
    assert er.order_pages([pg("a", 1), pg("b", 2)]) == ["a", "b"]            # 本来就对的不动


def test_order_pages_falls_back_to_first_question_number():
    pages = [pg("a", first=13), pg("b", first=1), pg("c", first=7)]          # 没印页码，用各页第一道题的题号
    assert er.order_pages(pages) == ["b", "c", "a"]


def test_order_pages_pages_without_info_keep_their_slot():
    # 第 2 张识别失败（没有任何信息）：它留在原位，其余页在剩下的位置上按页码排
    assert er.order_pages([pg("a", 3), pg("x"), pg("c", 1)]) == ["c", "x", "a"]


def test_order_pages_untrustworthy_info_means_no_change():
    assert er.order_pages([pg("a", 2), pg("b", 2), pg("c", 1)]) == ["a", "b", "c"]         # 页码重复：不可信
    assert er.order_pages([pg("a", 5), pg("b")]) == ["a", "b"]                               # 只有一页有信息：没法比
    assert er.order_pages([]) == []
    # 页码重复时退而求其次用题号
    assert er.order_pages([pg("a", 2, first=9), pg("b", 2, first=1)]) == ["b", "a"]


def sq(sec, no, stem=None):
    return {"section_title": sec, "paper_no": no, "stem_text": stem or f"{sec}-{no}"}


def test_arrange_carries_section_titles_forward():
    qs = [sq("一、选择题", "1"), sq(None, "2"), sq(None, "3"), sq("二、填空题", "4"), sq(None, "5")]
    out = er.arrange_questions(qs)
    assert [q["section_title"] for q in out] == ["一、选择题"] * 3 + ["二、填空题"] * 2


def test_arrange_sorts_by_section_then_question_number_when_numbering_is_complete():
    scrambled = [sq("二、填空题", "9"), sq("一、选择题", "2"), sq("一、选择题", "1"), sq("二、填空题", "8"), sq("三、解答题", "10")]
    assert [(q["section_title"][:1], q["paper_no"]) for q in er.arrange_questions(scrambled)] == [("一", "1"), ("一", "2"), ("二", "8"), ("二", "9"), ("三", "10")]


def test_arrange_handles_numbering_that_restarts_in_each_section():
    qs = [sq("二、填空题", "2"), sq("二、填空题", "1"), sq("一、选择题", "2"), sq("一、选择题", "1")]
    assert [(q["section_title"][:1], q["paper_no"]) for q in er.arrange_questions(qs)] == [("一", "1"), ("一", "2"), ("二", "1"), ("二", "2")]


def test_arrange_keeps_reading_order_when_numbers_are_unreliable():
    dup = [sq("一、选择题", "2"), sq("一、选择题", "2"), sq("一、选择题", "1")]               # 题号重复
    assert [q["paper_no"] for q in er.arrange_questions(dup)] == ["2", "2", "1"]
    missing = [sq("一、选择题", "3"), sq("一、选择题", None), sq("一、选择题", "1")]            # 有题没题号
    assert [q["paper_no"] for q in er.arrange_questions(missing)] == ["3", None, "1"]
    no_sec = [sq(None, "3"), sq(None, "1")]                                                   # 整卷没有大题标题
    assert [q["paper_no"] for q in er.arrange_questions(no_sec)] == ["3", "1"]
    assert er.arrange_questions([]) == []


def test_arrange_does_not_mutate_the_input():
    qs = [sq("一、选择题", "1"), sq(None, "2")]
    er.arrange_questions(qs)
    assert qs[1]["section_title"] is None


@pytest.mark.parametrize("title,rank", [("一、选择题", 1), ("二、填空题（每题 2 分）", 2), ("十、综合", 10), ("十二、附加题", 12), ("二十、x", 20),
                                         ("3．解答题", 3), ("三、解答题", 3), ("选择题", None), ("", None), (None, None)])
def test_section_rank(title, rank):
    assert er.section_rank(title) == rank
