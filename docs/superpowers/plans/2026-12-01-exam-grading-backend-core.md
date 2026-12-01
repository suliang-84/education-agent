# 试卷批改 · 后端核心 Implementation Plan（计划 1/3）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 完成试卷批改的数据层和「识别 / 判分」纯函数核心，并提供一个用真实试卷照片评估质量的验证脚本。

**Architecture:** 三份计划分层交付：**计划 1（本文）= 数据 + 纯函数 + 质量验证**；计划 2 = 服务层与 API（上传、异步识别 / 判分编排、校对、改判、入错题本、列表、后台配置）；计划 3 = 前端四个页面。纯函数不碰数据库和网络，可完整单测；模型只给建议，落库前必须过 `parse_*` 的程序约束。

**Tech Stack:** Python 3.13 · FastAPI · SQLAlchemy 2 async · PostgreSQL · pytest（`uv run pytest`）

**Spec:** `docs/3.需求分析/05_试卷批改模块需求规格说明书.md`、`docs/4.架构设计/13_试卷批改功能设计说明书.md`（§5 数据、§6 AI）、`docs/4.架构设计/05_数据库设计说明书.md` §8.9

## Global Constraints

- 仅学生角度，不考虑家长角色
- 判分完成后不允许再改题干和作答
- 数学符号一律普通文字（x²、≤、1/2），不含 LaTeX 和 `$`（复用 `plain_math.to_plain`）
- 判定值：`correct` / `wrong` / `partial` / `blank` / `unjudged`；客观题（单选、多选、判断、填空）不允许 `partial`
- 正确率 = `(correct + 0.5 × partial) / (题数 − unjudged)`，分母为 0 时为 `None`
- 知识点只能从候选集选，映射不到的放 `unmapped_kps`
- 迁移方式：`code/manage-backend/migrations/*.sql`（psql 执行），不用 Alembic
- 页图存私有目录 `private_uploads/exam_grading/`，沿用 `wrong_files` 签名链接机制
- 改完只跑测试 / 类型检查，不起 vite 预览

## 文件结构

| 文件 | 职责 |
|------|------|
| `migrations/add_exam_grading.sql` | 4 张 `eg_*` 表 + `wb_external_items.eg_question_id` + 配置初始值，可重复执行 |
| `app/models/exam.py` | `EgPaper` / `EgPage` / `EgQuestion` / `EgTask`，并在 `app/models/__init__.py` 导出 |
| `app/services/exam_grading_config.py` | 配置默认值、`merge` / `validate`（纯函数）、`load(db)` |
| `app/services/exam_recognition.py` | 识别提示词、`parse_page`、`merge_pages`（跨页合并）、`cap_questions` |
| `app/services/exam_grading.py` | 判分提示词、`presettle`、`batches`、`parse_batch`、`summarize`、`is_wrong_book_eligible` |
| `app/services/wrong_files.py`（改） | 新增 `EXAM_DIR`，`new_name(ext, directory)`，签名校验接受 `exam_grading/` |
| `app/services/wrong_recognition.py`（改） | 新增公开别名 `extract_json = _extract_json` |
| `scripts/try_exam_grading.py` | 手动脚本：真实照片 → 识别 → 判分 → 打印，评估质量，不读写数据库 |

## 接口（供计划 2 使用）

```python
# exam_grading_config
DEFAULTS: dict; merge(raw) -> dict; validate(cfg) -> None（不合法抛 ValueError）; async load(db) -> dict

# exam_recognition
build_messages(subject, grade, page_no, page_count, image_data_url) -> list[dict]
parse_page(raw, attention_threshold=0.7) -> {"questions": [...], "page_note": str | None}
merge_pages(pages: list[dict]) -> list[dict]   # 每项含 seq_no, page_no, section_title, question_type, stem_text,
                                               #   student_answer, is_blank, has_figure, recog_confidence, needs_check
cap_questions(questions, max_questions) -> (questions, truncated: bool)

# exam_grading
presettle(q) -> dict | None            # 未作答 → blank，含图 → unjudged，其余 None（要送模型）
batches(questions, size=8) -> list[list[dict]]
build_messages(subject, grade, batch, kps: list[tuple[int, str]]) -> list[dict]   # 纯文本
parse_batch(raw, batch, kps, attention_threshold=0.7) -> {seq_no: 定案}
failed_batch_result() -> dict
summarize(results: list[str]) -> {question_count, correct_count, partial_count, wrong_count, blank_count, unjudged_count, accuracy}
is_wrong_book_eligible(result) -> bool
# 「定案」dict 键：result, ai_result, result_source, wrong_reason, reference_answer, analysis,
#                  judge_confidence, knowledge_point_ids, unmapped_kps
```

---

## 状态

