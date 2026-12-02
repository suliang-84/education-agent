# 试卷批改 · 前端 Implementation Plan（计划 3/3）

> **状态：任务 1~8 代码、自动检查全部完成**（前端 141 个测试、`vue-tsc`、`npm run build` 通过）；**人工验收清单**见 `2026-12-02-exam-grading-frontend-checklist.md`，需真实照片和视觉模型，尚未执行。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在后台管理系统（`manage-frontend`）里给学生做「试卷批改」的四个页面：试卷列表、上传、校对、批改结果，并接入路由和侧栏。

**Architecture:** 平铺路由 + 按类型分层（`api/`、`types/`、`views/`、`components/`），与错题本一致。接口走 `api/wrongBook.ts` 导出的 `http`（学习者端令牌、统一解包、401 回登录）。页面逻辑里「可单测的纯函数」（图片缩放尺寸、状态判断、判定元数据、轮询节奏）单独放 `views/exam-grading/` 的 `.ts` 文件并写 vitest；页面和组件靠 `vue-tsc` + `vite build` 验证，再按清单人工走一遍。

**Tech Stack:** Vue 3 `<script setup>` · TypeScript · Element Plus · Pinia · vue-router · axios · dayjs · vitest

**Spec:** `docs/4.架构设计/13_试卷批改功能设计说明书.md` §3（页面设计与线框图）、`docs/4.架构设计/06_接口设计说明书.md` §6.6（字段以它为准）、`docs/3.需求分析/05_试卷批改模块需求规格说明书.md`（FR 编号）、`docs/4.架构设计/08_系统风格设计说明书.md`

## Global Constraints

- **仅学生**：菜单入口和路由都只对 `role === 'STUDENT'` 开放，家长（`PARENT`）看不到、直接访问也被重定向
- **所有图标必须 `<SvgIcon name="xxx" :size="n" />`**，禁止 `<img src="*.svg">` 和内联 `<svg>`；新图标放进 `src/icons/`（项目约定，见记忆 feedback_svg_icon）
- **判定不能只靠颜色**：对 / 错 / 部分对 / 未作答 / 无法判定，每种都要有「图标 + 文字」，颜色只是辅助
- **不要起 vite preview / dev 来「看效果」**（会自动弹浏览器，见记忆 feedback_no_browser_preview）；验证只跑 `npx vue-tsc --noEmit`、`npm run build`、`npm test`
- 沿用错题本的版式和组件：页面根 `page-root`、卡片 `surface wb-pad`、标题 `WbTitle`、标签 `WbTag`、分段 `WbSeg`、标签页 `WbTabs`；公共样式 `import '@/views/wrong-book/wrongBook.css'`；颜色用系统令牌（`--indigo`、`--red`、`--amber`、`--green`、`--text-1/2/3`、`--border`），不写死色值
- 学科常量复用 `views/wrong-book/constants.ts` 的 `SUBJECTS`、`QUESTION_TYPES`
- 接口错误提示已由 `http` 拦截器统一 `ElMessage.error`，页面里只处理「业务上要做点什么」的错误，不重复弹
- 上传前**前端压缩到长边 ≤ 2000px、统一转 jpg**（设计书 §12.1 / 接口 §6.6.1）；后端只认 jpg / png / webp，单张默认 ≤ 8MB、≤ 8 张（`GET /admin/exam-grading/config` 学生无权读，所以前端写死默认值并以接口报错为准）
- 轮询：识别 / 判分中，详情页每 3 秒、列表页每 5 秒（仅当列表里有处理中的试卷）；页面卸载必须清定时器
- 判分完成后不能改题干和作答：结果页的题目只读，只提供「改判」「AI 重判」「入错题本」
- 不改 `AdminLayout.vue` 里现有错题本 / 实验室的入口，只在学习者区新增一组「试卷批改」

## 文件结构

| 文件 | 职责 |
|------|------|
| `src/types/examGrading.ts` | 接口类型（与 06 §6.6 一一对应） |
| `src/api/examGrading.ts` | 接口封装（基于 `http`） |
| `src/views/exam-grading/constants.ts` | 试卷状态、单题判定的文案 / 图标 / 颜色映射、失败原因文案、上传限制默认值 |
| `src/views/exam-grading/examLogic.ts` | 纯函数：`fitSize`、`isProcessing`、`canProofread`、`pollInterval`、`summaryText`、`wrongBookCandidates`、`formatAccuracy` |
| `src/views/exam-grading/useExamPolling.ts` | 组合式函数：满足条件时按间隔轮询，卸载时清理 |
| `src/utils/compressImage.ts` | `compressImage(file, maxEdge, quality)`：缩放并转 jpg |
| `src/views/exam-grading/ExamPaperListView.vue` | 试卷列表（筛选 / 搜索 / 排序 / 分页 / 批量删除 / 重命名 / 重试 / 重新批改） |
| `src/views/exam-grading/ExamUploadView.vue` | 上传（选科目 / 年级 / 名称、选图排序、压缩、提交） |
| `src/views/exam-grading/ExamCheckView.vue` | 校对（识别中 / 失败 / 待校对三种状态；左原图右题目；自动保存；确认并批改） |
| `src/views/exam-grading/ExamResultView.vue` | 批改结果（汇总、筛选、答题卡、逐题卡片、原图对照、改判 / 重判、入本、重新批改；判分中显示进度） |
| `src/views/exam-grading/exam.css` | 本模块样式（`.exam-*`，复用 `wb-*`） |
| `src/components/exam-grading/ExamResultTag.vue` | 判定标签（图标 + 文字 + 颜色） |
| `src/components/exam-grading/ExamQuestionCard.vue` | 结果页单题卡片 |
| `src/components/exam-grading/ExamAnswerSheet.vue` | 答题卡导航 |
| `src/components/exam-grading/ExamImageViewer.vue` | 页图查看（翻页、缩放；校对页和结果页共用） |
| `src/components/exam-grading/ExamImportDialog.vue` | 「全部错题入本」确认框 |
| `src/icons/exam_partial.svg`、`exam_blank.svg` | 新增：部分对、未作答图标（对 / 错 / 未知复用 `check_circle` / `close_circle` / `help`） |
| `src/router/index.ts`（改） | 4 条路由 + 仅学生守卫 |
| `src/layouts/AdminLayout.vue`（改） | 学习者区新增「试卷批改」菜单 |

