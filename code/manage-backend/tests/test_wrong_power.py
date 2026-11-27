"""错题本 P1：错因 → 五力归因、五力错题分布、测试 vs 错题对照（纯函数）"""
import pytest

from app.services import wrong_power as wp

CAUSES = {c["code"]: c["power"] for c in wp.DEFAULT_CAUSES}


def test_default_causes_cover_the_five_powers_and_careless():
    powers = {c["power"] for c in wp.DEFAULT_CAUSES}
    assert powers == {"INSIGHT", "CONSTRUCT", "DEDUCE", "ADAPT", "MIGRATE", None}
    assert CAUSES["careless"] is None                       # 粗心不归因五力


def test_cause_decides_the_power_over_the_question_tag():
    assert wp.power_of("misread", "DEDUCE", CAUSES) == "INSIGHT"


def test_careless_is_not_an_ability_loss_even_if_question_has_a_power():
    assert wp.power_of("careless", "DEDUCE", CAUSES) is None


def test_without_cause_fall_back_to_question_power():
    assert wp.power_of(None, "ADAPT", CAUSES) == "ADAPT"
    assert wp.power_of(None, "UNKNOWN", CAUSES) is None      # 题目没有有效五力
    assert wp.power_of(None, None, CAUSES) is None


def test_unknown_cause_code_falls_back_to_question_power():
    assert wp.power_of("deleted_code", "MIGRATE", CAUSES) == "MIGRATE"


def test_distribution_counts_and_excludes_non_ability():
    d = wp.distribution(["INSIGHT", "INSIGHT", "DEDUCE", None, "CONSTRUCT"])
    assert d["total"] == 4 and d["non_ability"] == 1
    assert d["counts"]["INSIGHT"] == 2 and d["counts"]["ADAPT"] == 0
    assert d["pct"]["INSIGHT"] == pytest.approx(50.0)
    assert sum(d["pct"].values()) == pytest.approx(100.0)


def test_distribution_empty_has_zero_percentages():
    d = wp.distribution([])
    assert d["total"] == 0 and all(v == 0 for v in d["pct"].values())


def test_compare_flags_strong_on_test_but_weak_in_practice():
    dist = wp.distribution(["DEDUCE"] * 6 + ["INSIGHT"] * 2)
    test = {"INSIGHT": 70, "CONSTRUCT": 70, "DEDUCE": 78, "ADAPT": 70, "MIGRATE": 70}
    out = wp.compare_with_test(dist, test, min_total=5)
    assert out["DEDUCE"]["flag"] == "test_strong_real_weak"


def test_compare_flags_weak_confirmed():
    dist = wp.distribution(["CONSTRUCT"] * 5 + ["INSIGHT"] * 3)
    test = {"INSIGHT": 80, "CONSTRUCT": 50, "DEDUCE": 80, "ADAPT": 80, "MIGRATE": 80}
    out = wp.compare_with_test(dist, test, min_total=5)
    assert out["CONSTRUCT"]["flag"] == "weak_confirmed"
    assert out["INSIGHT"]["flag"] is None


def test_compare_needs_enough_samples_and_a_profile():
    dist = wp.distribution(["DEDUCE"] * 3)
    test = {"INSIGHT": 70, "CONSTRUCT": 70, "DEDUCE": 78, "ADAPT": 70, "MIGRATE": 70}
    assert all(v["flag"] is None for v in wp.compare_with_test(dist, test, min_total=5).values())
    big = wp.distribution(["DEDUCE"] * 9)
    assert all(v["flag"] is None for v in wp.compare_with_test(big, None, min_total=5).values())   # 没做五力测试
