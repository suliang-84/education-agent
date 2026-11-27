"""错题本学习者端：学生只能操作本人、家长只能操作已绑定的子女（纯函数）"""
import pytest

from app.services import wrong_access as wp


def test_student_defaults_to_self():
    assert wp.resolve_student("STUDENT", 7, None, set()) == 7
    assert wp.resolve_student("STUDENT", 7, 7, set()) == 7


def test_student_cannot_pass_other_student():
    with pytest.raises(PermissionError):
        wp.resolve_student("STUDENT", 7, 8, {8})


def test_parent_must_choose_a_child():
    with pytest.raises(ValueError):
        wp.resolve_student("PARENT", 3, None, {7, 8})


def test_parent_can_act_for_bound_child_only():
    assert wp.resolve_student("PARENT", 3, 8, {7, 8}) == 8
    with pytest.raises(PermissionError):
        wp.resolve_student("PARENT", 3, 9, {7, 8})


def test_unknown_role_is_rejected():
    with pytest.raises(PermissionError):
        wp.resolve_student("ADMIN", 1, 7, {7})


def test_role_from_user_type():
    assert wp.account_role("STUDENT") == "STUDENT"
    assert wp.account_role("PARENT") == "PARENT"
    with pytest.raises(PermissionError):
        wp.account_role("ADMIN")


def test_mastery_text_and_power_tip():
    from app.services.wrong_book_query import mastery_text, power_tip
    assert "已经掌握" in mastery_text(0.85, 0.8, 3, "aha_achieved")
    assert "72%" in mastery_text(0.72, 0.8, 2, "unreview") and "1 次" in mastery_text(0.72, 0.8, 2, "unreview")
    assert "3 次" in mastery_text(0.2, 0.8, 1, "unreview")
    assert power_tip("CONSTRUCT") == "这题主要练「建构力」"
    assert power_tip(None) is None and "弱" not in (power_tip("INSIGHT") or "")
