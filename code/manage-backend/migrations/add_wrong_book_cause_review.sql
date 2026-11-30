-- 错题本：复习 / 练习做错后，AI 继续判断错因（docs 10 §错因，第二步）
-- AI 的待定建议：AI 判断结果和当前错因不一致、但把握不够直接改时先存起来（连续两次指向同一个新错因才改）；
-- 学生自己选的错因 AI 不直接覆盖，只存成建议，由学生采纳或忽略（第三步的界面）
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS ai_suggest_cause VARCHAR(30);
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS ai_suggest_reason VARCHAR(200);
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS ai_suggest_at TIMESTAMPTZ;
-- 最近一次 AI 重判的时间：每道错题每天最多重判一次，控制调用成本
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS error_cause_checked_at TIMESTAMPTZ;
