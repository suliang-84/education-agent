"""试卷批改：试卷、页图、题目与判定、任务（表结构见 migrations/add_exam_grading.sql）"""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class EgPaper(Base, TimestampMixin):
    """试卷"""

    __tablename__ = "eg_papers"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    student_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("students.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id"), nullable=False)
    grade_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="recognizing")
    fail_stage: Mapped[str | None] = mapped_column(String(20), nullable=True)
    fail_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    fail_detail: Mapped[str | None] = mapped_column(String(200), nullable=True)
    page_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    question_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    partial_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wrong_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blank_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unjudged_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accuracy: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    recognized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EgPage(Base):
    """试卷页图（图片文件在私有目录 exam_grading/，多道入本的错题共用同一文件）"""

    __tablename__ = "eg_pages"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    paper_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("eg_papers.id", ondelete="CASCADE"), nullable=False)
    page_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    image_path: Mapped[str] = mapped_column(String(255), nullable=False)
    recognize_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")    # pending / running / done / failed（每页独立）
    fail_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    fail_detail: Mapped[str | None] = mapped_column(String(200), nullable=True)
    upload_no: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)         # 上传时的第几张（识别后按页码调整页序，page_no 会变，它不变）
    printed_no: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)        # 页上印的页码
    printed_total: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    first_q_no: Mapped[int | None] = mapped_column(Integer, nullable=True)             # 本页第一道题的题号
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class EgQuestion(Base, TimestampMixin):
    """试卷里的一道题：识别 / 校对后的内容 + AI 判分结果"""

    __tablename__ = "eg_questions"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    paper_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("eg_papers.id", ondelete="CASCADE"), nullable=False)
    seq_no: Mapped[int] = mapped_column(Integer, nullable=False)
    page_no: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    section_title: Mapped[str | None] = mapped_column(String(60), nullable=True)
    paper_no: Mapped[str | None] = mapped_column(String(10), nullable=True)            # 试卷上印的题号
    question_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    stem_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    student_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_blank: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_figure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recog_confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    needs_check: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    figure_status: Mapped[str] = mapped_column(String(10), nullable=False, default="none")     # 题图重画：none（没做 / 不需要）/ pending / ok / failed
    figure_path: Mapped[str | None] = mapped_column(String(255), nullable=True)             # 重画成功的图（私有存储 key）
    figure_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)              # geometry / circuit / function / 其它（不支持重画的类型）
    figure_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)           # 对比校验分（0~10）
    knowledge_point_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    unmapped_kps: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    reference_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysis: Mapped[str | None] = mapped_column(Text, nullable=True)
    wrong_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_result: Mapped[str | None] = mapped_column(String(20), nullable=True)
    result: Mapped[str | None] = mapped_column(String(20), nullable=True)
    result_source: Mapped[str | None] = mapped_column(String(10), nullable=True)
    judge_confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    rejudge_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    student_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    wrong_record_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("wrong_answer_records.id", ondelete="SET NULL"), nullable=True)


class EgTask(Base):
    """识别 / 判分任务：记状态与模型用量"""

    __tablename__ = "eg_tasks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    paper_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("eg_papers.id", ondelete="CASCADE"), nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    fail_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    fail_detail: Mapped[str | None] = mapped_column(String(200), nullable=True)
    model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