下面 6 个任务的代码和测试在起草本计划时已经写完并验证通过（**尚未提交，尚未对本地库执行迁移**）。执行者的工作是：逐项核对、跑验证命令、提交。

### Task 1: 数据层（迁移 + 模型）

**Files:** Create `migrations/add_exam_grading.sql`、`app/models/exam.py`、`tests/test_exam_models.py`；Modify `app/models/__init__.py`

- [x] 迁移 SQL 已在事务里执行并回滚，验证语法正确（4 张表建成，回滚后本地库无 `eg_*`）
- [x] 模型列与迁移 SQL 列一一对应，由 `tests/test_exam_models.py` 自动比对
- [ ] **执行迁移到本地库**：`psql -U suliang -d mesh_edu -f migrations/add_exam_grading.sql`，再 `psql -U suliang -d mesh_edu -c "\dt eg_*"` 应列出 4 张表
- [ ] 提交：`git add migrations/add_exam_grading.sql app/models/exam.py app/models/__init__.py tests/test_exam_models.py && git commit -m "feat(exam): 试卷批改数据表与模型"`

### Task 2: 配置

**Files:** Create `app/services/exam_grading_config.py`、`tests/test_exam_config.py`

- [x] 17 个用例覆盖默认值、合并、各字段边界与非法值（范围同 `06` §9.12）
- [ ] 提交：`git commit -m "feat(exam): 试卷批改配置（默认值、校验、读取）"`

### Task 3: 页图存储（复用错题原图机制）

**Files:** Modify `app/services/wrong_files.py`、`app/services/wrong_recognition.py`；Create `tests/test_wrong_files_exam.py`

- [x] `exam_grading/` 目录可生成文件名、签名、验签；未知目录与路径穿越被拒；原有 `tests/test_wrong_files.py`（13 个用例）仍通过
- [x] `wrong_recognition.extract_json` 公开别名（不改原有逻辑）
- [ ] 提交：`git commit -m "feat(exam): 页图复用错题原图的私有存储与签名链接"`

### Task 4: 识别纯函数

**Files:** Create `app/services/exam_recognition.py`、`tests/test_exam_recognition.py`

- [x] 12 个用例：提示词带图与题型；LaTeX 转普通符号、去题号；作答为空即未作答；低把握标核对；无题干条目丢弃；代码围栏容错；坏输出抛 `ValueError`；跨页成对合并；不成对不合并；截断上限
- [ ] 提交：`git commit -m "feat(exam): 整卷识别的提示词、解析约束与跨页合并"`

### Task 5: 判分纯函数

**Files:** Create `app/services/exam_grading.py`、`tests/test_exam_grading.py`

- [x] 16 个用例：未作答 / 含图不送模型；分批；纯文本提示词；知识点映射；客观题不给部分对、解答题可以；模型给 `blank` 或未知值按无法判定；低把握转无法判定并保留原判定；漏返 / 多返 `seq_no`；LaTeX 转换；坏输出；整批失败定案；正确率公式；入本资格
- [ ] 提交：`git commit -m "feat(exam): 判分的提示词、输出约束与正确率汇总"`

### Task 6: 质量验证脚本

**Files:** Create `scripts/try_exam_grading.py`

- [x] 语法检查通过；用假模型离线跑通「识别 → 合并 → 判分 → 打印」
- [ ] **用真实试卷跑**（需要照片）：`uv run python scripts/try_exam_grading.py --subject 数学 --grade 八年级 --out /tmp/r.json 第1页.jpg 第2页.jpg`
- [ ] 人工对照试卷评估：题目数是否对、作答识别是否准、判对错是否可信、含图题占比；把问题记下来，据此调提示词（`SYSTEM` 常量）后再进入计划 2
- [ ] 提交：`git commit -m "feat(exam): 试卷批改质量验证脚本"`

## 整体验证

```bash
cd code/manage-backend
uv run pytest tests/test_exam_config.py tests/test_exam_models.py tests/test_exam_recognition.py \
  tests/test_exam_grading.py tests/test_wrong_files_exam.py tests/test_wrong_files.py -q
```

预期：全部通过（51 + 13 个）。全量 `uv run pytest -q` 当前有 6 个失败（`test_auth` / `test_core` / `test_health` 的 `KeyError: 'status'`），与本计划无关，是响应格式测试的既有问题。

## 计划 2 预告（本计划通过质量验证后再写）

服务层与 API：`exam_paper.py`（创建 / 列表 / 详情 / 改名 / 删除 / 汇总重算）、`exam_runner.py`（异步识别与判分、并发、超时恢复）、`exam_to_wrong_book.py`（入本适配层，调 `wrong_external.confirm`）、`api/v1/exam_grading.py`、`api/v1/admin/exam_grading.py`；并改 `wrong_cleanup.py` 与 `wrong_files.delete_file`，使 `exam_grading/` 页图不被错题本清理误删。