---

## Task 1: 类型、接口、常量、纯逻辑（含 vitest）✅（16 个新用例；全量 96 通过；vue-tsc 无错误）

**Files:** Create `src/types/examGrading.ts`、`src/api/examGrading.ts`、`src/views/exam-grading/constants.ts`、`src/views/exam-grading/examLogic.ts`、`src/views/exam-grading/examLogic.test.ts`、`src/utils/compressImage.ts`、`src/utils/compressImage.test.ts`

- [x] **类型**：`PaperStatus = 'recognizing'|'to_check'|'grading'|'graded'|'failed'`；`QuestionResult = 'correct'|'wrong'|'partial'|'blank'|'unjudged'`；`FailReason = 'image_unclear'|'no_question'|'timeout'|'ai_error'|'other'`；`PaperListItem`、`PaperListResp`（`list / total / total_pages / page / limit`）、`PaperSummary`、`ExamQuestion`（含 `result / ai_result / result_source / reference_answer / analysis / wrong_reason / knowledge_points / unmapped_knowledge_points / rejudge_left / can_add_to_wrong_book / in_wrong_book`）、`PaperDetail`（含 `progress / pages / questions / summary`）、`OverrideResp = { question, summary, warning }`、`ToBookManyResp = { added, skipped, failed: {question_id, reason}[] }`；字段名和 null 规则与 06 §6.6.2 / §6.6.3 完全一致（判分前 `result` 等为 `null`）
- [x] **接口封装**（`examGradingApi`）：`list(params)`、`detail(id)`、`create(form: FormData)`（`timeout: 90000`）、`rename(id, title)`、`remove(id)`、`batchRemove(ids)`、`retry(id)`、`regrade(id, keepOverrides)`、`confirm(id)`、`addPages(id, form)`（`timeout: 90000`）、`updateQuestion(id, qid, body)`、`addQuestion(id, body)`、`deleteQuestion(id, qid)`、`override(id, qid, result)`、`rejudge(id, qid, note)`（`timeout: 60000`，后端同步调用模型）、`toWrongBook(id, qid)`、`toWrongBookMany(id, questionIds?)`；路径前缀 `/exam-grading`；`http` 从 `@/api/wrongBook` 导入
- [x] **常量**：`PAPER_STATUS = { recognizing: {text:'识别中', color:'var(--indigo)'}, to_check: {text:'待校对', color:'var(--amber)'}, grading: {text:'判分中', color:'var(--indigo)'}, graded: {text:'已批改', color:'var(--green)'}, failed: {text:'失败', color:'var(--red)'} }`；`RESULT_META = { correct: {text:'正确', icon:'check_circle', color:'var(--green)'}, wrong: {text:'错误', icon:'close_circle', color:'var(--red)'}, partial: {text:'部分对', icon:'exam_partial', color:'var(--amber)'}, blank: {text:'未作答', icon:'exam_blank', color:'var(--text-3)'}, unjudged: {text:'无法判定', icon:'help', color:'var(--indigo)'} }`；`FAIL_TEXT`（`image_unclear`「图片不太清楚，换一张更清晰的试试」、`no_question`「没有识别到题目，请确认拍的是已作答的试卷」、`timeout`「处理超时，点重试再来一次」、`ai_error`「AI 服务暂时不可用，请稍后重试」、`other`「处理失败，请重试」）；`UPLOAD_DEFAULTS = { maxPages: 8, maxImageMb: 8, maxEdge: 2000, quality: 0.85 }`
- [x] **写失败测试** `examLogic.test.ts`，覆盖：
  - `fitSize(4000, 3000, 2000) → {w:2000,h:1500}`；`fitSize(1000, 800, 2000)` 不放大；竖图 `fitSize(3000, 4000, 2000) → {w:1500,h:2000}`；边界 `fitSize(2000, 2000, 2000)` 不变；非法（0 / 负数）抛错
  - `isProcessing('recognizing'|'grading') === true`，其余 `false`
  - `canProofread('to_check') === true`，其余 `false`
  - `pollInterval('detail') === 3000`，`pollInterval('list') === 5000`
  - `formatAccuracy(0.771) === '77%'`、`formatAccuracy(1) === '100%'`、`formatAccuracy(null) === '—'`
  - `summaryText({correct_count:18, wrong_count:4, partial_count:1, blank_count:1, unjudged_count:0})` 只列非 0 项：`'对 18 · 错 4 · 部分对 1 · 未答 1'`
  - `wrongBookCandidates(questions)`：只返回 `can_add_to_wrong_book === true` 的题
