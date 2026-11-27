-- 错题本 P2（后台）：外部错题录入（拍照 / 手输）+ 异步识别任务 + 确认入本
-- 见 docs/4.架构设计/07_产品设计说明书.md §17.2.3、10_错题本产品设计说明书.md §6

CREATE TABLE IF NOT EXISTS wb_external_items (
    id                   UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id           BIGINT       NOT NULL REFERENCES students(id) ON DELETE RESTRICT,
    subject_id           INTEGER      NOT NULL REFERENCES subjects(id),
    grade_code           VARCHAR(10),
    source_type          VARCHAR(20)  NOT NULL DEFAULT 'photo',      -- photo / manual
    source_note          VARCHAR(100),                               -- 期中试卷、周测……
    stem_text            TEXT         NOT NULL DEFAULT '',           -- 题干（识别 / 手输，Markdown + LaTeX）
    image_path           VARCHAR(255),                               -- /uploads/wrong_book/xxxx.jpg
    student_answer       TEXT,
    question_type        VARCHAR(20),
    difficulty           VARCHAR(20),
    knowledge_point_ids  JSONB        NOT NULL DEFAULT '[]',         -- 只含知识点库里的 id
    unmapped_kps         JSONB        NOT NULL DEFAULT '[]',         -- AI 给了但映射不上的名称，人工确认时参考
    answer_text          TEXT,
    solution             TEXT,
    error_cause          VARCHAR(30),
    primary_power        VARCHAR(20),
    confidence           NUMERIC(3,2),
    needs_attention      BOOLEAN      NOT NULL DEFAULT FALSE,        -- 低置信度 / 知识点没映射上 → 必须人工核对
    status               VARCHAR(20)  NOT NULL DEFAULT 'parsing',    -- parsing / to_confirm / confirmed / failed / removed
    fail_reason          VARCHAR(200),
    created_by           BIGINT,
    created_at           TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at           TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    confirmed_at         TIMESTAMPTZ,
    promoted_question_id BIGINT       REFERENCES questions(id),      -- 已转入训练题库后关联（P3 使用）
    CONSTRAINT wb_external_items_status_check CHECK (status IN ('parsing','to_confirm','confirmed','failed','removed'))
);
CREATE INDEX IF NOT EXISTS idx_wb_external_items_status ON wb_external_items (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_wb_external_items_student ON wb_external_items (student_id, created_at DESC);

CREATE TABLE IF NOT EXISTS wb_recognition_tasks (
    id                BIGSERIAL    PRIMARY KEY,
    item_id           UUID         NOT NULL REFERENCES wb_external_items(id) ON DELETE CASCADE,
    status            VARCHAR(20)  NOT NULL DEFAULT 'queued',        -- queued / running / done / failed
    fail_reason       VARCHAR(200),
    model             VARCHAR(60),
    prompt_tokens     INTEGER,
    completion_tokens INTEGER,
    cost_ms           INTEGER,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    finished_at       TIMESTAMPTZ,
    CONSTRAINT wb_recognition_tasks_status_check CHECK (status IN ('queued','running','done','failed'))
);
CREATE INDEX IF NOT EXISTS idx_wb_recognition_tasks_item ON wb_recognition_tasks (item_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_wb_recognition_tasks_status ON wb_recognition_tasks (status, created_at DESC);

-- 错题记录：外部错题没有题库里的题，question_id 允许为空，改由 external_item_id 指向
ALTER TABLE wrong_answer_records ALTER COLUMN question_id DROP NOT NULL;
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS external_item_id UUID REFERENCES wb_external_items(id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_wrong_answers_external ON wrong_answer_records (external_item_id) WHERE external_item_id IS NOT NULL;
ALTER TABLE wrong_answer_records DROP CONSTRAINT IF EXISTS wrong_answer_records_question_or_external_check;
ALTER TABLE wrong_answer_records ADD CONSTRAINT wrong_answer_records_question_or_external_check CHECK (question_id IS NOT NULL OR external_item_id IS NOT NULL);

-- 来源模块新增 external（外部录入）
ALTER TABLE wrong_answer_records DROP CONSTRAINT IF EXISTS wrong_answer_records_source_module_check;
ALTER TABLE wrong_answer_records ADD CONSTRAINT wrong_answer_records_source_module_check CHECK (source_module IN ('training', 'test', 'external'));
