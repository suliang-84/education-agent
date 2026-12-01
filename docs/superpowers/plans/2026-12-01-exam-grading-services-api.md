# 试卷批改 · 服务层与接口 Implementation Plan（计划 2/3）

> **状态：任务 1~6 代码与测试全部完成**（试卷批改相关共 131 个用例；全量 `uv run pytest -q` 551 通过 + 6 个既有失败），**尚未提交**。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在计划 1 的纯函数核心之上，实现试卷批改的服务层和 HTTP 接口：上传、异步识别、校对、异步判分、改判与重判、入错题本、试卷列表管理、后台配置。

**Architecture:** 服务层按职责分文件（试卷 CRUD / 异步任务编排 / 校对与改判 / 入本适配），路由层只做参数校验与调用。写操作在请求会话里只 `flush`，由路由 `commit`；后台任务自己开会话，会话工厂可注入，测试时注入「事务回滚」会话，不污染开发库。大模型调用通过 `call` 参数注入，测试用假模型。

**Tech Stack:** FastAPI · SQLAlchemy 2 async · PostgreSQL · pytest-asyncio（`uv run pytest`）

**Spec:** `docs/3.需求分析/05_试卷批改模块需求规格说明书.md`、`docs/4.架构设计/13_试卷批改功能设计说明书.md`（§4 状态机、§7 接口、§8 入本）、`docs/4.架构设计/06_接口设计说明书.md` §6.6 / §9.12（字段与错误码以它为准）

## Global Constraints

- 仅学生：路由统一依赖 `get_current_web_student`（后台学习者端令牌且角色必须是 STUDENT），**不是** `get_current_student`（那是小程序令牌）
- 所有数据按当前学生过滤，不接收 `student_id`；访问不属于自己的试卷一律 404（`EXAM-009`）
- 错误一律 `AppException(msg, http_status, code="EXAM-0xx")`，提示文案与 `06` §6.6.9 一致
- 判分完成后不允许改题干和作答（只有 `to_check` 状态可校对）
- 一次性复制：入本后试卷与错题本互不回写
- 「已入本」= `eg_questions.wrong_record_id` 非空且对应 `wb_external_items.status = 'confirmed'`（被移出错题本即 `removed`，视为未入本）
- 配置读 `exam_grading_config.load(db)`，每次请求读一次
- 页图存 `private_uploads/exam_grading/`，用 `wrong_files.new_name(ext, wrong_files.EXAM_DIR)`；校验类型沿用 `asst_core.sniff_image_type`
- 数学符号一律普通文字（已由计划 1 的 `parse_*` 保证）
- 每日上传份数按北京时间自然日统计，含已删除的试卷
- 同一学生处理中（`recognizing` / `grading`）的试卷最多 2 份同时跑，多出的任务保持 `queued`
- 开发期改 `app/` 会让 uvicorn 热重载；用 `--reload-dir app` 启动（见 README）
- 改完只跑测试 / 类型检查，不起 vite 预览

## 文件结构

| 文件 | 职责 |
|------|------|
| `app/dependencies.py`（改） | 新增 `get_current_web_student` |
| `app/services/exam_paper.py` | 创建（含校验、落盘、限额）、列表、详情、改名、删除、批量删除、汇总重算、归属校验 |
| `app/services/exam_runner.py` | 异步识别 `run_recognition`、异步判分 `run_grading`、超时扫描 `sweep_stuck`、排队放行 |
| `app/services/exam_review.py` | 校对（改 / 增 / 删题、补传页）、确认、重新批改、重试、改判、AI 重判 |
| `app/services/exam_to_wrong_book.py` | 单题 / 批量入错题本（适配层，调 `wrong_external.confirm`） |
| `app/api/v1/exam_grading.py` | 学生端路由（`06` §6.6） |
| `app/api/v1/admin/exam_grading.py` | 后台配置 `GET/PUT /admin/exam-grading/config`（`06` §9.12） |
| `app/main.py`、`app/api/v1/admin/__init__.py`（改） | 注册路由；启动时挂超时扫描循环 |
| `app/services/wrong_files.py`（改） | `delete_file` 遇 `exam_grading/` 页图默认不删（防误删，计划内唯一调用点是错题清理） |
| `app/services/exam_grading_config.py`（改） | 补 `save(db, cfg, admin_id)`（同 `wrong_book_config.save`） |
| `tests/conftest.py`（改） | 新增 `rollback_db` 夹具：事务回滚会话，`commit()` 变保存点 |
| `tests/test_exam_*.py` | 每个服务一个测试文件，使用 `rollback_db` + 假模型 |