- [x] 运行 `npm test -- examLogic` 确认失败（函数未定义）
- [x] **实现 `examLogic.ts`** 使测试通过
- [x] **压缩工具** `compressImage(file, maxEdge = 2000, quality = 0.85) → Promise<File>`：用 `createImageBitmap` 读取（失败抛 `Error('无法读取这张图片，请换成 JPG 或 PNG')`），按 `fitSize` 缩放到 canvas，`toBlob('image/jpeg', quality)`，文件名改 `.jpg`；已是 jpg 且尺寸不超且 ≤ 1.5MB 时原样返回（避免二次压缩变糊）。把「是否需要重新编码」的判断拆成纯函数 `needsReencode(file, w, h, maxEdge)` 并写测试（jpg 小图 → false；png → true；超大图 → true；超过 1.5MB 的 jpg → true）；canvas 部分在 vitest（node 环境）里不测，靠人工清单
- [x] 运行 `npm test`（含已有的 labs 测试）全部通过；`npx vue-tsc --noEmit` 无新增错误
- [ ] 提交：`git add src/types/examGrading.ts src/api/examGrading.ts src/views/exam-grading src/utils/compressImage* && git commit -m "feat(exam-ui): 试卷批改前端类型、接口、常量与纯逻辑"`

**实现备注：** ①`compressImage` 的 canvas 部分只能在浏览器里跑，靠 Task 8 人工清单；②`OBJECTIVE_TYPES`、`PAPER_SORTS`、`OverrideResult` 等也一并放进了常量 / 类型，后续页面直接用；③`QuestionUpdateResp` 同时用于校对修改、改判、重判（后端 `payload` 的返回结构）。

## Task 2: 路由、菜单、图标 ✅（vue-tsc 与 build 通过）

**Files:** Modify `src/router/index.ts`、`src/layouts/AdminLayout.vue`；Create `src/icons/exam_partial.svg`、`src/icons/exam_blank.svg`

- [x] **图标**：`exam_partial.svg`（圆环 + 右半实心，对应「半对」）、`exam_blank.svg`（圆环 + 横杠，对应「未作答」），风格与 `check_circle.svg` / `close_circle.svg` 一致（`viewBox="0 0 1024 1024"`，单色，不写死 `fill` 颜色以便跟随 `color`）；菜单入口复用 `wb_doc`
- [x] **路由**（写在错题本路由之后、实验室之前；固定路径在 `:id` 之前）：
  - `exam-grading` → 重定向 `exam-grading/papers`
  - `exam-grading/papers` → `ExamPaperListView`，`meta: { title: '试卷批改', forStudentParent: true, studentOnly: true }`
  - `exam-grading/upload` → `ExamUploadView`，`title: '上传试卷'`
  - `exam-grading/papers/:id` → `ExamResultView`，`title: '批改结果'`
  - `exam-grading/papers/:id/check` → `ExamCheckView`，`title: '校对试卷'`
  - 均 `forStudentParent: true, studentOnly: true`
- [x] **守卫**：在现有 `beforeEach` 里加一条：登录用户角色是 `PARENT` 且 `to.meta.studentOnly` → 重定向 `/wrong-book/mine`（只在学生 / 家长分支里判断，管理员原有的「不能进 forStudentParent 页」规则不变）
- [x] **菜单**：`AdminLayout.vue` 学习者区（`v-if="authStore.isStudentOrParent"` 内）新增分组标签「试卷批改」和一项「我的试卷」（图标 `wb_doc`，链接 `/exam-grading/papers`，激活态 `route.path.startsWith('/exam-grading')`），整组加 `v-if="authStore.user?.role === 'STUDENT'"`
- [x] 验证：`npx vue-tsc --noEmit`；`npm run build`（视图文件此时还不存在，路由用懒加载 `() => import(...)`，所以**本任务要先建 4 个只含占位模板的视图文件**，构建才能通过，后续任务逐个替换）
- [ ] 提交：`git commit -m "feat(exam-ui): 试卷批改路由、仅学生守卫、菜单与图标"`

**实现备注：** ①4 个视图目前是占位模板（`（开发中）`），Task 3~7 逐个替换；②守卫判断用独立的 `isParent()`（读 localStorage 里的角色），管理员原有的规则没动；③菜单整组 `v-if="authStore.user?.role === 'STUDENT'"`；④路由守卫没有单测（需要浏览器环境），由 Task 8 人工清单第 10 条覆盖。

## Task 3: 上传页 ✅（vue-tsc、build 通过；全量 103 个测试通过）

**Files:** Create/Replace `src/views/exam-grading/ExamUploadView.vue`、`src/views/exam-grading/exam.css`

