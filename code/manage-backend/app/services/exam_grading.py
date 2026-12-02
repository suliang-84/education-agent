"""试卷批改：判分——构造提示词、解析并约束大模型输出、汇总正确率（纯函数，可单测）。

判分只用文字（校对后的题干和作答），不再传图：省成本，也保证「AI 判的就是学生校对过的那份」。
大模型只给建议，落库前必须经过 parse_batch 约束（见函数注释）；未作答、含图题不送模型，直接定案（presettle）。
"""
import json
import re

from app.services.plain_math import to_plain
from app.services.wrong_recognition import extract_json

RESULTS = ("correct", "wrong", "partial", "blank", "unjudged")
MODEL_RESULTS = ("correct", "wrong", "partial", "unjudged")        # 模型只能给这四种；blank 由程序判
OBJECTIVE_TYPES = ("SINGLE_CHOICE", "MULTIPLE_CHOICE", "TRUE_FALSE", "FILL_BLANK")   # 客观题不给「部分对」
WRONG_BOOK_RESULTS = ("wrong", "partial", "blank")                  # 可入错题本的判定
LABEL = {"correct": "正确", "wrong": "错误", "partial": "部分对", "blank": "未作答", "unjudged": "无法判定"}
BATCH_SIZE = 8
FIGURE_NOTE = "题目含图形，文字无法完整表达，请对照参考答案自评"
FAILED_NOTE = "AI 暂时没判出来，请对照参考答案自评"
DRAWING_NOTE = "这道题要求画图，AI 无法核对你画的图形，请对照参考答案自评"
# 要求学生画 / 作图的题：画出、画图、作出、补全图形、补画、求作。「根据尺规作图痕迹……」是读图，不算
_DRAWING = re.compile(r"画图|画出|作出|补全图形|依题意补全|补画|求作")

FIGURE_SYSTEM_NOTE = """

【这些题目依赖试卷页面上的图形】题干里的「如图」指随附的试卷页面图片。请仔细观察图片中的图形，结合图形来解题并判分；
图片可能有两张：第一张是题目所在的页，第二张是它的下一页。试卷常把图形统一印在题目后面（常见是下一页的顶部），并用「T5」「图5」这样的标注对应题号，请到两张图里找题目对应的图形；
如果图形看不清、或信息不足以判断，result 给 unjudged 并降低 confidence，不要猜。题目里要求学生画图 / 作图的部分，你看不到学生画的内容，不要凭空判对。"""

SYSTEM = """你是一名{grade}{subject}老师，正在批改学生的一份试卷。用户会给你一组题（JSON 数组，每题有 seq_no、type、stem、student_answer），请逐题判分，只输出一个 JSON 对象，不要任何多余文字。
格式：{{"results": [ … ]}}，每题一项，seq_no 与输入一一对应。字段：
- seq_no：题的序号，原样返回
- reference_answer：你自己解出的参考答案（简短）。**必须自己解题，不要因为学生的答案看起来合理就判对**
- analysis：分步解析（简洁，数学符号用普通文字：x²、≤、≥、≠、×、÷、√、π、∠A、35°，分数写成 1/2，不要 LaTeX、不要 $）
- result：只能是 correct（正确）/ wrong（错误）/ partial（部分对）/ unjudged（你没把握或无法判断）之一
- wrong_reason：判错或部分对时，用一两句话说明错在哪、扣分点是什么；判对写 ""
- knowledge_points：这道题考查的知识点，**只能从下面的候选里选**（写名称），最多 3 个：{kps}
- confidence：你对这道题判定是否准确的把握，0 到 1 的小数
判定标准：
- 单选、多选、判断、填空题：学生作答与参考答案完全一致才是 correct，否则 wrong；多选漏选、错选都算 wrong；填空多个空必须全对；这类题不要给 partial。
- 解答题（APPLICATION）：最终答案对且过程合理是 correct；最终答案错但关键步骤对，或过程缺漏但思路对，是 partial；其余 wrong。
看不清、题目条件不全的题，result 给 unjudged，宁可降低 confidence，不要编造。"""


def presettle(q: dict, figure_grading: bool = False) -> dict | None:
    """不需要送模型的题直接定案：未作答 → blank；含图 → unjudged（后台打开「带图判题」时含图题要送模型，返回 None）。需要送模型返回 None"""
    if q.get("is_blank"):
        return _settled("blank", wrong_reason=None)
    if q.get("has_figure") and not figure_grading:
        return _settled("unjudged", wrong_reason=FIGURE_NOTE)
    return None


def is_drawing_question(stem: str | None) -> bool:
    """题目是不是要求学生画图 / 作图（模型看不到学生画的内容，不能判对）"""
    return bool(_DRAWING.search(stem or ""))


def _settled(result: str, *, wrong_reason: str | None, reference_answer: str | None = None, analysis: str | None = None,
             confidence: float | None = None, kp_ids: list | None = None, unmapped: list | None = None) -> dict:
    return {"result": result, "ai_result": result, "result_source": "ai", "wrong_reason": wrong_reason,
            "reference_answer": reference_answer, "analysis": analysis, "judge_confidence": confidence,
            "knowledge_point_ids": kp_ids or [], "unmapped_kps": unmapped or []}


def failed_batch_result() -> dict:
    """某一批模型调用失败（重试后仍失败）时，这批题的定案：无法判定，学生自评"""
    return _settled("unjudged", wrong_reason=FAILED_NOTE)