## 接口（跨任务约定）

```python
# exam_paper
async def owned_paper(db, paper_id: str, student_id: int, for_update=False) -> EgPaper          # 非本人 / 已删除 → EXAM-009
async def create_paper(db, student: Student, subject_code: str, title: str | None, grade_code: str | None, images: list[bytes]) -> EgPaper
async def list_papers(db, student_id: int, *, subject_code=None, status=None, date_from=None, date_to=None, keyword=None, sort="created_desc", page=1, limit=20) -> dict
async def paper_detail(db, paper: EgPaper) -> dict
async def rename_paper(db, paper_id, student_id, title) -> EgPaper
async def delete_papers(db, student_id: int, ids: list[str]) -> int
async def recompute_summary(db, paper: EgPaper) -> None
# exam_runner（call: async (messages) -> {"text","usage","model"}；session_factory 默认 AsyncSessionLocal）
async def run_recognition(paper_id, call=None, session_factory=None) -> None
async def run_grading(paper_id, call=None, session_factory=None) -> None
async def sweep_stuck(session_factory=None, now=None) -> int
async def release_queue(db, student_id) -> list[tuple[str, str]]        # 返回 [(paper_id, "recognize"|"grade")] 需要启动的任务
# exam_review
async def update_question(db, paper_id, student_id, qid, body) -> EgQuestion
async def add_question(db, paper_id, student_id, body) -> EgQuestion
async def delete_question(db, paper_id, student_id, qid) -> None
async def add_pages(db, student, paper_id, images: list[bytes]) -> EgPaper
async def confirm(db, paper_id, student_id) -> EgPaper
async def regrade(db, paper_id, student_id, keep_overrides: bool) -> EgPaper
async def retry(db, paper_id, student_id) -> EgPaper
async def override(db, paper_id, student_id, qid, result: str) -> dict            # {"question", "summary", "warning"}
async def rejudge(db, paper_id, student_id, qid, student_note: str, call=None) -> dict
# exam_to_wrong_book
async def add_one(db, student, paper_id, qid) -> str                              # wrong_record_id
async def add_many(db, student, paper_id, question_ids: list[str] | None) -> dict  # {"added","skipped","failed"}
```

---

## Task 1: 学生依赖 + 事务回滚测试夹具 ✅（4 个用例）

**Files:** Modify `app/dependencies.py`、`tests/conftest.py`；Test `tests/test_exam_dependency.py`

- [x] 写失败测试：`get_current_web_student` 对 STUDENT 返回 `Student`、对 PARENT 抛 403「试卷批改仅学生使用」（用 `get_current_student_or_parent` 的返回值直接调函数）
- [x] 实现：
```python
async def get_current_web_student(who: tuple[Student, str] = Depends(get_current_student_or_parent)) -> Student:
    """试卷批改只给学生用：后台学习者端令牌里角色必须是 STUDENT（家长暂不支持）"""
    user, role = who
    if role != "STUDENT":
        raise AppException("试卷批改仅学生使用", 403)
    return user
```
- [x] `tests/conftest.py` 新增夹具 `rollback_db`：从 `app.core.database.engine` 取连接，开外层事务，`AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)`，测试结束外层 `rollback`；同时提供 `session_factory` 夹具返回 `lambda: _Ctx(session)`（异步上下文管理器，进入返回同一个 session，退出不关闭），供 `run_*` 注入
- [x] 夹具自测 `tests/test_exam_dependency.py::test_rollback_db_leaves_no_rows`：插入一个 `eg_papers` 并 `commit()`，夹具结束后用新连接查询 `count(*)` 不增加
- [x] 测试夹具需要一个真实学生：`ensure_student(db)` 帮助函数——取 `students` 表里 `user_type='STUDENT'` 的第一个活跃学生（本地库有），没有则插入一个临时学生（在回滚事务内）
- [x] 运行：`uv run pytest tests/test_exam_dependency.py -q`，全部通过