- [x] **版式**（设计书 §3.3）：单个 `surface wb-pad` 卡片；标题 `WbTitle icon="upload" page`；表单：科目 `WbSeg`（`SUBJECTS`）、年级 `el-select`（默认取登录学生档案年级；档案没有则「不选，用我的年级」留空由后端取默认）、试卷名称 `el-input`（选填，maxlength 100，占位「默认：数学 12-01 试卷」）
- [x] **图片区**：`el-upload`（`drag`、`multiple`、`:auto-upload="false"`、`list-type="picture-card"`），`accept="image/jpeg,image/png,image/webp,image/heic"`；右上角 `已选 n / 8`；超过 8 张给提示并忽略多出的；支持**拖动排序**（用原生 HTML5 拖放实现缩略图重排，不新增依赖）与删除、点击预览（`ExamImageViewer` 之前先用 `el-image-viewer`，Task 6 再统一）；提示文案「请按页序拍摄，尽量平整、光线均匀、不要拍到姓名等个人信息」
- [x] **提交**：「开始识别」按钮未选图片时禁用；点击后逐张 `compressImage`（显示「正在处理图片 2/4」进度，任一张失败给出具体文件名和原因并中止），拼 `FormData`（`subject_code`、`grade_code?`、`title?`、`images` 多次追加，**按排序后的顺序**），调用 `examGradingApi.create`，成功后 `router.replace('/exam-grading/papers/${paper_id}/check')`；按钮 `loading` 期间禁用整个表单
- [x] 错误：`EXAM-001`（功能关闭）/ `EXAM-002`（图片不合规）/ `EXAM-003`（今日份数用完）由拦截器统一提示；页面不重复弹
- [x] 验证：`npx vue-tsc --noEmit`、`npm run build`
- [ ] 提交：`git commit -m "feat(exam-ui): 试卷上传页（压缩、排序、提交）"`

**实现备注（与上面描述的差异）：** ①**没有做年级选择**：前端拿不到学生档案年级和年级编码表，不传 `grade_code` 时后端自动取学生档案年级，所以只保留科目和名称；②图片区**不用 `el-upload`**，改成自绘缩略图网格 + 原生 HTML5 拖放（`el-upload` 的列表无法拖动排序），预览用 `el-image-viewer`；③新增纯函数 `isImageFile`、`pickImages`（类型 / 原图 ≤ 40MB / 张数上限）、`moveItem`（拖动排序）并有单测；④样式写在页面的 scoped 样式里，没有用 `exam.css`（上传页独有）；⑤缩略图上的序号、删除钮是叠在照片上的半透明黑底白字，**有意写死色值**（照片底色不定，要保证对比度），Task 8 的色值 grep 要排除 `up__no` / `up__del`；⑥压缩失败会提示是第几张、哪个文件，并中止提交。

## Task 4: 试卷列表页 ✅（vue-tsc、build 通过；全量 113 个测试通过）

**Files:** Replace `src/views/exam-grading/ExamPaperListView.vue`；Create `src/views/exam-grading/useExamPolling.ts`

- [x] **轮询组合式函数** `useExamPolling(fetchFn, shouldPoll: () => boolean, intervalMs)`：`onMounted` 先拉一次；`shouldPoll()` 为真时按间隔再拉，为假时停；`onBeforeUnmount` 清定时器；页面隐藏（`document.hidden`）时暂停，回到前台立即补拉一次；拉取失败不中断轮询（连续失败 3 次后停止并提示「网络不稳定，已暂停刷新」）
- [x] **版式**（设计书 §3.2）：标题 `WbTitle icon="wb_doc" page` + 右侧「上传试卷」主按钮；筛选栏：科目 `el-select`、状态 `el-select multiple`、日期范围 `el-date-picker type="daterange"`（`value-format="YYYY-MM-DD"`）、关键词 `el-input`（回车或 300ms 防抖搜索）、排序 `el-select`（最新上传 / 正确率低到高 / 高到低）
- [x] **表格**（`el-table`，沿用系统表格风格）：勾选列、名称（点击进入）、科目、上传时间（dayjs `MM-DD HH:mm`）、题数、对 / 错 / 部分（`summaryText` 的简版，未批改显示 `—`）、正确率（`formatAccuracy`）、已入本（`in_book_count / wrong_total`，未批改 `—`）、状态（`WbTag` + `PAPER_STATUS`，`recognizing` / `grading` 带 `wb-spin`；`queued` 为真显示「排队中」）、操作
- [x] **操作**：按状态——`graded`「查看」；`to_check`「去校对」；`recognizing` / `grading`「查看进度」；`failed`「重试」（调 `retry` 后刷新，同时在行内显示 `FAIL_TEXT`）；「⋯」下拉：重命名（`ElMessageBox.prompt`）、重新批改（仅 `graded`，确认框里 `el-checkbox` 「保留我改判过的题」默认勾选，调 `regrade`）、删除（`ElMessageBox.confirm`：「删除后已加入错题本的题不受影响」）
- [x] **批量**：选中后底部出现「已选 N 项  [批量删除]」，调 `batchRemove`
- [x] **分页**：`el-pagination`（`page` + `limit`，10 / 20 / 50）；`total_pages` 为 0 时显示空状态：「还没有试卷，上传第一份试卷开始批改」+ 上传按钮
- [x] **轮询**：当前页存在 `recognizing` / `grading` 的试卷时每 5 秒刷新当前页（保持筛选与页码）
- [x] 验证：`npx vue-tsc --noEmit`、`npm run build`
- [ ] 提交：`git commit -m "feat(exam-ui): 试卷列表页与轮询"`

