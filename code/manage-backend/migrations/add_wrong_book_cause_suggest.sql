-- 错题本：AI 建议错因的采纳 / 忽略（docs 10 §错因，第三步）
-- 忽略过的建议记下来，AI 之后不再重复建议同一个错因；学生自己改错因时清掉
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS ai_suggest_ignored VARCHAR(30);
ALTER TABLE wb_error_cause_logs DROP CONSTRAINT IF EXISTS wb_error_cause_logs_trigger_check;
ALTER TABLE wb_error_cause_logs ADD CONSTRAINT wb_error_cause_logs_trigger_check CHECK (trigger IN ('entry', 'student_edit', 'ai_training', 'ai_review', 'suggest_accept'));