## Task 2: exam_paper —— 创建、列表、详情、改名、删除、汇总 ✅（17 个用例，待提交）

**Files:** Create `app/services/exam_paper.py`；Test `tests/test_exam_paper.py`

**纯函数（先写先测）**
- `check_images(images: list[bytes], max_pages: int, max_mb: int) -> list[str]`：返回扩展名列表；空列表、超页数、超大小、非 jpg/png/webp 抛 `ValueError`（文案同 `EXAM-002`）
- `default_title(subject_name: str, now: datetime) -> str`：`"数学 12-01 试卷"`（北京时间，`BJ` 取自 `wrong_external.BJ`）
- `build_list_filters(...)`：把筛选参数转成 SQL where 片段和参数字典（`status` 逗号分隔、`date_from/to` 按北京时间日、`keyword` 模糊 `title ILIKE`），`sort` 白名单：`created_desc` / `accuracy_asc` / `accuracy_desc`（正确率为空排最后），非法值回退 `created_desc`

**测试用例（`rollback_db` + 本地库真实学生）**
- [x] `check_images`：1 张合法 → `["png"]`；0 张 / 9 张（上限 8）/ 单张 > 8MB / GIF 头都抛 `ValueError`
- [x] `create_paper`：成功 → `EgPaper.status == "recognizing"`、`page_count == 张数`、`EgPage` 页序从 1、`EgTask(stage="recognize", status="queued")` 各一条、文件落在 `private_uploads/exam_grading/` 且 `title` 缺省走 `default_title`
- [x] `create_paper`：配置 `enabled=false` → `EXAM-001`（403）；当日已建满 `daily_upload_limit`（含 `deleted_at` 非空的）→ `EXAM-003`（429）；科目不存在 → 400
- [x] `list_papers`：只返回本人未删除；科目 / 状态（多值）/ 日期 / 关键词筛选；`accuracy_desc` 空值排最后；分页 `total`、`total_pages`；每项含 `in_book_count`、`wrong_total`、`queued`
- [x] `paper_detail`：`to_check` 状态判分字段为 `None`；`grading` 状态 `result` 及汇总均为 `None` 且有 `progress`；`graded` 状态每题带 `can_add_to_wrong_book`、`in_wrong_book`（`wrong_record_id` 对应记录 `confirmed` 时为 `{"record_id"}`，`removed` 时为 `None`）、`rejudge_left`；页图是 `wrong_files` 签名链接
- [x] `owned_paper`：别人的试卷 / 已删除 → `EXAM-009`（404）
- [x] `rename_paper`：空标题 / 超 100 字 → 400；成功更新
- [x] `delete_papers`：只软删本人的，返回删除数；他人 ID 被忽略；已入本的错题记录不受影响
- [x] `recompute_summary`：按题目 `result` 重算 `question_count` 及 5 个计数与 `accuracy`（调用 `exam_grading.summarize`），写回试卷
- [x] 清理：测试里写入的图片文件在 `finally` 删除

**实现要点**
- 落盘写法同 `wrong_external.create_item`：`target = wrong_files.PRIVATE_ROOT / key; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(raw)`
- 每日份数：`SELECT count(*) FROM eg_papers WHERE student_id=:s AND (created_at AT TIME ZONE 'Asia/Shanghai')::date = :d`
- `queued`：该试卷最新任务 `status='queued'`
- [ ] 提交：`git add app/services/exam_paper.py tests/test_exam_paper.py && git commit -m "feat(exam): 试卷创建、列表、详情与汇总"`