**实现备注：** ①轮询拆成两层：`poller.ts`（纯逻辑：拉完再排下一次不重叠、`shouldPoll` 为假就停、页面隐藏暂停 / 回前台补拉、连续失败 3 次放弃并通知）+ `useExamPolling.ts`（接 Vue 生命周期和 `document.hidden`），核心有 8 个 vitest 用例（假定时器）；②新增纯函数 `paperRoute`（点击试卷该去校对页还是结果页：识别阶段含识别失败 → 校对页；判分阶段含判分失败、已批改 → 结果页）及单测；③列表请求用递增 `reqId` 丢弃过期响应；删除后当前页空了自动退回上一页；关键词 300ms 防抖；④「重新批改」用小对话框 + 「保留我改判过的题」复选框（`ElMessageBox` 不支持复选框）；⑤失败的试卷行内直接显示 `FAIL_TEXT` 和「重试」；⑥排队中（`queued`）显示「排队中」而不是「识别中」。

## Task 5: 页图查看器、判定标签 ✅（vue-tsc 通过；全量 118 个测试通过）

**Files:** Create `src/components/exam-grading/ExamImageViewer.vue`、`src/components/exam-grading/ExamResultTag.vue`；Test（仅类型检查与构建）

- [x] **`ExamResultTag`**：props `result: QuestionResult | null`、`student?: boolean`（学生改判时在标签旁加小字「我改判」，悬停 `title` 显示 AI 原判定文案由父级传入 `aiResult`）；渲染 `WbTag` + `SvgIcon`（`RESULT_META[result].icon`）+ 文字；`result` 为空不渲染
- [x] **`ExamImageViewer`**：props `pages: {page_no, image_url}[]`、`modelValue: number`（当前页号，`v-model`）；顶部「第 n/N 页 ‹ ›」翻页；`wheel`+按钮缩放 50%~300%，拖动平移，双击复位；图片加载失败显示「图片已过期，刷新页面重试」（签名链接 30 分钟有效，见 §6.6.8）并提供刷新按钮 emit `refresh`；键盘 ←/→ 翻页（组件聚焦时）
- [x] 验证：`npx vue-tsc --noEmit`、`npm run build`
- [ ] 提交：`git commit -m "feat(exam-ui): 判定标签与页图查看器"`

**实现备注：** ①新增纯函数 `clampZoom`（50%~300%，非法值回 100%）、`stepPage`（按现有页号翻页，页号可不连续；到头尾不动）及单测；②`ExamImageViewer` 的 `v-model` 是**页号 `page_no`**（不是下标），因为补传、重试后页号可能不连续；换页或图片链接刷新时自动复位缩放并清掉「加载失败」；③两个组件目前还没被页面引用（Task 6、7 才用），所以 `npm run build` 不会编译到它们，类型由 `vue-tsc` 检查；④拖动平移用 Pointer Events + `setPointerCapture`，滚轮缩放用 `@wheel.prevent`。

## Task 6: 校对页 ✅（vue-tsc、build 通过；全量 126 个测试通过）

**Files:** Replace `src/views/exam-grading/ExamCheckView.vue`

- [x] **状态分支**（用 `useExamPolling` 拉 `detail`，间隔 3 秒，`isProcessing(status)` 时继续）：
  - `recognizing`：居中进度卡「正在识别第 x 页…」（后端不返回逐页进度，只显示「正在识别，通常需要 1 分钟左右」+ `wb-spin`），按钮「返回列表」；`queued` 为真时显示「排队中，前面还有试卷在处理」
  - `failed`：失败卡，显示 `FAIL_TEXT[fail_reason]` 与 `fail_detail`，按钮「重试」（`failed` 且 `fail_stage === 'recognize'` → 调 `retry` 后回到轮询）、「返回列表」；`fail_stage === 'grade'` 时提示并跳转到结果页（那里有重试）
  - `graded` / `grading`：`router.replace` 到结果页（校对只能在 `to_check`）
  - `to_check`：显示校对界面
- [x] **校对界面**（设计书 §3.4，左右两栏）：左 `ExamImageViewer`（`v-model` 当前页号）；右侧顶部「识别出 N 题，请核对后确认」+「只看建议核对」`el-switch`；题目列表每题一个卡片：题号 / 大题标题、题型 `el-select`（`QUESTION_TYPES`）、`needs_check` 显示 `WbTag` 琥珀「建议核对」、题干 `el-input type="textarea" autosize`、「我的作答」`el-input`（占位「没写就留空」）、「未作答」`el-checkbox`（勾上清空作答）、「删除」；点击卡片时 `viewer` 跳到该题 `page_no`
- [x] **自动保存**：每题字段改动 800ms 防抖后调 `updateQuestion`（只发改动字段）；保存中底部显示「保存中…」，成功「已自动保存」，失败「保存失败，点这里重试」并保留本地输入；切换题目 / 离开页面前 flush 未发出的保存（`onBeforeRouteLeave` + `beforeunload` 提示）
- [x] **增删题 / 补传**：「＋ 新增一题」（在当前选中题之后插入，调 `addQuestion` 的 `after_seq_no`，弹最简表单：题干必填）、「补传页」（`el-upload` 选图 → 压缩 → `addPages`，成功后状态回 `recognizing`，页面自动进入识别进度）；删除题 `ElMessageBox.confirm`
- [x] **确认**：底部固定栏「返回列表」「确认并批改 →」；题数为 0 禁用并提示；点击 `ElMessageBox.confirm('确认后将开始判分，约需 1 分钟，之后不能再修改题干和作答')` → `confirm` → `router.replace` 到结果页
- [x] 验证：`npx vue-tsc --noEmit`、`npm run build`
- [ ] 提交：`git commit -m "feat(exam-ui): 试卷校对页（识别进度、自动保存、增删题、补传页、确认）"`

