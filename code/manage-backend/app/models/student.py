from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, Numeric, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Student(Base, TimestampMixin):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_type: Mapped[str] = mapped_column(String(10), nullable=False, default="STUDENT")
    openid: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    openid_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nickname: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 加密存储
    phone_masked: Mapped[str | None] = mapped_column(String(20), nullable=True)
    grade: Mapped[str | None] = mapped_column(String(10), nullable=True)
    semester: Mapped[str | None] = mapped_column(String(2), nullable=True)  # S1/S2
    phone_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_minor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ParentStudentBinding(Base, TimestampMixin):
    __tablename__ = "parent_student_bindings"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    parent_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    bind_method: Mapped[str] = mapped_column(String(20), nullable=False)
    bind_status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_by_admin_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InviteCode(Base):
    """邀请码（无 updated_at）"""

    __tablename__ = "invite_codes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    code: Mapped[str] = mapped_column(String(8), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    used_by_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SmsCode(Base):
    """短信验证码（无 updated_at）"""

    __tablename__ = "sms_codes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    phone_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    code: Mapped[str] = mapped_column(String(6), nullable=False)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fail_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class FivePowerProfile(Base):
    """五力测评档案（仅 created_at）"""

    __tablename__ = "five_power_profiles"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    test_session_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    insight_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    construct_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deduce_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    adapt_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    migrate_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    insight_preference: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    construct_preference: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deduce_preference: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    adapt_preference: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    migrate_preference: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    insight_final: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    construct_final: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deduce_final: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    adapt_final: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    migrate_final: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    primary_weakness: Mapped[str | None] = mapped_column(String(20), nullable=True)
    secondary_weakness: Mapped[str | None] = mapped_column(String(20), nullable=True)
    primary_strength: Mapped[str | None] = mapped_column(String(20), nullable=True)
    primary_entry: Mapped[str | None] = mapped_column(String(20), nullable=True)
    secondary_entry: Mapped[str | None] = mapped_column(String(20), nullable=True)
    recommended_mode: Mapped[str | None] = mapped_column(String(30), nullable=True)
    preferred_force: Mapped[str | None] = mapped_column(String(20), nullable=True)
    profile_confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    is_latest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ai_analysis_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_analysis_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class FivePowerTrainingProfile(Base):
    """五力训练档案（有 updated_at 触发器）"""

    __tablename__ = "five_power_training_profiles"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    insight_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=50)
    construct_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=50)
    deduce_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=50)
    adapt_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=50)
    migrate_ability: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=50)
    total_training_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_question_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TestSession(Base):
    """五力测试会话（无 updated_at）"""

    __tablename__ = "test_sessions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    session_status: Mapped[str] = mapped_column(String(20), nullable=False, default="in_progress")
    config_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    is_retest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    retest_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    total_time_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interrupted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_question_index: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TestAnswerRecord(Base):
    """测试答题记录（无 updated_at）"""

    __tablename__ = "test_answer_records"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    session_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    question_index: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    selected_option: Mapped[str | None] = mapped_column(String(5), nullable=True)
    answer_quality: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    time_spent_sec: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    modify_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    is_rushed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_timeout: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    base_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WrongAnswerRecord(Base):
    """错题记录（无 updated_at）"""

    __tablename__ = "wrong_answer_records"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    question_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)      # 外部错题为空，改由 external_item_id 指向
    external_item_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    source_module: Mapped[str] = mapped_column(String(20), nullable=False)
    source_session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    student_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    correct_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(String(30), nullable=False, default="unreview")
    review_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    aha_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # 错题本（07 §17 / 10 §6）：掌握概率 + 间隔复习；review_status 由掌握概率推出（≥ 阈值为 aha_achieved）
    source_type: Mapped[str] = mapped_column(String(20), nullable=False, default="training", server_default="training")
    mastery_prob: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False, default=Decimal("0.3"), server_default="0.3")
    correct_streak: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default="0")
    review_stage: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1, server_default="1")
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 后台（§17）：老师批注 / 重点 / 暂停复习 / 错因
    teacher_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    teacher_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_cause: Mapped[str | None] = mapped_column(String(30), nullable=True)
    error_cause_source: Mapped[str | None] = mapped_column(String(10), nullable=True)      # ai / student
    error_cause_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)     # AI 判断依据
    error_cause_text: Mapped[str | None] = mapped_column(String(100), nullable=True)       # 学生手写的错因原话（已归并到 error_cause 的字典项）
    ai_suggest_cause: Mapped[str | None] = mapped_column(String(30), nullable=True)        # AI 复习后的待定 / 建议错因
    ai_suggest_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ai_suggest_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_suggest_ignored: Mapped[str | None] = mapped_column(String(30), nullable=True)      # 学生忽略过的建议错因，不再重复建议
    error_cause_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)   # 最近一次 AI 重判
    updated_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class WbExternalItem(Base):
    """外部录入的错题（拍照 / 手输），识别并经人工确认后才进入错题本"""

    __tablename__ = "wb_external_items"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False)
    grade_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False, default="photo")
    source_note: Mapped[str | None] = mapped_column(String(100), nullable=True)
    stem_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    student_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    question_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    difficulty: Mapped[str | None] = mapped_column(String(20), nullable=True)
    knowledge_point_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    unmapped_kps: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    solution: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_cause: Mapped[str | None] = mapped_column(String(30), nullable=True)
    error_cause_mode: Mapped[str | None] = mapped_column(String(10), nullable=True)       # pick / custom / unsure
    error_cause_text: Mapped[str | None] = mapped_column(String(100), nullable=True)
    primary_power: Mapped[str | None] = mapped_column(String(20), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    needs_attention: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="parsing")
    fail_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)            # 录入者的 students.id（学生本人或家长）
    created_by_role: Mapped[str] = mapped_column(String(10), nullable=False, default="STUDENT")
    student_note: Mapped[str | None] = mapped_column(String(200), nullable=True)         # 「我卡在哪一步」
    has_figure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    figure_status: Mapped[str] = mapped_column(String(10), nullable=False, default="none")     # 题图重画：none / pending / ok / failed
    figure_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    figure_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    figure_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    figure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_solution: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.now)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    promoted_question_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    eg_question_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)      # 试卷批改入本时指向来源的 eg_questions.id（迁移 add_exam_grading.sql）


class WbRecognitionTask(Base):
    """识别任务：异步调用大模型识别一道外部错题"""

    __tablename__ = "wb_recognition_tasks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    item_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    stage: Mapped[str] = mapped_column(String(20), nullable=False, default="recognize")
    fail_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WrongErrorCause(Base):
    """错因字典：错因 → 五力（power 为空 = 非能力失分）"""

    __tablename__ = "wb_error_causes"

    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    label: Mapped[str] = mapped_column(String(30), nullable=False)
    power: Mapped[str | None] = mapped_column(String(20), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.now)


class StudentKpStat(Base, TimestampMixin):
    """学生知识点统计"""

    __tablename__ = "student_kp_stats"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    knowledge_point_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_stat_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_practiced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class QuestionFavorite(Base):
    """题目收藏（同一学生同一道题只有一条）"""

    __tablename__ = "question_favorites"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    question_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StudentLearningSignal(Base):
    """学生学习信号缓存：AI 助手聊天里提取出的近期困惑知识点与聊天摘要（不存聊天原文）"""

    __tablename__ = "student_learning_signals"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    intents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    chat_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_message_id: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    refreshed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
