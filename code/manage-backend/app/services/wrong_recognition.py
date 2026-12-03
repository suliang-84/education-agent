"""错题本：外部错题的 AI 识别——构造提示词、解析并约束大模型输出（纯函数，可单测）。

大模型只负责「读题 + 给出建议」，结果落库前必须经过 parse_result 约束：
知识点只能从候选集里选（映射不到的单独列出，不入库）、错因必须是字典里的、题型 / 难度 / 五力只认已知取值。
入本前还要管理员在确认队列里核对（07 §17.2.3）。
"""
import json
import re

from app.services.plain_math import to_plain
from app.services.question_no import break_subquestions, strip_question_no
from app.services.wrong_power import POWERS

QUESTION_TYPES = ("SINGLE_CHOICE", "MULTIPLE_CHOICE", "TRUE_FALSE", "FILL_BLANK", "APPLICATION")
DIFFICULTIES = ("basic", "advanced", "challenge")
ATTENTION_THRESHOLD = 0.7

SYSTEM = """你是一名{grade}{subject}老师，负责把学生的错题整理进错题本。请阅读用户给的题目（图片或文字），只输出一个 JSON 对象，不要任何多余文字。
字段：
- stem：完整题干（去掉开头的题号，如「2.」「2、」「第3题」「例2」；小问序号「（1）（2）」要保留；其余保留原文；数学符号一律用普通文字，不要用 LaTeX、不要出现 $ 符号（写成 x²、≤、≥、≠、×、÷、√、π、∠A、35°，分数写成 1/2），例如「x²+1≤5」；选择题把选项也写进题干）
- question_type：只能是 {types} 之一
- difficulty：只能是 basic（基础）/ advanced（进阶）/ challenge（挑战）之一
- knowledge_points：这道题考查的知识点，**只能从下面的候选里选**（写名称），最多 3 个：{kps}
- answer：标准答案（简短）
- solution：分步解析（简洁）
- student_answer：如果图片里能看出学生的作答 / 错误解法，写在这里，否则留空
- error_cause：学生错在哪，只能从这些代码里选一个（看不出就留空）：{causes}
- primary_power：这题主要考查五力中的哪一力，只能是 INSIGHT / CONSTRUCT / DEDUCE / ADAPT / MIGRATE 之一（拿不准就留空）
- has_figure：题目是否依赖图形（几何图、坐标系 / 函数图象、电路图、统计图等，文字无法完整表达）为 true，纯文字题为 false
- confidence：你对整体识别是否准确的把握，0 到 1 的小数
看不清的地方不要编造，宁可降低 confidence。
**直接输出 JSON，第一个字符必须是 {{。不要先分析、推理或解题**：题目再难也只是整理，answer / solution 写不全就留空（之后会单独生成详细解答）。"""

# 精简版：整版识别没拿到 JSON（模型把题解成了长篇推理、token 用尽）时重试。只要题干和分类，不要答案 / 解析
SYSTEM_LEAN = """你是一名{grade}{subject}老师，负责把学生的错题整理进错题本。**不要解题、不要写任何推理**，只把题目抄下来并分类。只输出一个 JSON 对象，第一个字符必须是 {{。
字段：
- stem：完整题干（去掉开头的题号；小问序号「（1）（2）」要保留；填空的横线写成「____」；数学符号一律用普通文字，不要用 LaTeX、不要出现 $ 符号；选择题把选项也写进题干）
- question_type：只能是 {types} 之一
- difficulty：只能是 basic / advanced / challenge 之一
- knowledge_points：只能从下面的候选里选（写名称），最多 3 个：{kps}
- student_answer：图片里能看出学生的作答就写，否则留空
- error_cause：只能从这些代码里选一个（看不出就留空）：{causes}
- primary_power：INSIGHT / CONSTRUCT / DEDUCE / ADAPT / MIGRATE 之一（拿不准就留空）
- has_figure：题目是否依赖图形（几何图、函数图象、电路图、统计图等）为 true，纯文字题为 false
- confidence：对识别是否准确的把握，0 到 1 的小数"""