## Task 3: exam_runner —— 异步识别与判分 ✅（14 个用例，待提交）

**Files:** Create `app/services/exam_runner.py`；Test `tests/test_exam_runner.py`

**行为**
- `run_recognition(paper_id, call=None, session_factory=None)`：开会话 → 任务置 `running` → 读 `eg_pages` → 每页并发（并发度 3）调用 `exam_recognition.build_messages` + `llm.chat_messages(vision=True, temperature=0)`，`parse_page` → 全部成功后 `merge_pages` + `cap_questions(max_questions)` → 写 `eg_questions`、页 `recognize_status='done'`、试卷 `to_check`、`question_count`、`recognized_at`；所有页都 0 题 → 失败 `no_question`；单页异常 → 该页 `failed`，整份 `failed`（`fail_stage='recognize'`，原因分类：超时 `timeout`、`LLM_API_KEY`/HTTP 异常 `ai_error`、解析失败 `image_unclear`）；任务记录 `model`、token、`cost_ms`；结束后 `release_queue` 并启动放行的任务
- 重试识别：只处理 `recognize_status != 'done'` 的页，已有题目的页不重复识别（`retry` 在 `exam_review`）；追加页（`add_pages`）同理，新页题目接在末尾
- `run_grading(paper_id, call=None, session_factory=None)`：读题目 → `presettle` 定案 → 其余 `batches` 分批（并发度 2）→ `build_messages`（知识点候选用 `wrong_external.kp_candidates`）→ `parse_batch`；某批异常重试 1 次，仍失败整批 `failed_batch_result()`；全部写回 `eg_questions`（`keep_overrides` 时 `result_source='student'` 的题跳过）→ `recompute_summary` → 试卷 `graded`、`graded_at`；整体异常 → `failed`（`fail_stage='grade'`）
- `sweep_stuck(session_factory=None, now=None)`：`recognizing` / `grading` 且 `updated_at` 早于 10 分钟的试卷置 `failed`（原因 `timeout`），返回条数；`app/main.py` 启动时挂循环每 5 分钟扫一次
- `release_queue(db, student_id)`：该学生 `recognizing`/`grading` 且任务 `running` 的少于 2 份时，把最早的 `queued` 任务置为待启动并返回

**测试用例（假模型注入）**
- [x] 识别成功：2 页、假模型返回各 2 题 → 试卷 `to_check`、4 题、`seq_no` 1~4、页状态 `done`、任务 `done` 且有 `model`
- [x] 识别：所有页 0 题 → `failed` / `no_question`；某页返回非 JSON → `failed` / `image_unclear`；假模型抛 `asyncio.TimeoutError` → `timeout`
- [x] 识别：超过 `max_questions` 截断（配置临时设 10）
- [x] 判分成功：混合未作答 / 含图 / 正常题 → 未作答 `blank`、含图 `unjudged`（不调用模型，断言假模型调用次数只覆盖正常题）、汇总正确、试卷 `graded`
- [x] 判分：19 道正常题 → 假模型被调用 3 次（8+8+3）
- [x] 判分：某批第一次抛错第二次成功 → 结果正常；两次都失败 → 该批 `unjudged`，整份仍 `graded`
- [x] `keep_overrides=True`：学生改判过的题不被覆盖
- [x] `sweep_stuck`：11 分钟前的 `grading` 试卷被置 `failed`/`timeout`，9 分钟前的不动
- [x] 排队：同一学生 3 份同时 `recognizing`，第 3 份任务保持 `queued`；前一份完成后 `release_queue` 返回它
- [ ] 提交：`git commit -m "feat(exam): 异步识别与判分编排、超时恢复"`

**实现备注（与上面描述的差异）：** ①`start(paper_id, stage, call, session_factory)` 公开，路由和排队放行都用它；②大模型调用并发、数据库读写顺序（同一会话不能并发）；③重试 / 补传时新题用临时大序号，随后按（页码，原序号）整体重新编号；④跨页合并只在连续页码内发生（`contiguous_runs`）；⑤判分跳过 `result_source='student'` 的题，所以 `keep_overrides=False` 要由 `regrade` 先清掉改判标记；⑥`sweep_stuck` 置失败后会放行同学生排队任务。

