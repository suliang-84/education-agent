"""试卷批改：判分的解析、约束与汇总（纯函数）"""
import json

import pytest

from app.services import exam_grading as eg

KPS = [(163, "相似三角形"), (164, "一元二次方程")]


def mq(seq_no, qtype="SINGLE_CHOICE", stem="题干", answer="B", **kw):
    return {"seq_no": seq_no, "question_type": qtype, "stem_text": stem, "student_answer": answer,
            "is_blank": False, "has_figure": False, **kw}


def raw(*results):
    return json.dumps({"results": list(results)}, ensure_ascii=False)


def res(seq_no, result="wrong", confidence=0.9, **kw):
    base = {"seq_no": seq_no, "reference_answer": "C", "analysis": "解析", "result": result,
            "wrong_reason": "对应边弄反", "knowledge_points": ["相似三角形"], "confidence": confidence}
    base.update(kw)
    return base


def test_presettle_blank_and_figure_skip_the_model():
    assert eg.presettle(mq(1, is_blank=True, answer=None))["result"] == "blank"
    fig = eg.presettle(mq(2, has_figure=True))
    assert fig["result"] == "unjudged" and fig["wrong_reason"] == eg.FIGURE_NOTE
    assert eg.presettle(mq(3)) is None
    assert eg.presettle(mq(4, is_blank=True, has_figure=True))["result"] == "blank"     # 未作答优先


def test_batches_split_by_size():
    qs = [mq(i) for i in range(1, 20)]
    parts = eg.batches(qs)
    assert [len(p) for p in parts] == [8, 8, 3]
    assert eg.batches([]) == []


def test_build_messages_is_text_only_and_carries_questions():
    msgs = eg.build_messages("数学", "八年级", [mq(1, answer="B"), mq(2, answer=None)], KPS)
    assert isinstance(msgs[1]["content"], str)                       # 纯文本，没有图片
    payload = json.loads(msgs[1]["content"])
    assert [p["seq_no"] for p in payload] == [1, 2] and payload[1]["student_answer"] == ""
    assert "相似三角形" in msgs[0]["content"]
    with pytest.raises(ValueError):
        eg.build_messages("数学", "八年级", [], KPS)


def test_parse_batch_happy_path_maps_knowledge_points():
    out = eg.parse_batch(raw(res(1, "wrong", knowledge_points=["相似三角形", "不存在的点", 164])), [mq(1)], KPS)
    r = out[1]
    assert r["result"] == "wrong" and r["ai_result"] == "wrong" and r["result_source"] == "ai"
    assert r["reference_answer"] == "C" and r["wrong_reason"] == "对应边弄反"
    assert r["knowledge_point_ids"] == [163, 164] and r["unmapped_kps"] == ["不存在的点"]
    assert r["judge_confidence"] == 0.9


def test_parse_batch_correct_has_no_wrong_reason():
    assert eg.parse_batch(raw(res(1, "correct")), [mq(1)], KPS)[1]["wrong_reason"] is None


def test_parse_batch_objective_never_partial_but_application_can():
    out = eg.parse_batch(raw(res(1, "partial"), res(2, "partial")), [mq(1, "FILL_BLANK"), mq(2, "APPLICATION")], KPS)
    assert out[1]["result"] == "wrong" and out[2]["result"] == "partial"


def test_parse_batch_unknown_result_and_blank_from_model_become_unjudged():
    out = eg.parse_batch(raw(res(1, "great"), res(2, "blank")), [mq(1), mq(2)], KPS)
    assert out[1]["result"] == "unjudged" and out[2]["result"] == "unjudged"      # blank 只能由程序判


def test_parse_batch_low_confidence_becomes_unjudged_and_keeps_original_in_reason():
    r = eg.parse_batch(raw(res(1, "wrong", confidence=0.4)), [mq(1)], KPS, attention_threshold=0.7)[1]
    assert r["result"] == "unjudged" and r["ai_result"] == "unjudged"
    assert "AI 原判：错误" in r["wrong_reason"] and "对应边弄反" in r["wrong_reason"]
    # 本来就是 unjudged 的低把握题，不叠加括号
    r2 = eg.parse_batch(raw(res(1, "unjudged", confidence=0.3, wrong_reason="")), [mq(1)], KPS)[1]
    assert r2["result"] == "unjudged" and r2["wrong_reason"] is None


def test_parse_batch_missing_and_extra_seq_no():
    out = eg.parse_batch(raw(res(1, "correct"), res(99, "wrong")), [mq(1), mq(2)], KPS)
    assert set(out) == {1, 2}
    assert out[2]["result"] == "unjudged" and "没有给出" in out[2]["wrong_reason"]


def test_parse_batch_converts_latex_to_plain():
    r = eg.parse_batch(raw(res(1, "wrong", reference_answer="$x\\le 2$", analysis="由 $\\frac{1}{2}$ 得")), [mq(1)], KPS)[1]
    assert r["reference_answer"] == "x≤2" and r["analysis"] == "由 1/2 得"


