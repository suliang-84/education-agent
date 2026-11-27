"""今日复习：判分（docs 11 §4）

- 选择 / 判断 / 填空：规则判分，复用小程序训练的 answer_judge（标准答案只在服务端）。
- 应用题 / 拍照题：AI 判分，以标准答案 + 解法为参照，只看最终答案；AI 失败 / 超时 / 不确定 → 返回 None，由上层降级为自评。
本文件的函数除 ai_judge 外都是纯函数，便于单测。
"""
import asyncio
import json
import re

from loguru import logger

from app.services import answer_judge as aj

AI_TIMEOUT = 20          # 秒；整体超时，不使用 llm.chat 的多次重试
RULE_TYPES = {aj.SINGLE_CHOICE, aj.MULTIPLE_CHOICE, aj.TRUE_FALSE, aj.FILL_BLANK}
REASON_MAX = 120

SYSTEM = """你是一名严谨又友善的老师，正在批改学生的复习作答。请只输出一个 JSON 对象，不要任何多余文字。
字段：
- verdict：correct（最终答案正确）/ wrong（最终答案不正确）/ unsure（无法判断，例如作答太含糊或标准答案本身不完整）
- reason：一句话理由，不超过 60 字，用鼓励、平等的口吻，不要批评
判分只看最终答案是否与标准答案等价（数值、单位、化简形式的等价写法都算对）；过程不完整、写得简略不扣分；不要因为字迹或格式挑剔。"""


def judge_mode(question_type: str | None, is_external: bool) -> str:
    """rule = 规则判分；ai = AI 判分。拍照录入题没有结构化答案，一律 AI"""
    if is_external:
        return "ai"
    return "rule" if (question_type or "").upper() in RULE_TYPES else "ai"


def answer_is_empty(question_type: str | None, student_answer: str | None, student_answers: list[str] | None) -> bool:
    if student_answers is not None and any((a or "").strip() for a in student_answers):
        return False
    return not (student_answer or "").strip()


def rule_judge(answer: dict | None, question_type: str | None, student_answer: str | None, student_answers: list[str] | None) -> bool:
    """规则判分：判不出来（标准答案缺失等）按判错处理，与小程序一致"""
    return aj.judge_answer(answer, question_type, student_answer, student_answers=student_answers)


def stored_answer(student_answer: str | None, student_answers: list[str] | None):
    """写进复习记录的作答内容：填空存数组，其余存字符串"""
    if student_answers is not None:
        return [a or "" for a in student_answers]
    return (student_answer or "").strip() or None


def reference_text(answer: dict | None, correct_answer: str | None, ai_solution: dict | None) -> str:
    """AI 判分用的标准答案参照：平台题取 answer（final_answer / key_steps），拍照题取录入答案和 AI 解答"""
    parts: list[str] = []
    if answer:
        if answer.get("final_answer"):
            parts.append(f"标准答案：{answer['final_answer']}")
        steps = answer.get("key_steps")
        if isinstance(steps, list) and steps:
            parts.append("关键步骤：" + "；".join(str(s) for s in steps))
    if correct_answer and correct_answer.strip():
        parts.append(f"标准答案：{correct_answer.strip()}")
    if ai_solution and ai_solution.get("answer"):
        parts.append(f"AI 解答给出的答案：{ai_solution['answer']}")
    return "\n".join(parts)


def build_messages(stem: str, reference: str, student_text: str) -> list[dict]:
    user = f"题目：\n{stem.strip()}\n\n{reference}\n\n学生的作答：\n{student_text.strip()}"
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def parse_verdict(raw: str) -> tuple[str, str] | None:
    """解析 AI 输出 → (verdict, reason)；格式不对 / 取值不对返回 None"""
    t = (raw or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if fence:
        t = fence.group(1).strip()
    try:
        d = json.loads(t)
    except ValueError:
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            return None
        try:
            d = json.loads(m.group(0))
        except ValueError:
            return None
    if not isinstance(d, dict) or d.get("verdict") not in ("correct", "wrong", "unsure"):
        return None
    reason = d.get("reason")
    reason = reason.strip()[:REASON_MAX] if isinstance(reason, str) else ""
    return d["verdict"], reason


async def ai_judge(stem: str, reference: str, student_text: str) -> tuple[str, str] | None:
    """调用大模型判分。没有参照答案、超时、调用失败、输出不合格都返回 None（上层降级为自评）"""
    if not reference.strip() or not student_text.strip():
        return None
    from app.core import llm   # 延迟导入：纯函数单测不需要 LLM 配置
    system, user = (m["content"] for m in build_messages(stem, reference, student_text))
    try:
        raw = await asyncio.wait_for(llm.chat(system, user), AI_TIMEOUT)
    except Exception as e:   # 超时 / 网络 / 未配置密钥 都走降级，不让孩子卡住
        logger.warning(f"复习 AI 判分失败，降级自评：{type(e).__name__}: {e}")
        return None
    res = parse_verdict(raw)
    if res is None or res[0] == "unsure":
        return None
    return res
