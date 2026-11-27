-- 错题本 P1（后台）：老师批注 / 重点 / 暂停复习 / 错因 + 错因字典
-- 见 docs/4.架构设计/07_产品设计说明书.md §17

ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS teacher_note TEXT;                 -- 老师批注（≤200 字，学生可见）
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS teacher_flag BOOLEAN NOT NULL DEFAULT FALSE;   -- 重点标记（置顶）
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS paused_until TIMESTAMPTZ;           -- 暂停复习到何时；NULL = 未暂停
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS error_cause  VARCHAR(30);          -- 错因代码（wb_error_causes.code）；五力由它推出，不单独存
ALTER TABLE wrong_answer_records ADD COLUMN IF NOT EXISTS updated_by   BIGINT;               -- 最后一次由哪位管理员修改

-- 错因字典：错因 → 五力。power 为 NULL 表示「非能力失分」（如粗心），不计入五力分布
CREATE TABLE IF NOT EXISTS wb_error_causes (
    code         VARCHAR(30)  PRIMARY KEY,
    label        VARCHAR(30)  NOT NULL,
    power        VARCHAR(20),                       -- INSIGHT / CONSTRUCT / DEDUCE / ADAPT / MIGRATE / NULL
    description  TEXT         NOT NULL DEFAULT '',
    sort_order   SMALLINT     NOT NULL DEFAULT 0,
    is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
    updated_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT wb_error_causes_power_check CHECK (power IS NULL OR power IN ('INSIGHT','CONSTRUCT','DEDUCE','ADAPT','MIGRATE'))
);

INSERT INTO wb_error_causes (code, label, power, description, sort_order) VALUES
 ('misread',   '审题遗漏',     'INSIGHT',   '没读懂条件里数量关系的实际含义（如把「多出」读成相加）', 1),
 ('model',     '不会建模',     'CONSTRUCT', '看懂了题，但不知道怎么列式 / 搭关系；概念不清', 2),
 ('reasoning', '推导断裂',     'DEDUCE',    '关系对了，但推导链在某一步断裂、符号或步骤出错', 3),
 ('verify',    '不验证不调整', 'ADAPT',     '算完不回头验证，或发现结果不合理却不会调整策略', 4),
 ('transfer',  '换情境不会',   'MIGRATE',   '做过的原题会，换个情境 / 设问就不会', 5),
 ('careless',  '计算粗心',     NULL,        '抄错数、算错数等粗心失分，不算能力问题', 6)
ON CONFLICT (code) DO NOTHING;

CREATE INDEX IF NOT EXISTS idx_wrong_answer_records_flag ON wrong_answer_records (student_id, teacher_flag) WHERE teacher_flag;
