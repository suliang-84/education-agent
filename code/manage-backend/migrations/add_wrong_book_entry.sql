-- 错题本 P2（学生 / 家长录入）：学生 / 家长在后台管理系统里自行录入错题，系统分析并给出 AI 解答，录入者自己确认入本
-- 见 docs/4.架构设计/07_产品设计说明书.md §17.2.3（v2.33.0）、05 §8.3 / §8.4
-- 都是带默认值 / 可空的列；老数据不受影响

ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS created_by_role VARCHAR(10) NOT NULL DEFAULT 'STUDENT';   -- 录入者：STUDENT / PARENT（created_by 此后存 students.id，不再是管理员）
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS student_note    VARCHAR(200);                              -- 「我卡在哪一步」
ALTER TABLE wb_external_items ADD COLUMN IF NOT EXISTS ai_solution     JSONB;                                     -- {answer, steps[], pitfalls[], diagnosis, power_view}
ALTER TABLE wb_external_items DROP CONSTRAINT IF EXISTS wb_external_items_status_check;
ALTER TABLE wb_external_items ADD CONSTRAINT wb_external_items_status_check
    CHECK (status IN ('parsing','analyzing','to_confirm','confirmed','failed','removed'));                       -- parsing 识别题干 → analyzing 生成 AI 解答 → to_confirm

ALTER TABLE wb_recognition_tasks ADD COLUMN IF NOT EXISTS stage VARCHAR(20) NOT NULL DEFAULT 'recognize';        -- recognize / analyze

-- 学生 / 家长用手机号 + 短信验证码登录后台（统一登录页的「手机号登录」；早期用途名 PORTAL_LOGIN 已改为 WEB_LOGIN，这里一并迁移旧数据）
ALTER TABLE sms_codes DROP CONSTRAINT IF EXISTS sms_codes_purpose_check;
UPDATE sms_codes SET purpose = 'WEB_LOGIN' WHERE purpose = 'PORTAL_LOGIN';      -- 先放开约束再迁移旧数据，否则新值会被旧约束拒绝
ALTER TABLE sms_codes ADD CONSTRAINT sms_codes_purpose_check
    CHECK (purpose IN ('REGISTER','LOGIN','TWO_FA','BIND_PHONE','WEB_LOGIN'));

-- 未确认的外部题 7 天后清理（应用层定时任务按此索引扫描）
CREATE INDEX IF NOT EXISTS idx_wb_external_items_pending ON wb_external_items (status, updated_at) WHERE status IN ('to_confirm','failed');

-- 复习记录：每次复习 / 举一反三 / 训练里再遇到 / 线下回录的结果（复习执行率、复习后正确率的数据来源）
CREATE TABLE IF NOT EXISTS wb_review_logs (
    id               BIGSERIAL    PRIMARY KEY,
    student_id       BIGINT       NOT NULL REFERENCES students(id),
    wrong_record_id  UUID         NOT NULL REFERENCES wrong_answer_records(id) ON DELETE CASCADE,
    method           VARCHAR(20)  NOT NULL,       -- review（复习页）/ practice（举一反三）/ training（平台训练再遇到）/ paper（线下回录）
    result           VARCHAR(10)  NOT NULL,       -- correct / wrong / unknown
    stage_before     SMALLINT     NOT NULL,
    stage_after      SMALLINT     NOT NULL,
    mastery_before   NUMERIC(4,3) NOT NULL,
    mastery_after    NUMERIC(4,3) NOT NULL,
    operator_admin_id BIGINT,                     -- 线下回录由老师操作时填写；学生自己复习为 NULL
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT wb_review_logs_method_check CHECK (method IN ('review','practice','training','paper')),
    CONSTRAINT wb_review_logs_result_check CHECK (result IN ('correct','wrong','unknown'))
);
CREATE INDEX IF NOT EXISTS idx_wb_review_logs_record  ON wb_review_logs (wrong_record_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_wb_review_logs_student ON wb_review_logs (student_id, created_at DESC);
