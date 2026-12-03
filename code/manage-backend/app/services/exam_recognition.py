"""试卷批改：整卷识别——构造提示词、解析并约束大模型输出、跨页合并、页序判别、题目整理（纯函数，可单测）。

大模型只负责「读图 + 拆题」，结果落库前必须经过 parse_page 约束：
题型只认已知取值、题干去题号并转成普通符号、置信度夹到 0~1、不是题目的内容（页眉 / 总分栏）由模型不输出。
一页一次调用；跨页的题靠 continues_from_prev / continues_to_next 成对合并（merge_pages）。
上传的图片顺序可能是乱的：每页同时读出印着的页码和每道题的题号，识别完后据此判别页序（order_pages）、整理题目的大题归属和顺序（arrange_questions），
保证展示出来的内容和试卷一致。
"""
import re

from app.services.plain_math import to_plain
from app.services.question_no import break_subquestions, strip_question_no
from app.services.wrong_recognition import extract_json

QUESTION_TYPES = ("SINGLE_CHOICE", "MULTIPLE_CHOICE", "TRUE_FALSE", "FILL_BLANK", "APPLICATION")

SYSTEM = """你是一名{grade}{subject}老师，正在整理学生的一页已作答试卷（第 {page_no} 页，共 {page_count} 页）。请把这一页上的每道题拆出来，只输出一个 JSON 对象，不要任何多余文字。
格式：{{"page_number": 2, "page_total": 8, "paper_title": "…", "questions": [ … ], "page_note": "…"}}
- page_number：这一页上**印着的页码**（如页脚的「第 2 页」「2 / 8」「- 2 -」），整数；页面上没有印页码写 null。注意是试卷上印的，不是我告诉你的第几张图
- page_total：页码里的总页数（如「2 / 8」里的 8，「共 8 页」），没有写 null
- paper_title：整张试卷的名称（通常印在第一页最上方，如「2025—2026学年七年级数学期中试卷」），原样抄录；本页上没有试卷名称写 ""
questions 里每道题的字段：
- no：试卷上印的题号数字（如 "3"；「第 3 题」「3.」都写 "3"），看不出写 ""
- section：所属大题标题（如「一、选择题」「二、填空题」），原样抄录；这道题所在的大题标题没出现在本页（承接上一页）也写 ""
- type：只能是 {types} 之一（看不出就留空）
- stem：完整题干（去掉开头的题号；小问序号「（1）（2）」要保留；数学符号一律用普通文字，不要用 LaTeX、不要出现 $ 符号，写成 x²、≤、≥、≠、×、÷、√、π、∠A、35°，分数写成 1/2；选择题把选项也写进题干）
- student_answer：学生写在这道题上的作答（手写或填涂、打勾、圈选都算），原样抄录；没有作答写 ""
- is_blank：学生没有作答为 true
- has_figure：题目依赖图形（几何图、统计图、电路图等），文字无法完整表达为 true
- continues_from_prev：这道题从上一页延续过来（本页顶部是题目的后半截）为 true
- continues_to_next：这道题在本页写不完、延续到下一页为 true
- confidence：你对这道题识别是否准确的把握，0 到 1 的小数
不属于题目的内容（试卷标题、姓名班级栏、总分栏、答题说明）不要输出。page_note 用一句话说明本页情况（如「本页是答题卡」「图片模糊」），没有特别情况写 ""。
跨页的题要特别注意：如果本页**最顶部**是上一页某道题的选项（A. B. C. D.）或后半截内容——没有题号、没有题干——它**不是新题**：
请把它写成本页第一项，stem 只写这半截内容本身（不要编造「题干未显示」「题干在上一页」之类的说明文字），并把 continues_from_prev 设为 true；
同样，如果本页**最后一道题**的选项 / 后半截被排到了下一页，这道题的 continues_to_next 设为 true。
看不清的地方不要编造，宁可降低 confidence。"""


def build_messages(subject: str, grade: str, page_no: int, page_count: int, image_data_url: str) -> list[dict]:
    system = SYSTEM.format(subject=subject, grade=grade, page_no=page_no, page_count=page_count,
                           types=" / ".join(QUESTION_TYPES))
    user = [{"type": "image_url", "image_url": {"url": image_data_url}},
            {"type": "text", "text": "请识别这一页上的题目。"}]
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _text(v) -> str | None:
    return to_plain(v.strip()) if isinstance(v, str) and v.strip() else None


