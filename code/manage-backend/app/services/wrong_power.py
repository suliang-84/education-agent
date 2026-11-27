"""错题本：错因 → 五力归因、五力错题分布、测试 vs 错题对照（纯函数）

归因原则（07 §17.3）：区分「能力问题」和「粗心问题」。粗心（power 为 None）不计入五力分布，只计入 non_ability；
一道错题的五力 = 错因对应的力；没有错因时退回题目自己的主要考查力（primary_power）；都没有就不归因。
"""
POWERS = ("INSIGHT", "CONSTRUCT", "DEDUCE", "ADAPT", "MIGRATE")
POWER_LABELS = {"INSIGHT": "洞察力", "CONSTRUCT": "建构力", "DEDUCE": "推演力", "ADAPT": "调适力", "MIGRATE": "迁移力"}

# 默认错因字典（超管可在「错因字典」改；依据 docs/2.需求调研/02_五力AI教学策略 §3 各力薄弱的典型表现）
DEFAULT_CAUSES: list[dict] = [
    {"code": "misread", "label": "审题遗漏", "power": "INSIGHT", "desc": "没读懂条件里数量关系的实际含义（如把「多出」读成相加）"},
    {"code": "model", "label": "不会建模", "power": "CONSTRUCT", "desc": "看懂了题，但不知道怎么列式 / 搭关系；概念不清"},
    {"code": "reasoning", "label": "推导断裂", "power": "DEDUCE", "desc": "关系对了，但推导链在某一步断裂、符号或步骤出错"},
    {"code": "verify", "label": "不验证不调整", "power": "ADAPT", "desc": "算完不回头验证，或发现结果不合理却不会调整策略"},
    {"code": "transfer", "label": "换情境不会", "power": "MIGRATE", "desc": "做过的原题会，换个情境 / 设问就不会"},
    {"code": "careless", "label": "计算粗心", "power": None, "desc": "抄错数、算错数等粗心失分，不算能力问题"},
]

# 测试 vs 错题对照的阈值
TEST_STRONG = 65        # 测试得分 ≥ 此值视为「测试强」（与五力弱力判定线 65 分一致）
SHARE_HIGH = 30.0       # 错题占比 ≥ 此值（百分点）视为「集中」


def power_of(error_cause: str | None, question_power: str | None, cause_powers: dict[str, str | None]) -> str | None:
    """一道错题归因到哪一力；None = 不归因（粗心 / 无法判断）"""
    if error_cause and error_cause in cause_powers:
        return cause_powers[error_cause]
    return question_power if question_power in POWERS else None


def distribution(powers: list[str | None]) -> dict:
    """五力错题分布。powers 每项是一道错题归因到的力（None = 非能力失分）。pct 的分母是有归因的题数"""
    counts = {p: 0 for p in POWERS}
    non_ability = 0
    for p in powers:
        if p in counts:
            counts[p] += 1
        else:
            non_ability += 1
    total = sum(counts.values())
    pct = {p: (round(counts[p] * 100 / total, 1) if total else 0.0) for p in POWERS}
    return {"counts": counts, "pct": pct, "total": total, "non_ability": non_ability}


def compare_with_test(dist: dict, test_scores: dict[str, float] | None, min_total: int = 5) -> dict:
    """测试得分与错题分布并排，给出标记：
    test_strong_real_weak：测试 ≥ 65，但错题最集中的就是这一力（占比 ≥ 30%）→「测试强、实战弱」
    weak_confirmed：测试 < 65，错题也集中在这一力（占比 ≥ 30%）→「弱项被证实」
    样本不足（有归因的错题 < min_total）或没有五力测试时不下结论"""
    out = {}
    top = max(dist["pct"].values()) if dist["total"] else 0
    for p in POWERS:
        score = (test_scores or {}).get(p)
        pct = dist["pct"][p]
        flag = None
        if test_scores and score is not None and dist["total"] >= min_total and pct >= SHARE_HIGH:
            if score >= TEST_STRONG and pct == top:
                flag = "test_strong_real_weak"
            elif score < TEST_STRONG:
                flag = "weak_confirmed"
        out[p] = {"test": score, "count": dist["counts"][p], "pct": pct, "flag": flag}
    return out
