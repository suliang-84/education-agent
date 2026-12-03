"""试卷批改配置：默认值、合并、校验（纯函数）"""
import pytest

from app.services import exam_grading_config as cfg


def test_merge_uses_defaults_and_ignores_unknown_keys():
    assert cfg.merge(None) == cfg.DEFAULTS
    out = cfg.merge({"max_pages": 4, "bogus": 1})
    assert out["max_pages"] == 4 and "bogus" not in out
    assert out["daily_upload_limit"] == 5


def test_defaults_are_valid():
    cfg.validate(cfg.merge(None))


@pytest.mark.parametrize("patch", [
    {"enabled": "yes"},
    {"max_pages": 0}, {"max_pages": 21}, {"max_pages": True},
    {"max_image_mb": 0}, {"max_questions": 9}, {"max_questions": 201},
    {"daily_upload_limit": 0}, {"daily_upload_limit": 51},
    {"rejudge_limit": -1}, {"rejudge_limit": 11},
    {"attention_threshold": 0.49}, {"attention_threshold": 0.96}, {"attention_threshold": True},
    {"recognize_thinking": "yes"}, {"recognize_thinking": 1}, {"recognize_thinking": None},
    {"figure_grading": "yes"}, {"figure_grading": 0}, {"figure_grading": None},
    {"figure_redraw": "yes"}, {"figure_redraw": 0}, {"figure_redraw": None},
])
def test_validate_rejects_out_of_range(patch):
    with pytest.raises(ValueError):
        cfg.validate({**cfg.DEFAULTS, **patch})


def test_validate_accepts_boundaries():
    cfg.validate({**cfg.DEFAULTS, "max_pages": 1, "rejudge_limit": 0, "attention_threshold": 0.5})
    cfg.validate({**cfg.DEFAULTS, "max_pages": 20, "rejudge_limit": 10, "attention_threshold": 0.95})


def test_recognize_thinking_defaults_to_on_and_maps_to_model_params():
    assert cfg.DEFAULTS["recognize_thinking"] is True
    assert cfg.recognize_extra({"recognize_thinking": True}) is None                                  # 默认：不传参数，沿用模型默认行为
    assert cfg.recognize_extra({"recognize_thinking": False}) == {"thinking": {"type": "disabled"}}   # 关闭长思考：识别更快更省
    assert cfg.recognize_extra({}) is None                                                            # 缺字段按默认（开）


def test_figure_grading_defaults_to_on():
    assert cfg.DEFAULTS["figure_grading"] is True
    assert cfg.merge({"figure_grading": False})["figure_grading"] is False


def test_figure_redraw_defaults_to_on():
    assert cfg.DEFAULTS["figure_redraw"] is True
    assert cfg.merge({"figure_redraw": False})["figure_redraw"] is False
