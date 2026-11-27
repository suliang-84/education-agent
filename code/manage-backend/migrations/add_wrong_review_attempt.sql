-- 今日复习答题机制：复习记录增加作答内容 / 判分方 / AI 理由 / 是否看过答案；AI 判不了时的「待自评」暂存（docs 11）
ALTER TABLE wb_review_logs ADD COLUMN IF NOT EXISTS student_answer JSONB;                        -- 孩子的作答；作答前查看答案时为空
ALTER TABLE wb_review_logs ADD COLUMN IF NOT EXISTS judged_by VARCHAR(10);                       -- rule（规则）/ ai / self（AI 判不了后自评）；NULL = 作答前查看答案
ALTER TABLE wb_review_logs ADD COLUMN IF NOT EXISTS ai_reason TEXT;                              -- AI 判分的一句话理由
ALTER TABLE wb_review_logs ADD COLUMN IF NOT EXISTS viewed_answer BOOLEAN NOT NULL DEFAULT FALSE; -- 是否看过答案
ALTER TABLE wb_review_logs DROP CONSTRAINT IF EXISTS wb_review_logs_judged_by_check;
ALTER TABLE wb_review_logs ADD CONSTRAINT wb_review_logs_judged_by_check CHECK (judged_by IS NULL OR judged_by IN ('rule', 'ai', 'self'));

-- AI 判不了时，题目已把答案展示给孩子，等孩子自评；每道错题至多一条，有效期 30 分钟（服务端判断）
CREATE TABLE IF NOT EXISTS wb_review_pending_checks (
    wrong_record_id UUID PRIMARY KEY REFERENCES wrong_answer_records(id) ON DELETE CASCADE,
    student_id      BIGINT NOT NULL REFERENCES students(id),
    student_answer  JSONB,
    ai_reason       TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
