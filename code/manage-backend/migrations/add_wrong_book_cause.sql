-- 错题本：错因的来源与判断依据（平台训练错题由 AI 判断，学生可改；见 docs 05 §8.1.1、07 §17.3.2）
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS error_cause_source VARCHAR(10);    -- ai（AI 判断）/ student（学生自己选或清空；AI 不再覆盖）；NULL = 还没有
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS error_cause_reason VARCHAR(200);   -- AI 给出的一句话依据
ALTER TABLE wrong_answer_records DROP CONSTRAINT IF EXISTS wrong_answer_records_cause_source_check;
ALTER TABLE wrong_answer_records ADD CONSTRAINT wrong_answer_records_cause_source_check CHECK (error_cause_source IS NULL OR error_cause_source IN ('ai', 'student'));

-- 外部录入的错题：录入者在核对时选的错因算「学生自己选的」
UPDATE wrong_answer_records SET error_cause_source = 'student' WHERE external_item_id IS NOT NULL AND error_cause IS NOT NULL AND error_cause_source IS NULL;