def _int(v, lo: int = 1, hi: int = 999) -> int | None:
    """页码 / 题号：整数，或文字里的第一个数字（「第 3 页」「第5题」）；不是数字、越界返回 None"""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        n = int(v) if float(v).is_integer() else None
    elif isinstance(v, str):
        m = re.search(r"\d+", v)
        n = int(m.group()) if m else None
    else:
        n = None
    return n if n is not None and lo <= n <= hi else None


def _title(v) -> str | None:
    """试卷名称：去空白、截到 100 字；不是字符串 / 空 → None"""
    return v.strip()[:100] if isinstance(v, str) and v.strip() else None


def parse_page(raw: str, attention_threshold: float = 0.7) -> dict:
    """解析并约束单页识别结果 → {"questions": [...], "page_note", "page_number", "page_total"}（后两项没印为 None）。
    没有题干的条目直接丢弃；返回的题保持页内顺序，带 continues_* 供 merge_pages 用。"""
    d = extract_json(raw)
    items = d.get("questions")
    if not isinstance(items, list):
        raise ValueError("大模型没有返回 questions 列表")
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        stem = _text(it.get("stem"))
        if not stem:
            continue
        stem = break_subquestions(strip_question_no(stem) or stem)
        answer = _text(it.get("student_answer"))
        conf = it.get("confidence")
        conf = 0.5 if isinstance(conf, bool) or not isinstance(conf, (int, float)) else min(1.0, max(0.0, float(conf)))
        section = it.get("section")
        no = _int(it.get("no"), 1, 9999)
        out.append({
            "paper_no": str(no) if no is not None else None,       # 试卷上印的题号，用来排序和展示
            "section_title": section.strip()[:60] if isinstance(section, str) and section.strip() else None,
            "question_type": it.get("type") if it.get("type") in QUESTION_TYPES else None,
            "stem_text": stem,
            "student_answer": answer,
            "is_blank": answer is None,           # 以作答内容为准：写了答案就不是未作答
            "has_figure": bool(it.get("has_figure")),
            "recog_confidence": round(conf, 2),
            "needs_check": conf < attention_threshold,
            "continues_from_prev": bool(it.get("continues_from_prev")),
            "continues_to_next": bool(it.get("continues_to_next")),
        })
    note = d.get("page_note")
    return {"questions": out, "page_note": note.strip() if isinstance(note, str) and note.strip() else None,
            "page_number": _int(d.get("page_number")), "page_total": _int(d.get("page_total")), "paper_title": _title(d.get("paper_title"))}


def _join(a: str | None, b: str | None) -> str | None:
    return "\n".join(x for x in (a, b) if x) or None


def merge_pages(pages: list[dict]) -> list[dict]:
    """把按页序排好的 parse_page 结果合成整卷题目列表，编号 seq_no 从 1 开始。
    只有「上一页末题 continues_to_next 且本页首题 continues_from_prev」成对时才合并；配对不上就保留为两题，由学生校对。"""
    flat: list[dict] = []
    for page_no, page in enumerate(pages, start=1):
        for idx, q in enumerate(page["questions"]):
            q = {**q, "page_no": page_no}
            prev = flat[-1] if flat else None
            if idx == 0 and prev and q["continues_from_prev"] and prev["continues_to_next"] and prev["page_no"] == page_no - 1:
                prev["stem_text"] = _join(prev["stem_text"], q["stem_text"])
                prev["student_answer"] = _join(prev["student_answer"], q["student_answer"])
                prev["is_blank"] = prev["student_answer"] is None
                prev["has_figure"] = prev["has_figure"] or q["has_figure"]
                prev["recog_confidence"] = min(prev["recog_confidence"], q["recog_confidence"])
                prev["needs_check"] = prev["needs_check"] or q["needs_check"]
                prev["question_type"] = prev["question_type"] or q["question_type"]
                prev["continues_to_next"] = q["continues_to_next"]
            else:
                flat.append(q)
    result = []
    for i, q in enumerate(flat, start=1):
        result.append({"seq_no": i, "page_no": q["page_no"], "paper_no": q.get("paper_no"), "section_title": q["section_title"],
                       "question_type": q["question_type"], "stem_text": q["stem_text"],
                       "student_answer": q["student_answer"], "is_blank": q["is_blank"],
                       "has_figure": q["has_figure"], "recog_confidence": q["recog_confidence"],
                       "needs_check": q["needs_check"]})
    return result


