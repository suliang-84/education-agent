-- 实验中心：AI 创建（docs 12 §8.7 / §15）。一个实验一个生成会话，会话里是管理员与 AI 的全部对话
-- 与设计书的差异：消息表多一个 admin_id（额度按管理员统计，同一实验可能有多位管理员对话）
CREATE TABLE IF NOT EXISTS lab_generation_sessions (
    id                  BIGSERIAL PRIMARY KEY,
    experiment_id       BIGINT      NOT NULL REFERENCES lab_experiments(id),
    created_by          BIGINT      NOT NULL,
    total_input_tokens  BIGINT      NOT NULL DEFAULT 0,
    total_output_tokens BIGINT      NOT NULL DEFAULT 0,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uniq_lab_gen_session_exp ON lab_generation_sessions (experiment_id);

CREATE TABLE IF NOT EXISTS lab_generation_messages (
    id             BIGSERIAL PRIMARY KEY,
    session_id     BIGINT      NOT NULL REFERENCES lab_generation_sessions(id),
    admin_id       BIGINT,
    role           VARCHAR(10) NOT NULL,                    -- user / assistant
    content        TEXT        NOT NULL,
    assumptions    TEXT,                                    -- assistant：AI 声明的公式与假设（审核对照用）
    spec_patch     JSONB,                                   -- assistant：本次改稿的 JSON Patch（整份重写时为空）
    version_id     BIGINT,                                  -- assistant：本次产生的版本
    failed         BOOLEAN     NOT NULL DEFAULT FALSE,      -- assistant：本次生成失败（仍计入额度）
    calls          SMALLINT    NOT NULL DEFAULT 1,          -- assistant：本次实际调用大模型的次数（规格不合格自动重试也算，额度按它统计）
    model          VARCHAR(60),
    input_tokens   INTEGER,
    output_tokens  INTEGER,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_lab_gen_msgs_session ON lab_generation_messages (session_id, id);
CREATE INDEX IF NOT EXISTS idx_lab_gen_msgs_quota ON lab_generation_messages (admin_id, created_at) WHERE role = 'assistant';
