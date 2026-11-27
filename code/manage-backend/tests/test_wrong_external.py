"""错题本 P2：外部错题确认队列里的修改校验、图片校验（纯函数）"""
import pytest

from app.services import wrong_external as we

CAUSES = {"misread", "careless"}
KPS = {159, 163}


def test_clean_item_patch_keeps_known_fields_and_trims():
    out = we.clean_item_patch({"stem": "  3x+6=21，求 x  ", "question_type": "FILL_BLANK", "difficulty": "basic", "foo": 1}, KPS, CAUSES)
    assert out == {"stem": "3x+6=21，求 x", "question_type": "FILL_BLANK", "difficulty": "basic"}


def test_stem_cannot_be_blank():
    with pytest.raises(ValueError):
        we.clean_item_patch({"stem": "  "}, KPS, CAUSES)


@pytest.mark.parametrize("patch", [{"question_type": "ESSAY"}, {"difficulty": "hard"}, {"primary_power": "MAGIC"}, {"error_cause": "nope"},
                                   {"knowledge_point_ids": [159, 999]}, {"knowledge_point_ids": "159"}, {"knowledge_point_ids": [True]}])
def test_invalid_values_are_rejected(patch):
    with pytest.raises(ValueError):
        we.clean_item_patch(patch, KPS, CAUSES)


def test_empty_optional_values_clear_the_field():
    out = we.clean_item_patch({"question_type": None, "error_cause": None, "primary_power": None, "answer_text": " ", "knowledge_point_ids": []}, KPS, CAUSES)
    assert out == {"question_type": None, "error_cause": None, "primary_power": None, "answer_text": None, "knowledge_point_ids": []}


def test_knowledge_points_are_deduped_and_limited_to_5():
    assert we.clean_item_patch({"knowledge_point_ids": [159, 159, 163]}, KPS, CAUSES) == {"knowledge_point_ids": [159, 163]}
    many = set(range(1, 20))
    with pytest.raises(ValueError):
        we.clean_item_patch({"knowledge_point_ids": list(range(1, 7))}, many, CAUSES)


def test_text_fields_have_length_limits():
    with pytest.raises(ValueError):
        we.clean_item_patch({"stem": "字" * 5001}, KPS, CAUSES)
    with pytest.raises(ValueError):
        we.clean_item_patch({"source_note": "字" * 101}, KPS, CAUSES)


def test_image_check_accepts_only_known_types_and_size():
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 10
    assert we.check_image(png) == "png"
    assert we.check_image(b"\xff\xd8\xff" + b"0" * 10) == "jpg"
    with pytest.raises(ValueError):
        we.check_image(b"GIF89a" + b"0" * 10)
    with pytest.raises(ValueError):
        we.check_image(png + b"0" * (6 * 1024 * 1024))


def test_confirm_needs_a_stem_and_the_right_status():
    ok = {"status": "to_confirm", "stem_text": "题干"}
    we.check_confirmable(ok)
    with pytest.raises(ValueError):
        we.check_confirmable({"status": "parsing", "stem_text": "题干"})
    with pytest.raises(ValueError):
        we.check_confirmable({"status": "confirmed", "stem_text": "题干"})
    with pytest.raises(ValueError):
        we.check_confirmable({"status": "to_confirm", "stem_text": "  "})
    we.check_confirmable({"status": "failed", "stem_text": "手动补的题干"})          # 识别失败的题，人工补了题干也能入本


def test_student_typed_answer_is_kept_over_recognized_one():
    assert we.merge_student_answer("我算成 x=5", "x=7") == "我算成 x=5"
    assert we.merge_student_answer(None, "x=7") == "x=7"
    assert we.merge_student_answer("  ", "x=7") == "x=7"
    assert we.merge_student_answer(None, None) is None


def test_power_view_prefers_request_then_strongest():
    assert we.pick_power_view("DEDUCE", "INSIGHT") == "DEDUCE"
    assert we.pick_power_view(None, "INSIGHT") == "INSIGHT"
    assert we.pick_power_view("MAGIC", "INSIGHT") == "INSIGHT"
    assert we.pick_power_view(None, "weird") is None


def test_note_and_answer_limits():
    assert we.clean_entry_text("  abc ", "我的错误解答", 20) == "abc"
    assert we.clean_entry_text("  ", "我的错误解答", 20) is None
    with pytest.raises(ValueError):
        we.clean_entry_text("字" * 21, "我卡在哪", 20)