def build_messages(subject: str, grade: str, kps: list[tuple[int, str]], causes: list[tuple[str, str]],
                   text: str | None, image_data_url: str | None, lean: bool = False) -> list[dict]:
    if not (text and text.strip()) and not image_data_url:
        raise ValueError("需要图片或文字题干")
    system = (SYSTEM_LEAN if lean else SYSTEM).format(
        subject=subject, grade=grade, types=" / ".join(QUESTION_TYPES),
        kps="、".join(n for _, n in kps) or "（无候选，留空）",
        causes="；".join(f"{c}={label}" for c, label in causes) or "（无）",
    )
    if image_data_url:
        user: list | str = [{"type": "image_url", "image_url": {"url": image_data_url}},
                            {"type": "text", "text": (text or "").strip() or "请识别这张图片里的题目。"}]
    else:
        user = (text or "").strip()
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _extract_json(raw: str) -> dict:
    t = (raw or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if fence:
        t = fence.group(1).strip()
    if not t.startswith("{"):
        i, j = t.find("{"), t.rfind("}")
        if i < 0 or j <= i:
            raise ValueError("大模型没有返回 JSON")
        t = t[i:j + 1]
    try:
        d = json.loads(t)
    except ValueError as e:
        raise ValueError(f"大模型返回的 JSON 无法解析：{e}")
    if not isinstance(d, dict):
        raise ValueError("大模型返回的不是 JSON 对象")
    return d


extract_json = _extract_json     # 公开名：试卷批改（exam_recognition / exam_grading）复用同一套「从模型回复里抠 JSON」的容错逻辑


def parse_result(raw: str, kps: list[tuple[int, str]], cause_codes: set[str]) -> dict:
    d = _extract_json(raw)
    stem = d.get("stem")
    if not isinstance(stem, str) or not stem.strip():
        raise ValueError("没有识别出题干")
    by_id = {i: i for i, _ in kps}
    by_name = {n: i for i, n in kps}
    ids: list[int] = []
    unmapped: list = []
    for k in d.get("knowledge_points") or []:
        kid = by_id.get(k) if isinstance(k, int) and not isinstance(k, bool) else by_name.get(str(k).strip())
        if kid is None:
            unmapped.append(k)
        elif kid not in ids:
            ids.append(kid)
    conf = d.get("confidence")
    conf = 0.5 if isinstance(conf, bool) or not isinstance(conf, (int, float)) else min(1.0, max(0.0, float(conf)))
    text = lambda k: (to_plain(d.get(k).strip()) if isinstance(d.get(k), str) and d.get(k).strip() else None)   # noqa: E731   # 模型仍输出 LaTeX 时兜底转成普通符号
    return {
        "stem": break_subquestions(strip_question_no(to_plain(stem.strip()))),   # 题号不属于题目内容；模型没去掉时兜底
        "question_type": d.get("question_type") if d.get("question_type") in QUESTION_TYPES else None,
        "difficulty": d.get("difficulty") if d.get("difficulty") in DIFFICULTIES else None,
        "knowledge_point_ids": ids,
        "unmapped_knowledge_points": unmapped,
        "answer": text("answer"), "solution": text("solution"), "student_answer": text("student_answer"),
        "error_cause": d.get("error_cause") if d.get("error_cause") in cause_codes else None,
        "primary_power": d.get("primary_power") if d.get("primary_power") in POWERS else None,
        "confidence": conf,
        "has_figure": d.get("has_figure") is True,
    }


def needs_attention(result: dict, threshold: float = ATTENTION_THRESHOLD) -> bool:
    """低置信度或知识点没映射上：确认队列里标橙，必须人工核对"""
    return result["confidence"] < threshold or bool(result["unmapped_knowledge_points"])
