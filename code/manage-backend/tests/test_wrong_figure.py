"""错题题图：识别结果里的 has_figure、接口返回的题图字段（纯函数）"""
import json

from app.services import wrong_figure, wrong_recognition


def _parse(**extra):
    raw = json.dumps({"stem": "如图，求 x", "question_type": "APPLICATION", "knowledge_points": [], "confidence": 0.9, **extra}, ensure_ascii=False)
    return wrong_recognition.parse_result(raw, [], set())


def test_recognition_reads_has_figure_strictly():
    assert _parse(has_figure=True)["has_figure"] is True
    assert _parse(has_figure=False)["has_figure"] is False
    assert _parse()["has_figure"] is False
    assert _parse(has_figure="true")["has_figure"] is False        # 只认布尔 true，字符串不算


def test_prompts_ask_for_has_figure():
    for lean in (False, True):
        m = wrong_recognition.build_messages("数学", "八年级", [], [], "题", None, lean=lean)
        assert "has_figure" in m[0]["content"]


def test_figure_view_hides_url_unless_ok():
    assert wrong_figure.figure_view("none", None, False) is None
    assert wrong_figure.figure_view("pending", None, True) == {"status": "pending", "url": None}
    assert wrong_figure.figure_view("failed", "exam_grading/" + "a" * 32 + ".png", True) == {"status": "failed", "url": None}
    ok = wrong_figure.figure_view("ok", "exam_grading/" + "a" * 32 + ".png", True)
    assert ok["status"] == "ok" and ok["url"].startswith("/api/v1/files/")


def test_subquestions_each_start_a_new_line():
    from app.services.question_no import break_subquestions as b
    assert b("已知函数f(x)=x²。（1）求f(1)的值；（2）若f(a)=4，求a。") == "已知函数f(x)=x²。\n（1）求f(1)的值；\n（2）若f(a)=4，求a。"
    assert b("下列说法正确的是：①a>b；②b>c。") == "下列说法正确的是：\n①a>b；\n②b>c。"
    assert b("求值。（1）只有一问") == "求值。（1）只有一问"          # 只有一个序号：可能是引用，不动
    assert b("由（1）得（2）成立") == "由（1）得（2）成立"            # 序号前是汉字：是正文引用，不是小问
    assert b("A．①② B．①③") == "A．①② B．①③"                      # 选项里的带圈数字不动
    assert _parse(stem="如图。（1）求证；（2）求值")["stem"] == "如图。\n（1）求证；\n（2）求值"
