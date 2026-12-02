-- 试卷批改：识别后按页码判别页序、按大题和题号整理题目
-- 已执行过 add_exam_grading.sql 的库用本脚本升级；新建的库 add_exam_grading.sql 已是最终结构。可重复执行。
-- 执行：psql -U suliang -d mesh_edu -f migrations/add_exam_grading_page_order.sql

ALTER TABLE eg_pages ADD COLUMN IF NOT EXISTS upload_no SMALLINT;       -- 上传时的第几张（页序调整后 page_no 会变，它不变）
ALTER TABLE eg_pages ADD COLUMN IF NOT EXISTS printed_no SMALLINT;      -- 页上印的页码
ALTER TABLE eg_pages ADD COLUMN IF NOT EXISTS printed_total SMALLINT;   -- 页码里的总页数
ALTER TABLE eg_pages ADD COLUMN IF NOT EXISTS first_q_no INTEGER;       -- 本页第一道题的题号
UPDATE eg_pages SET upload_no = page_no WHERE upload_no IS NULL;        -- 已有的页：上传顺序就是当时的页序
ALTER TABLE eg_questions ADD COLUMN IF NOT EXISTS paper_no VARCHAR(10); -- 试卷上印的题号
