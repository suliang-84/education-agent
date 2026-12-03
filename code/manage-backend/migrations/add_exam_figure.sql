-- 试卷批改：题图重画（AI 把题目里的几何图 / 简单电路图重画成系统风格，校验通过才展示）
-- 已执行过 add_exam_grading.sql 的库用本脚本升级；新建的库 add_exam_grading.sql 已是最终结构。可重复执行。
-- 执行：psql -U suliang -d mesh_edu -f migrations/add_exam_figure.sql

ALTER TABLE eg_questions ADD COLUMN IF NOT EXISTS figure_status VARCHAR(10) NOT NULL DEFAULT 'none';   -- none / pending / ok / failed
ALTER TABLE eg_questions ADD COLUMN IF NOT EXISTS figure_path   VARCHAR(255);                           -- 重画成功的图（私有存储 key）
ALTER TABLE eg_questions ADD COLUMN IF NOT EXISTS figure_kind   VARCHAR(20);                            -- geometry / circuit / function / 其它
ALTER TABLE eg_questions ADD COLUMN IF NOT EXISTS figure_score  SMALLINT;                               -- 对比校验分 0~10
CREATE INDEX IF NOT EXISTS idx_eg_questions_figure_pending ON eg_questions (updated_at) WHERE figure_status = 'pending';