**实现备注：** ①自动保存抽成纯逻辑 `autosave.ts`（`createAutoSaver`：同一题的修改合并、800ms 防抖、保存串行、保存中再改则本轮结束后接着存、失败保留补丁并优先新值、`flush` / `retry` / `pending`），8 个 vitest 用例（假定时器）；②题目行只在首次进入待校对（或增删题 / 补传页 / 重试之后）用服务端数据初始化，之后以本地编辑为准，不会被轮询或刷新图片覆盖；增删题 / 补传页前先 `flush` 未保存的修改；③`ExamImageViewer` 的 `v-model` 是页号，点击题目时跳到 `page_no`；④离开页面前 `onBeforeRouteLeave` 先 flush，失败则确认是否丢弃；`beforeunload` 提示；⑤`graded` / `grading` / 判分失败的试卷进入本页会自动 `router.replace` 到结果页；⑥新增一题按当前选中题之后插入（无选中则追加）；⑦确认时再次 flush，失败则阻止确认。

## Task 7: 结果页与组件 ✅（vue-tsc、build 通过；全量 135 个测试通过）

**Files:** Replace `src/views/exam-grading/ExamResultView.vue`；Create `src/components/exam-grading/ExamQuestionCard.vue`、`ExamAnswerSheet.vue`、`ExamImportDialog.vue`

- [x] **状态分支**：`recognizing` / `to_check` / `failed(recognize)` → 跳校对页；`grading`：顶部进度条（`progress.done / total`）+「判分中，约需 1 分钟」，题目列表只显示题干（判定为空），`useExamPolling` 3 秒；`failed(grade)`：失败卡 + 「重试」；`graded`：完整结果
- [x] **顶部汇总**（设计书 §3.5）：试卷名 + 科目 + 「查看原图」按钮（打开 `ExamImageViewer` 抽屉 `AppDrawer` 或 `el-drawer`，定位到当前题所在页）；大号正确率 `formatAccuracy`；各判定计数（`ExamResultTag` 小号 + 数字）；`unjudged_count > 0` 时提示「有 N 题 AI 没把握，请对照参考答案自评」
- [x] **筛选与操作栏**：`WbTabs`：全部 / 仅错题（`wrong`、`partial`、`blank`）/ 无法判定 / 未入本；右侧「全部错题入本」（无候选时禁用，`wrongBookCandidates` 为空）、「重新批改」（`el-popconfirm` + 「保留我的改判」勾选，调 `regrade`）
- [x] **`ExamAnswerSheet`**：左侧格子按题号排列，颜色 + 角标图标区分判定，点击滚动到对应题（`scrollIntoView`）并高亮；当前可视题同步高亮（`IntersectionObserver`）
- [x] **`ExamQuestionCard`**：题号、题型、`ExamResultTag`；题干与「我的作答」（未作答显示「未作答」）；「判错说明」（有则显示）；折叠面板「参考答案与解析」（默认折叠；`unjudged` 默认展开并显示「请对照参考答案自评」）；知识点（`knowledge_points` 的 `WbTag`；`unmapped_knowledge_points` 不展示）；操作区：
  - 「改判」`el-dropdown`：正确 / 错误 / 部分对（客观题隐藏「部分对」，由 `question_type` 判断）；`unjudged` 时换成三个自评按钮；调 `override` 后用响应的 `question` 和 `summary` 原地更新，`warning` 非空时 `ElMessage.warning(warning)`
  - 「我有补充，请 AI 重判」：弹 `ElMessageBox.prompt`（必填，≤ 200 字，占位「如：答案写在草稿区」），调 `rejudge`（按钮 loading，约几秒），显示剩余次数 `rejudge_left`，为 0 时禁用并提示「可以手动改判」；`is_blank` / `has_figure` 的题不显示该按钮
  - 「加入错题本」：`can_add_to_wrong_book` 为真时显示；成功后变为「已入本 · 查看」跳转 `/wrong-book/mine` 并带上 `record_id`（若错题本页不支持按 ID 定位则只跳列表，不新增错题本页功能）；`in_wrong_book` 非空时显示该状态
  - 学生改判过（`result_source === 'student'`）：标签旁「我改判」，悬停提示 AI 原判定