## Task 4: exam_review —— 校对、确认、重新批改、重试、改判、AI 重判 ✅（23 个用例，待提交）

**Files:** Create `app/services/exam_review.py`；Test `tests/test_exam_review.py`

**规则（对应 `06` §6.6.4 ~ §6.6.6）**
- `update_question` / `add_question` / `delete_question` / `add_pages`：仅 `to_check`，否则 `EXAM-004`；`update_question` 只认 `stem_text`（非空、≤ 5000 字）、`student_answer`（≤ 5000 字，空串当没填并置 `is_blank=True`）、`question_type`（5 种之一或 `None`）、`is_blank`；`add_question` 超 `max_questions` 抛 `EXAM-002`，支持 `after_seq_no` 插入并整体重新编号；`delete_question` 后重新编号；`add_pages` 受 `max_pages` 限制，页序接末尾，试卷回 `recognizing` 并新建识别任务
- `confirm`：仅 `to_check` 且题数 > 0（否则 `EXAM-008`）→ `grading`、`confirmed_at`、新建判分任务（受排队规则）
- `regrade(keep_overrides)`：仅 `graded` → `grading`；`keep_overrides=False` 时清除学生改判标记
- `retry`：仅 `failed`，按 `fail_stage` 回到 `recognizing` / `grading`，新建任务
- `override`：仅 `graded`；`result` 只能 `correct` / `wrong` / `partial`；客观题给 `partial` → `EXAM-012`；写 `result_source='student'`（`ai_result` 保留），`recompute_summary`；题已入本且改成 `correct` 时返回 `warning`
- `rejudge`：仅 `graded`；`student_note` 必填（`EXAM-010`）；`rejudge_count >= rejudge_limit` → `EXAM-005`；同步调用模型（超时 30 秒），用 `exam_grading.build_messages` + `parse_batch` 处理单题；失败 `EXAM-011` 且不扣次数；成功后更新 `ai_result`、参考答案、解析等，**`result_source='student'` 的题 `result` 保持不变**，否则 `result` 同步更新；`recompute_summary`

**测试用例**
- [x] 非 `to_check` 状态改题干 / 增删题 / 补传页 → `EXAM-004`
- [x] 改题干空串、超长、非法题型 → 400；清空作答自动 `is_blank=True`
- [x] 增题：`after_seq_no` 插入后 `seq_no` 连续；超上限 `EXAM-002`；删题后连续
- [x] `confirm`：0 题 `EXAM-008`；成功后状态 `grading`、有判分任务；重复 confirm → `EXAM-004`
- [x] `regrade` / `retry` 状态校验与状态流转；`keep_overrides` 传递
- [x] `override`：`correct → wrong` 汇总与正确率变化；客观题 `partial` → `EXAM-012`；`unjudged` 自评为 `wrong` 后 `is_wrong_book_eligible`；已入本改 `correct` 返回 `warning`
- [x] `rejudge`：无说明 `EXAM-010`；次数用完 `EXAM-005`；假模型失败 `EXAM-011` 且 `rejudge_count` 不变；成功后 `rejudge_count + 1`；学生改判过的题 `result` 不变、`ai_result` 更新
- [ ] 提交：`git commit -m "feat(exam): 校对、确认、重新批改、改判与 AI 重判"`

**实现备注：** ①新增公共测试工具 `tests/exam_factory.py`（造试卷 / 页图 / 题目、假模型 `Fake`、`graded()`），后续任务复用；②`exam_paper.write_images` 抽出写页图的公共函数；③`retry` 在「一道题都没识别出」时把所有页重置为 pending（否则已识别的页会被跳过）；④补传页的页数上限按「剩余可补页数」校验；⑤改判 / 重判后返回 `{question, summary, warning}`，由 `paper_detail` 取，保证与详情接口口径一致；⑥AI 重判失败（含超时 30 秒）统一为 `EXAM-011`，不扣次数、不改任何数据。

