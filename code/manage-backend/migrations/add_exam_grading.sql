-- 试卷批改（学生端）：整卷上传 → AI 识别 → 学生校对 → AI 判分 → 逐题入错题本
-- 见 docs/4.架构设计/05_数据库设计说明书.md §8.9、13_试卷批改功能设计说明书.md §5
-- 执行：psql -U suliang -d mesh_edu -f migrations/add_exam_grading.sql（可重复执行）

CREATE TABLE IF NOT EXISTS eg_papers (
    id               UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id       BIGINT        NOT NULL REFERENCES students(id),
    title            VARCHAR(100)  NOT NULL,
    subject_id       INTEGER       NOT NULL REFERENCES subjects(id),
    grade_code       VARCHAR(10),
    status           VARCHAR(20)   NOT NULL DEFAULT 'recognizing',   -- recognizing / to_check / grading / graded / failed
    fail_stage       VARCHAR(20),                                    -- failed 时：recognize / grade
    fail_reason      VARCHAR(30),                                    -- image_unclear / no_question / timeout / ai_error / other
    fail_detail      VARCHAR(200),
    page_count       SMALLINT      NOT NULL DEFAULT 0,
    question_count   INTEGER       NOT NULL DEFAULT 0,
    correct_count    INTEGER       NOT NULL DEFAULT 0,
    partial_count    INTEGER       NOT NULL DEFAULT 0,
    wrong_count      INTEGER       NOT NULL DEFAULT 0,
    blank_count      INTEGER       NOT NULL DEFAULT 0,
    unjudged_count   INTEGER       NOT NULL DEFAULT 0,
    accuracy         NUMERIC(4,3),                                   -- (correct + 0.5 × partial) / (question_count − unjudged)
    recognized_at    TIMESTAMPTZ,
    confirmed_at     TIMESTAMPTZ,
    graded_at        TIMESTAMPTZ,
    deleted_at       TIMESTAMPTZ,
    created_at       TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT eg_papers_status_check CHECK (status IN ('recognizing', 'to_check', 'grading', 'graded', 'failed')),
    CONSTRAINT eg_papers_fail_stage_check CHECK (fail_stage IS NULL OR fail_stage IN ('recognize', 'grade'))
);
CREATE INDEX IF NOT EXISTS idx_eg_papers_student_time   ON eg_papers(student_id, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_eg_papers_student_filter ON eg_papers(student_id, subject_id, status) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_eg_papers_processing     ON eg_papers(status, updated_at) WHERE status IN ('recognizing', 'grading');

CREATE TABLE IF NOT EXISTS eg_pages (
    id                UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    paper_id          UUID         NOT NULL REFERENCES eg_papers(id) ON DELETE CASCADE,
    page_no           SMALLINT     NOT NULL,
    image_path        VARCHAR(255) NOT NULL,                         -- exam_grading/<32 位随机名>.<扩展名>，私有目录
    recognize_status  VARCHAR(20)  NOT NULL DEFAULT 'pending',       -- pending 等待中 / running 识别中 / done 已识别 / failed 失败（每页独立）
    fail_reason       VARCHAR(30),                                   -- 本页失败原因：image_unclear / no_question / timeout / ai_error / other
    fail_detail       VARCHAR(200),
    upload_no         SMALLINT,                                      -- 上传时的第几张；识别后按页码调整顺序，page_no 会变，upload_no 不变（界面标「原第 N 张」）
    printed_no        SMALLINT,                                      -- 页上印的页码（识别出来的，没印为空）
    printed_total     SMALLINT,                                      -- 页码里的总页数
    first_q_no        INTEGER,                                       -- 本页第一道题的题号（页码缺失时判别页序的依据）
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_eg_pages_paper_no UNIQUE (paper_id, page_no),
    CONSTRAINT eg_pages_recognize_status_check CHECK (recognize_status IN ('pending', 'running', 'done', 'failed'))
);

CREATE TABLE IF NOT EXISTS eg_questions (
    id                   UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    paper_id             UUID          NOT NULL REFERENCES eg_papers(id) ON DELETE CASCADE,
    seq_no               INTEGER       NOT NULL,                     -- 校对增删后整体重新编号，不建唯一约束
    page_no              SMALLINT,
    section_title        VARCHAR(60),
    paper_no             VARCHAR(10),                                -- 试卷上印的题号（识别出来的），用来排序和展示
    question_type        VARCHAR(20),
    stem_text            TEXT          NOT NULL DEFAULT '',
    student_answer       TEXT,
    is_blank             BOOLEAN       NOT NULL DEFAULT FALSE,
    has_figure           BOOLEAN       NOT NULL DEFAULT FALSE,
    recog_confidence     NUMERIC(3,2),
    needs_check          BOOLEAN       NOT NULL DEFAULT FALSE,
    figure_status        VARCHAR(10)   NOT NULL DEFAULT 'none',      -- 题图重画：none / pending / ok / failed
    figure_path          VARCHAR(255),                               -- 重画成功的图（私有存储 key）
    figure_kind          VARCHAR(20),                                -- geometry / circuit / function / 其它
    figure_score         SMALLINT,                                   -- 对比校验分 0~10
    knowledge_point_ids  JSONB         NOT NULL DEFAULT '[]',
    unmapped_kps         JSONB         NOT NULL DEFAULT '[]',
    reference_answer     TEXT,
    analysis             TEXT,
    wrong_reason         TEXT,
    ai_result            VARCHAR(20),                                -- AI 原判定，学生改判后保留
    result               VARCHAR(20),                                -- 当前判定
    result_source        VARCHAR(10),                                -- ai / student
    judge_confidence     NUMERIC(3,2),
    rejudge_count        SMALLINT      NOT NULL DEFAULT 0,
    student_note         VARCHAR(200),
    wrong_record_id      UUID          REFERENCES wrong_answer_records(id) ON DELETE SET NULL,
    created_at           TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at           TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT eg_questions_type_check
        CHECK (question_type IS NULL OR question_type IN ('SINGLE_CHOICE', 'MULTIPLE_CHOICE', 'TRUE_FALSE', 'FILL_BLANK', 'APPLICATION')),
    CONSTRAINT eg_questions_result_check
        CHECK (result IS NULL OR result IN ('correct', 'wrong', 'partial', 'blank', 'unjudged')),
    CONSTRAINT eg_questions_ai_result_check
        CHECK (ai_result IS NULL OR ai_result IN ('correct', 'wrong', 'partial', 'blank', 'unjudged')),
    CONSTRAINT eg_questions_source_check CHECK (result_source IS NULL OR result_source IN ('ai', 'student'))
);
CREATE INDEX IF NOT EXISTS idx_eg_questions_paper  ON eg_questions(paper_id, seq_no);
CREATE INDEX IF NOT EXISTS idx_eg_questions_record ON eg_questions(wrong_record_id) WHERE wrong_record_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS eg_tasks (
    id                 BIGSERIAL    PRIMARY KEY,
    paper_id           UUID         NOT NULL REFERENCES eg_papers(id) ON DELETE CASCADE,
    stage              VARCHAR(20)  NOT NULL,                        -- recognize / grade
    status             VARCHAR(20)  NOT NULL DEFAULT 'queued',       -- queued / running / done / failed
    fail_reason        VARCHAR(30),
    fail_detail        VARCHAR(200),
    model              VARCHAR(60),
    prompt_tokens      INTEGER,
    completion_tokens  INTEGER,
    cost_ms            INTEGER,
    created_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    finished_at        TIMESTAMPTZ,
    CONSTRAINT eg_tasks_stage_check  CHECK (stage IN ('recognize', 'grade')),
    CONSTRAINT eg_tasks_status_check CHECK (status IN ('queued', 'running', 'done', 'failed'))
);
CREATE INDEX IF NOT EXISTS idx_eg_tasks_paper  ON eg_tasks(paper_id, stage);
CREATE INDEX IF NOT EXISTS idx_eg_tasks_status ON eg_tasks(status, created_at);

-- 入本来源追溯：外部题 → 试卷题（source_type 新增取值 exam 是应用层校验，无需改结构）
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS eg_question_id UUID REFERENCES eg_questions(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_wb_ext_eg_question ON wb_external_items(eg_question_id) WHERE eg_question_id IS NOT NULL;

-- 配置：整份 JSON，没有这一行时代码也会用默认值
INSERT INTO system_configs (key, value, value_type, description) VALUES
('exam_grading_config', '{"enabled":true,"max_pages":8,"max_image_mb":8,"max_questions":60,"daily_upload_limit":5,"rejudge_limit":3,"attention_threshold":0.7,"recognize_thinking":true,"figure_grading":true}', 'json',
 '试卷批改参数（总开关、页数 / 大小 / 题数上限、每日份数、AI 重判次数、低把握阈值）')
ON CONFLICT (key) DO NOTHING;