- [x] **`ExamImportDialog`**：「全部错题入本」弹窗，列出 `wrongBookCandidates`（题号 + 题干前 30 字 + 判定标签），默认全选，可取消；底部「确认入本（N 题）」调 `toWrongBookMany(id, ids)`；结果用 `ElMessage` 汇总「新入本 X 题，已在错题本 Y 题」，`failed` 非空时弹出失败列表（题号 + 原因）并保留「重试失败的」按钮；完成后刷新详情
- [x] 验证：`npx vue-tsc --noEmit`、`npm run build`
- [ ] 提交：`git commit -m "feat(exam-ui): 批改结果页（汇总、答题卡、改判、重判、入错题本）"`

**实现备注：** ①页面里的纯判断抽进 `examLogic.ts` 并有单测：`filterQuestions`（全部 / 仅错题 / 无法判定 / 未入本）、`canPartial`（客观题不给「部分对」）、`applyUpdate`（改判 / 重判后用响应里的题目和汇总原地更新，不改原对象）、`importResultText`（批量入本文案）；②`ExamQuestionCard` 只 emit 事件，接口调用和状态更新全在结果页（改判 / 重判用响应原地更新，入本后 `refresh` 保持一致）；③无法判定的题参考答案默认展开并直接给「我做对了 / 我做错了 / 部分对」自评按钮；未作答 / 含图的题不显示 AI 重判；④判分中只显示进度，不展示半成品；答题卡和题目卡在判分中无判定颜色；⑤入本失败的题列在确认框上方，候选列表刷新后仍在，可直接再点确认重试；⑥「已入本 · 查看」只跳转到错题本列表（不改错题本页）；⑦答题卡当前题高亮用 `IntersectionObserver`（`threshold: 0.3`）；⑧识别阶段的试卷进入结果页会自动跳校对页。

## Task 8: 收尾与人工验收清单 ✅（自动检查 + 清单文件已完成；人工验收待做）

**Files:** Modify `src/views/exam-grading/exam.css`（样式收口）；Create `docs/superpowers/plans/2026-12-02-exam-grading-frontend-checklist.md`（可选，把下面清单落成文件）

- [x] 响应式：窗口 ≥ 1280px 下校对页左右两栏；< 1100px 时校对页上下堆叠（原图在上，可折叠）；结果页答题卡在 < 1100px 时收为顶部横条
- [x] 深浅主题：用系统令牌，**不出现写死的色值**（`grep -nE '#[0-9a-fA-F]{3,8}' src/views/exam-grading src/components/exam-grading` 应为空；唯一例外是上传页缩略图上叠在照片上的序号 / 删除钮）
- [x] 无内联 SVG / `<img src="*.svg">`：`grep -rnE '<svg|\.svg' src/views/exam-grading src/components/exam-grading` 应为空
- [x] 全量验证：`npm test`、`npx vue-tsc --noEmit`、`npm run build` 全部通过
- [ ] **人工验收清单**（已落成文件 `2026-12-02-exam-grading-frontend-checklist.md`，需真实照片和视觉模型，**尚未执行**）（需要真实试卷照片和视觉模型；用学生账号登录后台）：
  1. 上传 3 张手机拍的试卷照片（含一张大于 8MB 的原图）→ 自动压缩后提交成功，页序与拖动后的顺序一致
  2. 识别中页面有进度，可「返回列表」，列表里该试卷显示「识别中」并自动变为「待校对」
  3. 校对页：点题目左侧原图跳到对应页；改题干 / 作答自动保存；勾「未作答」清空作答；删一道误识别的题、新增一道遗漏的题；补传 1 页后回到识别中并追加题目
  4. 确认并批改 → 判分进度 → 结果页，汇总数字 = 各判定之和，正确率符合公式
  5. 无法判定的题参考答案默认展开，自评后汇总变化；客观题改判菜单没有「部分对」
  6. 带说明 AI 重判：次数递减，用完后按钮禁用；学生改判过的题重判后结果不变
  7. 单题入错题本 → 按钮变「已入本」；错题本里能找到，来源为「试卷批改」，详情页有解析；在错题本里移出后回到试卷页可再次入本
  8. 「全部错题入本」：弹窗题数正确，取消勾选生效；再点一次提示全部已入本
  9. 列表：科目 / 状态 / 日期 / 关键词筛选、正确率排序、分页、重命名、重新批改（保留 / 不保留改判）、删除 / 批量删除（已入本的错题仍在）
  10. 家长账号登录：侧栏没有「试卷批改」，直接访问 `/exam-grading/papers` 被重定向；管理员同样进不去
  11. 深色 / 浅色主题下各页面可读；判定标签不靠颜色也能区分（可用灰度模式检查）
- [ ] 提交：`git commit -m "feat(exam-ui): 试卷批改前端收尾与验收清单"`


**实现备注：** ①色值 / 内联 SVG / 图标文件存在性不再靠人工 grep，改成自动化测试 `views/exam-grading/styleGuard.test.ts`（6 个用例）；已用临时塞入违规的方式验证它能抓到三类问题；②响应式在各页面的样式里已有断点（校对页、结果页 ≤ 1100px 单列），没有额外改动，实际效果靠清单第 6 节；③人工清单扩充到 7 节，增加了权限与限制、入错题本边界和质量评估。

## 整体验证

