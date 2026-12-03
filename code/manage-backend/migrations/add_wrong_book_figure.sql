-- 错题本：外部错题的题图重画（和试卷批改同一套：AI 把几何图 / 简单电路图重画成系统风格，校验通过才展示）
-- 执行：psql -U suliang -d mesh_edu -f migrations/add_wrong_book_figure.sql   可重复执行

ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS has_figure    BOOLEAN NOT NULL DEFAULT FALSE;   -- 识别时判断题目是否带图
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS figure_status VARCHAR(10) NOT NULL DEFAULT 'none'; -- none / pending / ok / failed
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS figure_path   VARCHAR(255);                         -- 重画成功的图（私有存储 key）
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS figure_kind   VARCHAR(20);                          -- geometry / circuit / function / 其它
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS figure_score  SMALLINT;                             -- 对比校验分 0~10
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS figure_at     TIMESTAMPTZ;                          -- 进入 pending 的时间（巡检用）
CREATE INDEX IF NOT EXISTS idx_wb_external_figure_pending ON wb_external_items (figure_at) WHERE figure_status = 'pending';

-- 题库题目（新增训练题）：上传图片识别时一并重画的配图
ALTER TABLE questions ADD COLUMN IF NOT EXISTS figure_path VARCHAR(255);
ALTER TABLE questions ADD COLUMN IF NOT EXISTS figure_kind VARCHAR(20);