## Task 5: exam_to_wrong_book —— 入错题本适配层 ✅（8 个用例，待提交）

**Files:** Create `app/services/exam_to_wrong_book.py`；Test `tests/test_exam_to_wrong_book.py`

**行为**
- `add_one`：试卷须 `graded`；题目 `exam_grading.is_wrong_book_eligible(result)`，否则 `EXAM-007`；已入本（见 Global Constraints）→ `EXAM-006`；新建 `WbExternalItem`（`source_type='exam'`、`source_note=试卷名`、`stem_text`、`student_answer`、`answer_text=reference_answer`、`solution=analysis`、`question_type`、`knowledge_point_ids`、`unmapped_kps`、`error_cause_mode='unsure'`、`created_by_role='STUDENT'`、`image_path`=所在页图、`status='to_confirm'`、`eg_question_id`），`flush` 后调用 `wrong_external.confirm(db, item.id, student.id)`，回写 `eg_questions.wrong_record_id`，返回 `wrong_record_id`。`confirm` 内的 `wrong_cause_entry` 对 `error_cause_mode='unsure'` 的处理要先读代码确认能在没有 AI 回调时降级（需要读 `wrong_cause_entry.resolve_choice` / `normalize_text`），不能降级则本任务先补降级路径并加测试
- `add_many`：`question_ids` 缺省为全部可入本且未入本的题；逐题 `savepoint`（`async with db.begin_nested()`），`EXAM-006` 计入 `skipped`，其它异常计入 `failed`（文案「错题本暂时无法写入，请稍后重试」），不回滚已成功的题
- 重新入本：旧 `wrong_record_id` 对应的外部题是 `removed` 时允许再次入本，新记录覆盖 `wrong_record_id`

**测试用例**
- [x] 非 `graded` / 答对的题 / 未自评的无法判定题 → `EXAM-007`
- [x] 入本成功：`wrong_answer_records` 新增一条（`source_type='exam'`、`source_module='external'`）、`wb_external_items.status='confirmed'`、`eg_question_id` 正确、`image_path` 是页图；`paper_detail` 里该题 `in_wrong_book` 非空
- [x] 重复入本 `EXAM-006`；错题本里移出（`wrong_actions.remove_item`）后可再次入本
- [x] 批量：默认全部错题；传入含已入本题 → `skipped`；传入答对的题 → `failed`；一题异常不影响其它题（用 monkeypatch 让第二题抛错）
- [ ] 入本后页图**不被删**：改由任务 6 的 `wrong_files.delete_file` 防护测试覆盖（测试里调 `purge_stale` 会真的删开发库里其它过期题的图片文件，不能这么测）
- [ ] 提交：`git commit -m "feat(exam): 试卷题目入错题本（单题与批量）"`

**实现备注：** ①读 `wrong_cause_entry` 确认 `unsure` 模式在 `confirm` 里**不调用 AI**（错因先为空、来源 `ai`，之后由错题本机制补判），不需要降级路径；②给 `WbExternalItem` 模型补 `eg_question_id` 列（迁移早已有）；③前端错题详情读 `ai_solution`（answer / steps / pitfalls / diagnosis / power_view），所以入本时用 `to_ai_solution` 把试卷的参考答案 + 解析 + 判错说明转成该结构，否则详情页看不到解析；④批量入本每题一个保存点，失败题的半成品外部题随保存点回滚，无残留。全量 `uv run pytest -q`：540 通过，仅 6 个既有失败。

## Task 6: 路由、后台配置、清理保护、集成 ✅（14 个用例，待提交）

**Files:** Create `app/api/v1/exam_grading.py`、`app/api/v1/admin/exam_grading.py`；Modify `app/main.py`、`app/api/v1/admin/__init__.py`、`app/services/exam_grading_config.py`、`app/services/wrong_files.py`；Test `tests/test_exam_api.py`、`tests/test_exam_config_save.py`

