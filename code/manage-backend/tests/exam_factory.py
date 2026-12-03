"""试卷批改测试的公共造数据工具：试卷 / 页图 / 题目 / 假模型（rollback_db 里用）"""
import json
import re

import pytest
from sqlalchemy import select

from app.models.exam import EgPage, EgPaper, EgQuestion, EgTask
from app.services import exam_grading_config, wrong_files

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


@pytest.fixture(autouse=True)
def _cleanup_page_files():
    """测试里落盘的页图在结束时删掉（数据库行由回滚夹具撤销）"""
    d = wrong_files.PRIVATE_ROOT / wrong_files.EXAM_DIR
    before = set(d.glob("*")) if d.exists() else set()
    yield
    if d.exists():
        for f in set(d.glob("*")) - before:
            f.unlink()


@pytest.fixture(autouse=True)
def _no_auto_figures(monkeypatch):
    """识别完成后的题图重画默认关掉：别的测试里的假模型不认识重画的提示词，后台任务也会在测试结束后继续跑"""
    from app.services import exam_figure
    monkeypatch.setattr(exam_figure, "AUTO", False)


def cfg(**kw):
    async def load(db):
        return {**exam_grading_config.DEFAULTS, **kw}
    return load


class Seq:
    """同一页每次被调用时依次返回的内容（用完后一直返回最后一项）：用来模拟「第一次格式错、重试成功」"""

    def __init__(self, *items):
        self.items, self.i = list(items), 0

    def next(self):
        item = self.items[min(self.i, len(self.items) - 1)]
        self.i += 1
        return item


class Trunc:
    """模型输出被截断（finish_reason = length）：文本是半截 JSON，truncated 标记为 True"""

    def __init__(self, text: str):
        self.text = text


class Fake:
    """假模型：识别按页返回预设（题目列表 / 原始字符串 / 异常 / Seq / Trunc），判分按 rule(seq_no) 给判定"""

    def __init__(self, pages=None, rule=lambda s: "wrong", fail_grade_calls=0, confidence=0.9):
        self.pages, self.rule, self.fail_grade_calls, self.confidence = pages or {}, rule, fail_grade_calls, confidence
        self.recog_calls: list[int] = []
        self.grade_calls: list[list[int]] = []          # 纯文本判分请求涉及的题序号
        self.figure_calls: list[list[int]] = []         # 带页图的判分请求（含图题）涉及的题序号
        self.grade_messages: list[list[dict]] = []

    async def __call__(self, messages):
        system = messages[0]["content"]
        if "一页已作答试卷" in system:
            n = int(re.search(r"第 (\d+) 页", system).group(1))
            self.recog_calls.append(n)
            spec = self.pages[n]
            if isinstance(spec, Seq):
                spec = spec.next()
            if isinstance(spec, BaseException):
                raise spec
            if isinstance(spec, Trunc):
                return {"text": spec.text, "truncated": True, "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "model": "fake-model"}
            if isinstance(spec, dict):                                           # {"questions": [...], "page_number": 3, ...}
                body = json.dumps({"page_note": "", **spec}, ensure_ascii=False)
            else:
                body = spec if isinstance(spec, str) else json.dumps({"questions": spec, "page_note": ""}, ensure_ascii=False)
        else:
            content = messages[1]["content"]
            with_image = isinstance(content, list)                                  # 带页图的请求：[image_url, text]
            seqs = [x["seq_no"] for x in json.loads(content[-1]["text"] if with_image else content)]
            (self.figure_calls if with_image else self.grade_calls).append(seqs)
            self.grade_messages.append(messages)
            if self.fail_grade_calls > 0:
                self.fail_grade_calls -= 1
                raise RuntimeError("boom")
            body = json.dumps({"results": [{"seq_no": s, "reference_answer": "C", "analysis": "解析", "result": self.rule(s),
                                            "wrong_reason": "错了", "knowledge_points": [], "confidence": self.confidence} for s in seqs]}, ensure_ascii=False)
        return {"text": body, "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "model": "fake-model"}


async def make_paper(db, student, n_pages=0, status="recognizing", **kw):
    p = EgPaper(**{"student_id": student.id, "title": "测试卷", "subject_id": 1, "grade_code": "G8", "status": status, "page_count": n_pages, **kw})
    db.add(p)
    await db.flush()
    for i in range(1, n_pages + 1):
        key = wrong_files.new_name("png", wrong_files.EXAM_DIR)
        (wrong_files.PRIVATE_ROOT / key).parent.mkdir(parents=True, exist_ok=True)
        (wrong_files.PRIVATE_ROOT / key).write_bytes(PNG)
        db.add(EgPage(paper_id=p.id, page_no=i, upload_no=i, image_path=key))
    if status in ("recognizing", "grading"):
        db.add(EgTask(paper_id=p.id, stage="recognize" if status == "recognizing" else "grade", status="queued"))
    await db.flush()
    return p


async def add_questions(db, paper, specs):
    """specs: [(seq_no, 额外字段)]，默认是有作答的普通单选题"""
    for seq, extra in specs:
        base = {"stem_text": f"第{seq}题", "question_type": "SINGLE_CHOICE", "student_answer": "B", "is_blank": False, "page_no": 1}
        db.add(EgQuestion(paper_id=paper.id, seq_no=seq, **{**base, **extra}))
    paper.question_count = len(specs)
    await db.flush()


def graded(seq, result="wrong", **extra):
    """已判分的题（用于 add_questions 的 specs）"""
    return (seq, {"result": result, "ai_result": result, "result_source": "ai", "reference_answer": "C", "analysis": "解析", "wrong_reason": "错了", **extra})


async def questions(db, paper):
    return (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper.id).order_by(EgQuestion.seq_no))).scalars().all()


async def tasks_of(db, paper, stage=None):
    q = select(EgTask).where(EgTask.paper_id == paper.id)
    if stage:
        q = q.where(EgTask.stage == stage)
    return (await db.execute(q.order_by(EgTask.id))).scalars().all()