def cap_questions(questions: list[dict], max_questions: int) -> tuple[list[dict], bool]:
    """超过单份上限的题目截断，返回 (截断后的题目, 是否发生了截断)"""
    return questions[:max_questions], len(questions) > max_questions


def order_pages(pages: list[dict]) -> list:
    """判别页序：pages 是当前顺序的 [{"id", "printed_no", "first_q_no"}]（printed_no = 页上印的页码，first_q_no = 本页第一道题的题号，缺失为 None），
    返回调整后的 id 顺序。依据优先用印的页码，页码缺失 / 重复就退而用首题题号；两者都不可信就不动。
    只有一部分页有信息（如识别失败的页没有）时，没信息的页留在原位，其余页在剩下的位置上按依据排序。"""
    ids = [p["id"] for p in pages]
    for key in ("printed_no", "first_q_no"):
        keyed = [p for p in pages if p.get(key) is not None]
        values = [p[key] for p in keyed]
        if len(keyed) < 2 or len(set(values)) != len(values):          # 只有一页有信息没法比；重复说明读错了，不可信
            continue
        slots = [i for i, p in enumerate(pages) if p.get(key) is not None]
        out = list(ids)
        for slot, p in zip(slots, sorted(keyed, key=lambda p: p[key])):
            out[slot] = p["id"]
        return out
    return ids


_NUMERALS = {c: i for i, c in enumerate("一二三四五六七八九十", start=1)}
_SECTION_RANK = re.compile(r"^\s*(?:([一二三四五六七八九十]+)|(\d+))\s*[、.．,，]")


def section_rank(title: str | None) -> int | None:
    """大题标题里的序号：「一、选择题」→ 1，「十二、…」→ 12，「3．解答题」→ 3；认不出返回 None"""
    m = _SECTION_RANK.match(title or "")
    if not m:
        return None
    if m.group(2):
        return int(m.group(2))
    zh = m.group(1)
    if zh == "十":
        return 10
    if zh.startswith("十"):
        return 10 + _NUMERALS.get(zh[1:], 0)
    if zh.endswith("十"):
        return _NUMERALS.get(zh[:-1], 0) * 10
    return _NUMERALS.get(zh[0]) if len(zh) == 1 else None


def arrange_questions(qs: list[dict]) -> list[dict]:
    """整理题目（qs 是页序排好后的阅读顺序，每项含 section_title / paper_no）：
    1. 归类：没读出大题标题的题沿用上一题的大题标题；
    2. 排序：所有大题都能认出序号、且每个大题里的题号齐全不重复时，按「大题序号 → 题号」稳定排序（纠正页序没判别出来时的错乱）；
       只要有一处不可信（题号缺失 / 重复、认不出大题序号），就保持阅读顺序，不冒险重排。
    返回新列表，不改传入的字典。"""
    out, cur = [], None
    for q in qs:
        title = q.get("section_title") or cur
        cur = title
        out.append({**q, "section_title": title})
    titles = [q["section_title"] for q in out]
    if not out or any(t is None for t in titles):
        return out
    distinct = list(dict.fromkeys(titles))
    ranks = {t: section_rank(t) for t in distinct}
    if any(r is None for r in ranks.values()) or len(set(ranks.values())) != len(distinct):
        return out                                                      # 认不出大题序号，或两个不同的大题标题序号相同
    for t in distinct:
        nums = [q["paper_no"] for q in out if q["section_title"] == t]
        if any(n is None or not str(n).isdigit() for n in nums) or len(set(nums)) != len(nums):
            return out
    return sorted(out, key=lambda q: (ranks[q["section_title"]], int(q["paper_no"])))