def batches(questions: list[dict], size: int = BATCH_SIZE) -> list[list[dict]]:
    return [questions[i:i + size] for i in range(0, len(questions), size)]


def build_messages(subject: str, grade: str, batch: list[dict], kps: list[tuple[int, str]]) -> list[dict]:
    if not batch:
        raise ValueError("没有需要判分的题")
    system = SYSTEM.format(subject=subject, grade=grade, kps="、".join(n for _, n in kps) or "（无候选，留空）")
    payload = [{"seq_no": q["seq_no"], "type": q.get("question_type"), "stem": q["stem_text"],
                "student_answer": q.get("student_answer") or ""} for q in batch]
    return [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]


def build_figure_messages(subject: str, grade: str, batch: list[dict], kps: list[tuple[int, str]], image_data_url: str | list[str]) -> list[dict]:
    """带图判题：把试卷页面图片（题目所在页，必要时加上下一页）和这页的含图题一起交给视觉模型（图片先于题目 JSON）"""
    urls = [image_data_url] if isinstance(image_data_url, str) else list(image_data_url)
    msgs = build_messages(subject, grade, batch, kps)
    msgs[0]["content"] += FIGURE_SYSTEM_NOTE
    msgs[1]["content"] = [*({"type": "image_url", "image_url": {"url": u}} for u in urls), {"type": "text", "text": msgs[1]["content"]}]
    return msgs


def _text(v) -> str | None:
    return to_plain(v.strip()) if isinstance(v, str) and v.strip() else None


def parse_batch(raw: str, batch: list[dict], kps: list[tuple[int, str]], attention_threshold: float = 0.7) -> dict[int, dict]:
    """解析并约束一批判分结果 → {seq_no: 定案}。批里的每道题都有结果：
    1. result 只认 correct / wrong / partial / unjudged，其它值一律 unjudged；
    2. 客观题（单选、多选、判断、填空）不允许 partial，按 wrong；
    3. 把握度低于阈值的判定改为 unjudged，原判定写进 wrong_reason 的括号里供学生参考；
    4. 知识点只能从候选集里选，映射不到的放 unmapped_kps；
    5. 参考答案、解析、说明转成普通符号；判对的题不留 wrong_reason；
    6. 模型漏返的题 unjudged，不重复调用；模型多返的 seq_no 忽略；
    7. 要求学生画图 / 作图的题，模型判「对」一律降为无法判定（看不到学生画的内容）。"""
    d = extract_json(raw)
    items = d.get("results")
    if not isinstance(items, list):
        raise ValueError("大模型没有返回 results 列表")
    by_seq = {it["seq_no"]: it for it in items if isinstance(it, dict) and isinstance(it.get("seq_no"), int) and not isinstance(it.get("seq_no"), bool)}
    by_id = {i: i for i, _ in kps}
    by_name = {n: i for i, n in kps}
    out: dict[int, dict] = {}
    for q in batch:
        it = by_seq.get(q["seq_no"])
        if it is None:
            out[q["seq_no"]] = _settled("unjudged", wrong_reason="AI 没有给出这道题的判定，请对照参考答案自评")
            continue
        result = it.get("result") if it.get("result") in MODEL_RESULTS else "unjudged"
        if result == "partial" and q.get("question_type") in OBJECTIVE_TYPES:
            result = "wrong"
        conf = it.get("confidence")
        conf = 0.5 if isinstance(conf, bool) or not isinstance(conf, (int, float)) else min(1.0, max(0.0, float(conf)))
        reason = _text(it.get("wrong_reason"))
        if result in ("correct", "wrong", "partial") and conf < attention_threshold:
            reason = f"{reason or ''}（AI 原判：{LABEL[result]}，但把握不足，请核对）".strip()
            result = "unjudged"
        if result == "correct" and is_drawing_question(q.get("stem_text")):
            result, reason = "unjudged", DRAWING_NOTE           # 画图 / 作图题：看不到学生画的图，不能判对（判错 / 部分对是根据文字部分发现的错误，保留）
        if result == "correct":
            reason = None
        ids: list[int] = []
        unmapped: list = []
        for k in it.get("knowledge_points") or []:
            kid = by_id.get(k) if isinstance(k, int) and not isinstance(k, bool) else by_name.get(str(k).strip())
            if kid is None:
                unmapped.append(k)
            elif kid not in ids:
                ids.append(kid)
        out[q["seq_no"]] = _settled(result, wrong_reason=reason, reference_answer=_text(it.get("reference_answer")),
                                    analysis=_text(it.get("analysis")), confidence=round(conf, 2), kp_ids=ids, unmapped=unmapped)
    return out


def summarize(results: list[str]) -> dict:
    """各判定题数与正确率：(正确 + 0.5 × 部分对) ÷ (总题数 − 无法判定)，分母为 0 时为 None"""
    n = {r: results.count(r) for r in RESULTS}
    denom = len(results) - n["unjudged"]
    accuracy = round((n["correct"] + 0.5 * n["partial"]) / denom, 3) if denom > 0 else None
    return {"question_count": len(results), "correct_count": n["correct"], "partial_count": n["partial"],
            "wrong_count": n["wrong"], "blank_count": n["blank"], "unjudged_count": n["unjudged"], "accuracy": accuracy}


def is_wrong_book_eligible(result: str | None) -> bool:
    """这道题当前的判定能不能入错题本（无法判定的题要学生自评成错 / 部分对后才可以）"""
    return result in WRONG_BOOK_RESULTS
