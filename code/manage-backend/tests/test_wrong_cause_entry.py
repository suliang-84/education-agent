"""错因选择规则（纯函数）：必填 / 下拉 / 手写 / 不确定，以及手写归并结果的解析"""
import pytest

from app.services import wrong_cause_entry as ce

CODES = {"misread", "model", "careless"}


def test_pick_needs_a_known_code():
    assert ce.resolve_choice("pick", "model", None, None, CODES) == {"cause": "model", "source": "student", "text": None, "normalize": False}
    with pytest.raises(ValueError, match="请选择错因"):
        ce.resolve_choice("pick", None, None, None, CODES)
    with pytest.raises(ValueError, match="错因不存在"):
        ce.resolve_choice("pick", "nope", None, None, CODES)


def test_cause_is_required():
    for args in [(None, None, None), ("", None, None), ("bogus", None, None)]:
        with pytest.raises(ValueError, match="请选择错因"):
            ce.resolve_choice(*args, None, CODES)


def test_old_clients_without_mode_still_work():
    assert ce.resolve_choice(None, "careless", None, None, CODES)["cause"] == "careless"


def test_custom_keeps_the_original_words_and_asks_for_normalizing():
    r = ce.resolve_choice("custom", None, "  公式记混了  ", None, CODES)
    assert r == {"cause": None, "source": "student", "text": "公式记混了", "normalize": True}


@pytest.mark.parametrize("t", [None, "", " 字 ", "字" * 101])
def test_custom_text_length_is_checked(t):
    with pytest.raises(ValueError):
        ce.resolve_choice("custom", None, t, None, CODES)


def test_unsure_counts_as_filled_and_uses_the_ai_suggestion_when_there_is_one():
    assert ce.resolve_choice("unsure", None, None, "misread", CODES) == {"cause": "misread", "source": "ai", "text": None, "normalize": False}
    assert ce.resolve_choice("unsure", None, None, None, CODES)["cause"] is None
    assert ce.resolve_choice("unsure", None, None, "not-in-dict", CODES)["cause"] is None   # 建议不在字典里就不用


def test_parse_normalized():
    assert ce.parse_normalized('{"cause": "model", "confidence": 0.8}', CODES) == "model"
    assert ce.parse_normalized('```json\n{"cause": "model", "confidence": 0.9}\n```', CODES) == "model"
    assert ce.parse_normalized('{"cause": "model", "confidence": 0.3}', CODES) is None        # 把握不足
    assert ce.parse_normalized('{"cause": null, "confidence": 0.9}', CODES) is None           # 都不接近
    assert ce.parse_normalized('{"cause": "x", "confidence": 0.9}', CODES) is None            # 不在字典
    assert ce.parse_normalized("not json", CODES) is None


def test_normalize_messages_list_the_causes_and_reject_empty_text():
    msgs = ce.build_normalize_messages("公式记混了", [("model", "不会建模", "概念不清")])
    assert "model（不会建模）：概念不清" in msgs[0]["content"] and msgs[1]["content"] == "公式记混了"
    with pytest.raises(ValueError):
        ce.build_normalize_messages("  ", [])
