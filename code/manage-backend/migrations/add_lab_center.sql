-- 实验中心：实验目录 + 实验版本（docs 12 §8.1 / §8.7，本期只建管理需要的两张表；AI 创建相关的会话 / 消息表下一轮再建）
-- 与设计书的差异：年级先存文字（grade），不用 grade_ids；知识点沿用规格里的 suggested_kps 文字；状态多一个 approved（审核通过、待启用）
CREATE TABLE IF NOT EXISTS lab_experiments (
    id                   BIGSERIAL PRIMARY KEY,
    code                 VARCHAR(40)  NOT NULL,                 -- 稳定标识，如 spring-oscillator（唯一，取自规格 meta.code）
    name                 VARCHAR(60)  NOT NULL,
    subject_id           INTEGER      NOT NULL REFERENCES subjects(id),
    grade                VARCHAR(20),
    summary              VARCHAR(120) NOT NULL DEFAULT '',
    status               VARCHAR(10)  NOT NULL DEFAULT 'draft', -- draft 草稿 / in_review 待审核 / approved 已通过待启用 / published 已启用 / offline 已停用
    current_version_id   BIGINT,                                -- 最新工作版本（逻辑外键）
    published_version_id BIGINT,                                -- 学生可见的版本（逻辑外键）
    sort_order           INTEGER      NOT NULL DEFAULT 100,
    created_by           BIGINT,
    updated_by           BIGINT,
    created_at           TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at           TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at           TIMESTAMPTZ,
    CONSTRAINT lab_experiments_status_check CHECK (status IN ('draft', 'in_review', 'approved', 'published', 'offline'))
);
CREATE UNIQUE INDEX IF NOT EXISTS uniq_lab_experiments_code ON lab_experiments (code) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_lab_experiments_list ON lab_experiments (status, subject_id, sort_order) WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS lab_experiment_versions (
    id             BIGSERIAL PRIMARY KEY,
    experiment_id  BIGINT      NOT NULL REFERENCES lab_experiments(id),
    version_no     INTEGER     NOT NULL,
    schema_version VARCHAR(10) NOT NULL,
    spec           JSONB       NOT NULL,                        -- 实验规格，写入后不可变
    change_note    VARCHAR(200),
    check_status   VARCHAR(10) NOT NULL DEFAULT 'none',         -- none / pass / fail（框架自检结果，由前端自检后提交）
    check_report   JSONB,
    review_status  VARCHAR(10) NOT NULL DEFAULT 'none',         -- none / pending / approved / rejected
    reviewed_by    BIGINT,
    reviewed_at    TIMESTAMPTZ,
    review_note    VARCHAR(500),
    created_by     BIGINT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (experiment_id, version_no),
    CONSTRAINT lab_versions_check_status CHECK (check_status IN ('none', 'pass', 'fail')),
    CONSTRAINT lab_versions_review_status CHECK (review_status IN ('none', 'pending', 'approved', 'rejected'))
);
CREATE INDEX IF NOT EXISTS idx_lab_versions_review ON lab_experiment_versions (review_status, created_at DESC);
