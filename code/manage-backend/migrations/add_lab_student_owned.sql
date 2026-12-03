-- 实验中心：学生自建实验（只有创建者本人能看到和使用，免审核；AI 对话按学生每日限额）
-- 执行：psql -U suliang -d mesh_edu -f migrations/add_lab_student_owned.sql   可重复执行
ALTER TABLE lab_experiments ADD COLUMN IF NOT EXISTS owner_student_id BIGINT;                -- 为空 = 公共实验（管理员维护）；有值 = 该学生自建，仅本人可见
CREATE INDEX IF NOT EXISTS idx_lab_experiments_owner ON lab_experiments (owner_student_id, updated_at DESC) WHERE deleted_at IS NULL AND owner_student_id IS NOT NULL;
ALTER TABLE lab_generation_messages ADD COLUMN IF NOT EXISTS student_id BIGINT;              -- 学生发起的对话（额度按学生统计）；管理员发起的为空
CREATE INDEX IF NOT EXISTS idx_lab_gen_msgs_student_quota ON lab_generation_messages (student_id, created_at) WHERE role = 'assistant' AND student_id IS NOT NULL;

-- 自动修复：自检没通过时由页面自动让 AI 修复，这类对话不计入每日额度
ALTER TABLE lab_generation_messages ADD COLUMN IF NOT EXISTS is_fix BOOLEAN NOT NULL DEFAULT FALSE;
