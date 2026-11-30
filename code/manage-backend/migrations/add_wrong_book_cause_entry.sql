-- 错题本：录入时错因必填（下拉 / 手写 / 不确定让 AI 判断）+ 错因变更记录（docs 10 §错因）
-- 手写原话：归并到字典里最接近的一项后写入 error_cause，原话保留在 error_cause_text
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS error_cause_text VARCHAR(100);
-- 录入核对时的选择方式：pick（从字典选）/ custom（手写）/ unsure（不确定，让 AI 判断）
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS error_cause_mode VARCHAR(10);
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS error_cause_text VARCHAR(100);
ALTER TABLE wb_external_items DROP CONSTRAINT IF EXISTS wb_external_items_cause_mode_check;
ALTER TABLE wb_external_items ADD CONSTRAINT wb_external_items_cause_mode_check CHECK (error_cause_mode IS NULL OR error_cause_mode IN ('pick', 'custom', 'unsure'));

CREATE TABLE IF NOT EXISTS wb_error_cause_logs (
    id               BIGSERIAL    PRIMARY KEY,
    wrong_record_id  UUID         NOT NULL REFERENCES wrong_answer_records(id) ON DELETE CASCADE,
    old_cause        VARCHAR(30),
    new_cause        VARCHAR(30),
    old_source       VARCHAR(10),
    new_source       VARCHAR(10),
    cause_text       VARCHAR(100),                 -- 手写原话（custom 时）
    reason           VARCHAR(200),                 -- AI 给出的依据
    trigger          VARCHAR(20)  NOT NULL,        -- entry（录入确认）/ student_edit（学生在详情里改）/ ai_training（训练入本后 AI 判断）/ ai_review（复习做错后 AI 修正，第二步）
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT wb_error_cause_logs_trigger_check CHECK (trigger IN ('entry', 'student_edit', 'ai_training', 'ai_review'))
);
CREATE INDEX IF NOT EXISTS idx_wb_cause_logs_record ON wb_error_cause_logs(wrong_record_id, created_at DESC);