@pytest.mark.parametrize("bad", ["不是 JSON", json.dumps({"foo": 1}), json.dumps({"results": {}})])
def test_parse_batch_rejects_bad_output(bad):
    with pytest.raises(ValueError):
        eg.parse_batch(bad, [mq(1)], KPS)


def test_failed_batch_result_is_unjudged():
    r = eg.failed_batch_result()
    assert r["result"] == "unjudged" and r["wrong_reason"] == eg.FAILED_NOTE


def test_summarize_accuracy_formula():
    s = eg.summarize(["correct"] * 6 + ["partial", "wrong", "blank", "unjudged"])
    assert s["question_count"] == 10 and s["unjudged_count"] == 1
    assert s["accuracy"] == round((6 + 0.5) / 9, 3)                  # 分母去掉无法判定
    assert eg.summarize(["unjudged", "unjudged"])["accuracy"] is None
    assert eg.summarize([])["accuracy"] is None


def test_wrong_book_eligibility():
    assert [eg.is_wrong_book_eligible(r) for r in ("correct", "wrong", "partial", "blank", "unjudged", None)] == \
        [False, True, True, True, False, False]


# ── 带图判题（后台开关 figure_grading）：含图题连同页图一起交给视觉模型 ──
def test_presettle_figure_questions_depend_on_the_switch():
    fig = mq(2, has_figure=True)
    assert eg.presettle(fig)["result"] == "unjudged"                              # 默认（开关关闭）：含图题无法判定，学生自评
    assert eg.presettle(fig, figure_grading=False)["result"] == "unjudged"
    assert eg.presettle(fig, figure_grading=True) is None                         # 开关打开：要送模型（带页图）
    assert eg.presettle(mq(1, is_blank=True, has_figure=True), figure_grading=True)["result"] == "blank"     # 未作答仍然优先，不调用模型
    assert eg.presettle(mq(3), figure_grading=True) is None


def test_build_figure_messages_attaches_the_page_image():
    msgs = eg.build_figure_messages("数学", "八年级", [mq(5, has_figure=True), mq(6, has_figure=True)], KPS, "data:image/jpeg;base64,AAAA")
    assert "试卷页面图片" in msgs[0]["content"] and "unjudged" in msgs[0]["content"]       # 让模型结合图形判，看不清就 unjudged
    content = msgs[1]["content"]
    assert content[0] == {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAAA"}}
    payload = json.loads(content[1]["text"])
    assert [p["seq_no"] for p in payload] == [5, 6]
    with pytest.raises(ValueError):
        eg.build_figure_messages("数学", "八年级", [], KPS, "data:image/jpeg;base64,AAAA")


@pytest.mark.parametrize("stem,expected", [
    ("画图题：（1）请画出△ABC关于直线x=-1对称的△A′B′C′", True),
    ("在射线AN上求作点C，使∠ACB=2∠A", True),
    ("（1）依题意补全图形；（2）用等式表示线段之间的数量关系", True),
    ("作出△ABC的高 AD", True),
    ("如图，在△ABC中，根据尺规作图痕迹，下列说法不一定正确的是（ ）", False),       # 读尺规作图的痕迹不是让学生画图
    ("如图，在△ABC 中，AB=AC，∠C=70°，则∠CAD 等于（ ）", False),
    ("计算：(-3)×2+8÷(-4)", False),
])
def test_is_drawing_question(stem, expected):
    assert eg.is_drawing_question(stem) is expected


def test_drawing_guard_never_lets_ai_say_correct_for_a_figure_the_student_drew():
    """模型看不到学生画的图，却会给「对（把握 0.9）」（真实卷子第 23、24 题）。画图 / 作图题判「对」一律降为无法判定"""
    draw = mq(23, "APPLICATION", stem="画图题：请画出△ABC关于直线x=-1对称的△A′B′C′", answer="已画出", has_figure=True)
    out = eg.parse_batch(raw(res(23, "correct", wrong_reason="")), [draw], KPS)[23]
    assert out["result"] == "unjudged" and "画的图" in out["wrong_reason"]
    assert out["reference_answer"] == "C" and out["analysis"] == "解析"            # 参考答案和解析保留，学生可以对照自评
    # 模型根据文字部分发现了错误：错 / 部分对是真问题，保留
    assert eg.parse_batch(raw(res(23, "wrong")), [draw], KPS)[23]["result"] == "wrong"
    assert eg.parse_batch(raw(res(23, "partial")), [draw], KPS)[23]["result"] == "partial"
    # 普通含图题（读图解题）判对照常保留
    plain = mq(6, "SINGLE_CHOICE", stem="如图，在△ABC中，AB=AC，则∠CAD等于（ ）", has_figure=True)
    assert eg.parse_batch(raw(res(6, "correct", wrong_reason="")), [plain], KPS)[6]["result"] == "correct"
