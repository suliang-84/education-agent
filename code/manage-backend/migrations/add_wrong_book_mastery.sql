-- 错题本 P0：掌握概率 + 间隔复习（见 docs/4.架构设计/10_错题本产品设计说明书.md §6、07 §17）
-- 加的都是带默认值 / 可空的列，老代码不受影响；review_status 仍是「待攻克 / 已攻克」的唯一依据，只是改由掌握概率推出。

ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS source_type    VARCHAR(20)  NOT NULL DEFAULT 'training';   -- training / photo / manual（外部录入在 P2 启用）
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS mastery_prob   NUMERIC(4,3) NOT NULL DEFAULT 0.3;          -- 掌握概率 0.05~0.98
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS correct_streak SMALLINT     NOT NULL DEFAULT 0;            -- 连续做对次数
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS review_stage   SMALLINT     NOT NULL DEFAULT 1;            -- 复习轮次 1~6（1/2/4/7/15/30 天）
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS next_review_at TIMESTAMPTZ;                                -- 下次到期；NULL = 6 轮已完成，不在复习队列
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS last_review_at TIMESTAMPTZ;
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS note          TEXT;                                        -- 学生笔记（P1 使用）

-- 存量迁移（只处理还没迁移过的行：next_review_at 为空且 mastery_prob 还是默认值）：
--   已攻克 → 0.85，连对 3 次，复习从第 1 轮开始，aha 之后 1 天到期；
--   待攻克 → 0.3，第 1 轮，从迁移当天算 1 天后到期（不让所有存量错题同一天全部「逾期」）。
UPDATE wrong_answer_records
SET mastery_prob   = CASE WHEN review_status = 'aha_achieved' THEN 0.85 ELSE 0.3 END,
    correct_streak = CASE WHEN review_status = 'aha_achieved' THEN 3 ELSE 0 END,
    review_stage   = 1,
    next_review_at = CASE WHEN review_status = 'aha_achieved' THEN GREATEST(COALESCE(aha_at, NOW()) + INTERVAL '1 day', NOW() + INTERVAL '1 day')
                          ELSE NOW() + INTERVAL '1 day' END
WHERE next_review_at IS NULL AND mastery_prob = 0.3 AND review_status IN ('unreview','reviewing','pending_consolidation','aha_achieved');

CREATE INDEX IF NOT EXISTS idx_wrong_answer_records_next_review ON wrong_answer_records (student_id, next_review_at);

COMMENT ON COLUMN wrong_answer_records.mastery_prob IS '掌握概率；≥ 阈值（默认 0.8）视为已攻克，review_status 由它推出';