```bash
cd code/manage-frontend
npm test                    # vitest：examLogic、compressImage、既有 labs 测试
npx vue-tsc --noEmit        # 类型检查
npm run build               # 构建（不要 npm run dev / preview）
```

---

## 后续优化记录

### 2026-12-02 列表页、上传页对齐现有页面风格

- **试卷列表页**参考「测试题管理」：顶部 `inner-toolbar`（搜索 / 科目 / 状态 / 日期 / 排序在左，批量删除和「上传试卷」在右，控件 `size="small"`）；表格卡片 `surface surface--table` 铺满、`.paginator` 固定在底部（`background size="small"`，布局 `total, ->, prev, pager, next, sizes`）；**展开行**显示各判定题数、错题与入本情况、失败原因、上传 / 批改时间；状态用「图标 + 文字同色」（处理中是转圈）；操作列改为**图标按钮 + 悬停提示**（查看 / 重试 / 重新批改 / 重命名 / 删除），不再用「更多」下拉；去掉了页面大标题和副标题。
- **上传页**参考「错题录入」：左右双栏——左侧表单卡片（学科分段选择、试卷名称带「期中试卷 / 月考…」快捷选择、**图片区是撑满剩余高度的虚线框**，空时是大的上传提示，有图时是缩略图网格 + 「继续添加」）、底部「小提示」与主按钮同一行；右侧「**我的试卷**」最近 20 份（状态标签、学科、名称、批改后显示正确率、失败原因与重试、点击进入对应页面，带「全部 / 进行中 / 待校对 / 失败」切换，有处理中的每 5 秒刷新，没有试卷时整块不显示）。
- `PAPER_STATUS` 新增 `icon` 字段；缩略图序号 / 删除钮的类名改为 `.thumb__no` / `.thumb__del`（`styleGuard.test.ts` 同步）；`styleGuard` 增加对试卷状态图标和变量绑定图标名的存在性检查。
- 未改动：校对页、结果页、后端。

### 2026-12-02 后台配置页（补齐需求 FR-7.1）

- 新增管理端页面 `views/exam-grading/ExamGradingConfigView.vue`（风格沿用错题本配置页）、`api/examGradingConfig.ts`，路由 `/exam-grading/config`（不带 `forStudentParent`，学生 / 家长进不去），侧栏管理员区新增「试卷批改配置」。
- 分两组：**上传与限额**（总开关、每人每日份数、最多页数、单张大小、最多题数）和 **AI 批改**（每题重判次数、低把握阈值、识别时是否启用长思考）；读取对全部管理员开放，修改仅超级管理员（其他人只读提示）；「恢复默认值」只改页面上的数值，保存后才生效。
- 配套后端：新增配置项 `recognize_thinking`（默认开），`GET /admin/exam-grading/config` 改为返回 `{config, defaults}`；见 `06` §9.12。

### 2026-12-02 校对页顶部对齐其他页面

- 校对页去掉页面大标题「校对试卷」和副标题（试卷名 · 科目），改成同「新增测试题」页的**顶部操作栏**：左上「← 返回」，右上依次是自动保存状态和「确认并批改 →」；原来的底部栏取消，失败卡里重复的「返回列表」按钮也去掉。右侧面板内的「识别出 N 题，请核对」和操作提示保持不变。

### 2026-12-02 识别按页独立 + 校对页展示每页状态（问题：7 张图里 1 张失败，整份「识别失败」）

- **根因：** 7 页里 6 页其实已识别成功（26 道题已落库），只有第 2 页因模型返回坏格式失败；但旧设计「任一页失败整份转 failed」，校对页直接显示失败卡片、把已识别的题藏了；失败原因还被误报成「图片不清楚」。
- **后端：** 每页独立状态（`pending → running → done / failed`）和失败原因，识别完立刻落库；格式异常 / 输出被截断自动重试一次；有题目就进待校对，失败页可单独重试（`POST /papers/{id}/pages/retry`）；只有所有页都失败或一道题都没有才整份失败。迁移 `add_exam_grading_page_status.sql`。
- **前端：** 新增 `components/exam-grading/ExamPageGrid.vue`——把各页缩略图排列开，每张图上有页码、状态标识（等待中 / 识别中转圈 / 已识别 · N 题 / 识别失败）和底部进度条（识别中为流动条，已识别绿色满格，失败红色满格），失败页下方显示原因和「重试这一页」。识别中：整页显示「已处理 x/y 页」总进度 + 缩略图网格；待校对：左侧大图下方是缩略图条（点击切换大图），右侧有失败页提示条和「全部重试」；确认并批改时提示失败页不会被批改。新增纯函数 `recognizeProgress` / `pageLabel` / `failedPageNos` 及单测。
- **真实环境验证：** 对那份真实失败试卷点「重试」，只重新识别第 2 页（约 73 秒，5 道题），其它页没动，试卷从失败变为待校对，共 31 题。

### 2026-12-02 带图判题开关（后台配置页）

- 后台配置页「AI 批改」分组新增「带图判题」开关（`figure_grading`，默认开），说明含代价（含图页判分约 20~60 秒、更费 token）和画图题限制；`api/examGradingConfig.ts` 同步字段。前端其它页面不用改——含图题的判定直接体现在结果页的判定标签上。

