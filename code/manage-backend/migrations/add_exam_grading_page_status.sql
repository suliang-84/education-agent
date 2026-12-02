-- 试卷批改：每页独立识别状态（一页失败不影响其它页）
-- 已执行过 add_exam_grading.sql 的库用本脚本升级；新建的库 add_exam_grading.sql 已是最终结构。可重复执行。
-- 执行：psql -U suliang -d mesh_edu -f migrations/add_exam_grading_page_status.sql

ALTER TABLE eg_pages DROP CONSTRAINT IF EXISTS eg_pages_recognize_status_check;
ALTER TABLE eg_pages ADD CONSTRAINT eg_pages_recognize_status_check CHECK (recognize_status IN ('pending', 'running', 'done', 'failed'));
ALTER TABLE eg_pages ADD COLUMN IF NOT EXISTS fail_reason VARCHAR(30);    -- 本页失败原因：image_unclear / no_question / timeout / ai_error / other
ALTER TABLE eg_pages ADD COLUMN IF NOT EXISTS fail_detail VARCHAR(200);
