"""错题本：AI 解答——构造提示词、解析大模型输出（纯函数，可单测）。

学生 / 家长录入错题后，系统在识别分析之外再给一份「AI 解答」：参考答案 + 分步解析 + 易错点；
学生填了「我的错误解答」时，再指出错在哪一步（diagnosis）。默认按学生最强力的思路讲，可换一种思路。
内容学生可见：用鼓励口吻，不出现「弱」字样（07 §17.2.3）。
"""
import json
import re

from app.services.plain_math import to_plain
from app.services.wrong_power import POWER_LABELS, POWERS

STEPS_MAX, PITFALLS_MAX = 12, 3

SYSTEM = """你是一名耐心的{grade}{subject}老师，正在给学生讲解他遇到的一道错题。请只输出一个 JSON 对象，不要任何多余文字。
字段：
- answer：标准答案（简短）
- steps：分步解析，字符串数组，3~8 步，每步一句话，数学符号一律用普通文字，不要用 LaTeX、不要出现 $ 符号（写成 2x+6=14、x²、≤、×、÷、√、π、∠A、35°，分数写成 1/2）
- pitfalls：这类题最容易错的地方，字符串数组，最多 3 条
- diagnosis：学生给了「错误解答」时，指出他错在哪一步、为什么；没有给错误解答就留空字符串
{view}语气要求：用鼓励、平等的口吻，像老师在旁边讲；不要批评，也不要出现「弱」「差」「笨」等字眼。
**直接输出 JSON，第一个字符必须是 {{。不要先在正文里演算或推理**，想清楚后把结论直接写进 steps。"""


def build_messages(subject: str, grade: str, stem: str, student_answer: str | None, student_note: str | None,
                   power_view: str | None) -> list[dict]:
    if not (stem or "").strip():
        raise ValueError("缺少题干")
    view = f"讲解思路：请侧重{POWER_LABELS[power_view]}的思路来讲（想办法让学生用这一力去理解这道题）。\n" if power_view in POWERS else ""
    user = f"题目：\n{stem.strip()}"
    if student_answer and student_answer.strip():
        user += f"\n\n学生的错误解答：\n{student_answer.strip()}"
    if student_note and student_note.strip():
        user += f"\n\n学生说自己卡在：{student_note.strip()}"
    return [{"role": "system", "content": SYSTEM.format(subject=subject, grade=grade, view=view)}, {"role": "user", "content": user}]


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


def _clean_list(v, limit: int) -> list[str]:
    if not isinstance(v, list):
        return []
    out = [to_plain(str(x).strip()) for x in v if isinstance(x, (str, int, float)) and not isinstance(x, bool) and str(x).strip()]
    return out[:limit]


def _text(v) -> str | None:
    return to_plain(v.strip()) or None if isinstance(v, str) else None


def parse_solution(raw: str, power_view: str | None) -> dict:
    d = _extract_json(raw)
    steps = _clean_list(d.get("steps"), STEPS_MAX)
    if not steps:
        raise ValueError("没有生成解析步骤")
    return {
        "answer": _text(d.get("answer")),
        "steps": steps,
        "pitfalls": _clean_list(d.get("pitfalls"), PITFALLS_MAX),
        "diagnosis": _text(d.get("diagnosis")),
        "power_view": power_view if power_view in POWERS else None,
    }