- [x] `exam_grading_config.save`：`merge` + `validate` + 写 `system_configs`（同 `wrong_book_config.save`，`value_type='json'`）；测试：合法保存后 `load` 读回、非法抛 `ValueError`、不存在行时创建
- [x] 学生路由（`06` §6.6.1 ~ §6.6.7 全部接口，`prefix="/api/v1/exam-grading"`，`tags=["试卷批改（学生）"]`）：创建 / 补传页用 `BackgroundTasks` 在 `commit` 之后启动 `run_recognition`；`confirm` / `regrade` / `retry` 启动 `run_grading` 或 `run_recognition`；任务结束后由 runner 自己调 `release_queue` 启动排队任务；`images` 用 `list[UploadFile] = File(...)`，每张读 `max_image_mb * 1024 * 1024 + 1` 字节以便发现超限
- [x] 后台路由：`GET`（全部管理员）、`PUT`（`get_current_super_admin`），保存后 `audit_service.log(db, admin.id, "EXAM_UPDATE_CONFIG", "config", "exam_grading_config", detail={"before":…, "after":…})`
- [x] `app/main.py` 注册 `exam_grading_router`（`/api/v1/exam-grading`）并在 lifespan 里启动 `sweep_stuck` 每 5 分钟的循环（参考 `_warning_scan_loop` 的写法）；`admin/__init__.py` 注册后台路由
- [x] `wrong_files.delete_file`：`key` 以 `exam_grading/` 开头时直接返回 `False`（不删），并补测试 `tests/test_wrong_files_exam.py::test_delete_file_never_removes_exam_pages`
- [x] API 集成测试（`client` 夹具 + 真实库，用后台登录接口拿学生令牌；若本地没有可登录的学生账号，则用 `create_student_parent_token(student_id, "STUDENT")` 生成令牌——**测试必须清理自己创建的试卷、页图和错题记录**）：
  - 无令牌 401；家长令牌 403；管理员令牌 403
  - 上传 → 列表可见；他人试卷 404；
  - 假模型注入：用 `monkeypatch` 替换 `exam_runner` 里的 `llm.chat_messages`，走完整链路：上传 → 识别（`to_check`）→ 改题 → 确认 → 判分（`graded`）→ 改判 → 入本 → 列表 `in_book_count`；最后删除试卷并清理
  - 后台配置：普通管理员 `PUT` 403，超管 `PUT` 非法值 400、合法值成功并写审计
- [x] 全量回归：`uv run pytest -q`，除 6 个既有的 `KeyError: 'status'` 失败外全部通过
- [ ] 提交：`git commit -m "feat(exam): 试卷批改接口、后台配置与启动时超时扫描"`

**实现备注：** ①API 集成测试把 `get_db` 换成回滚会话（`app.dependency_overrides`），并替换 `exam_runner.start` 为「假模型 + 回滚会话」版本——ASGI 传输会等后台任务跑完，所以一次请求后就能读到识别 / 判分结果，全程不碰开发库；②`delete_file` 对 `exam_grading/` 页图返回 False（错题本原图照常删）；③`exam_review.payload` 公开，路由用它返回「修改后的题目 + 汇总」；④后台 `PUT` 只改传入的项（与当前值合并后整份校验保存），并写 `EXAM_UPDATE_CONFIG` 审计（含 before / after）；⑤`main.py` 新增 `_exam_sweep_loop`（启动 90 秒后，每 5 分钟）；⑥对运行中的后端做了只读验证：学生列表 200、管理员读配置 200、学生访问后台 403、管理员访问学生接口 403。

## 整体验证

```bash
cd code/manage-backend
uv run pytest tests/test_exam_*.py tests/test_wrong_files_exam.py -q
uv run pytest -q          # 允许既有的 6 个失败（test_auth / test_core / test_health 的 KeyError: 'status'）
```

## 计划 3 预告

前端：`api/examGrading.ts`、`types/examGrading.ts`、4 个视图（列表 / 上传 / 校对 / 结果）、4 个组件、路由与侧栏入口（仅 STUDENT 可见）、图标（`SvgIcon`）；以及上传前压缩到长边 2000px。
