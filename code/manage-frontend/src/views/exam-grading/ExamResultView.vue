<template>
  <div class="page-root wb-stack">
    <!-- 顶部操作栏：返回统一在左上角，页面不再放大标题 -->
    <div class="chk-topbar">
      <el-button @click="router.push('/exam-grading/papers')">← 返回</el-button>
      <div style="flex: 1" />
      <el-button v-if="detail?.pages.length" @click="openPage()">查看原图</el-button>
      <template v-if="detail?.status === 'graded'">
        <el-button @click="regrade.visible = true">重新批改</el-button>
        <el-button :disabled="!candidates.length" type="primary" @click="importVisible = true">全部错题入本<span v-if="candidates.length">（{{ candidates.length }}）</span></el-button>
      </template>
    </div>

    <div v-if="!detail" class="surface wb-pad" v-loading="true" style="min-height: 140px" />

    <!-- 判分失败 -->
    <div v-else-if="detail.status === 'failed'" class="surface wb-pad state">
      <h3 class="state__bad">判分失败</h3>
      <p>{{ FAIL_TEXT[(detail.fail_reason ?? 'other') as FailReason] }}</p>
      <div class="wb-row" style="justify-content: center">
        <el-button type="primary" :loading="retrying" @click="retry">重试</el-button>
        <el-button @click="router.push('/exam-grading/papers')">返回列表</el-button>
      </div>
    </div>

    <template v-else>
      <!-- 判分中：只显示进度，不展示半成品 -->
      <div v-if="detail.status === 'grading'" class="surface wb-pad grading">
        <div class="wb-row"><span class="wb-spin" /><b>{{ detail.queued ? '排队中，前面还有试卷在处理' : '正在判分' }}</b>
          <span class="wb-muted wb-sp wb-mono">{{ detail.progress.done }} / {{ detail.progress.total }}</span></div>
        <el-progress :percentage="progressPct" :show-text="false" :stroke-width="6" style="margin-top: 10px" />
        <div class="wb-muted" style="margin-top: 8px; font-size: 12.5px">判分约需 1 分钟，全部判完后才会显示结果，可以先离开。</div>
      </div>

      <!-- 汇总：一行展示 —— 正确率圆环 | 共 N 题 + 判定占比条 | 各判定计数 | 错题入本情况 -->
      <div v-else class="surface sum">
        <div class="sum__acc">
          <b class="wb-mono">{{ formatAccuracy(detail.summary.accuracy) }}</b>
          <span class="sum__acct">正确率
            <el-tooltip v-if="detail.summary.unjudged_count" placement="bottom" :content="`有 ${detail.summary.unjudged_count} 题 AI 没把握，请对照参考答案自评；正确率不含这些题`">
              <span class="sum__tip"><SvgIcon name="help" :size="13" /></span>
            </el-tooltip>
          </span>
        </div>

        <div class="sum__mid">
          <div class="sum__bar" role="img" :aria-label="`共 ${detail.summary.question_count} 题的判定分布`">
            <i v-for="c in segments" :key="c.key" :style="{ flex: c.n, '--c': RESULT_META[c.key].color }" :title="`${RESULT_META[c.key].text} ${c.n} 题`" />
          </div>
        </div>

        <div class="sum__tiles">
          <span class="sum__total">共 <b class="wb-mono">{{ detail.summary.question_count }}</b> 题</span>
          <span v-for="c in COUNTS" :key="c.key" class="sum__tile" :class="{ 'is-zero': !detail.summary[c.field] }" :style="{ '--c': RESULT_META[c.key].color }">
            <SvgIcon :name="RESULT_META[c.key].icon" :size="13" />{{ RESULT_META[c.key].text }}<b class="wb-mono">{{ detail.summary[c.field] ?? 0 }}</b>
          </span>
        </div>

        <div class="sum__book" :title="`已加入错题本 ${detail.summary.in_book_count ?? 0} 道，共 ${detail.summary.wrong_total ?? 0} 道错题`">
          <span>错题本</span><b class="wb-mono">{{ detail.summary.in_book_count ?? 0 }}<em> / {{ detail.summary.wrong_total ?? 0 }}</em></b>
          <div class="sum__bookbar"><i :style="{ width: bookPct + '%' }" /></div>
        </div>
      </div>

      <!-- 有页识别失败：其余题目已经批改，失败页的题目没有被批改，可以重试这一页 -->
      <div v-if="failedNos.length" class="wb-callout notice" style="--c: var(--amber)">
        <b>{{ failedNos.length }} 页识别失败</b>
        <span>第 {{ failedNos.join('、') }} 页没有识别出来，这些页的题目还没有批改。重试成功后会自动批改新增的题目。</span>
        <el-button size="small" :loading="retryingPages" @click="onRetryPages">重试失败的页</el-button>
      </div>

      <!-- 筛选与操作 -->
      <div class="wb-row wb-wrap tools">
        <WbTabs v-model="filter" :options="filterOptions" />
      </div>

      <div class="res">
        <aside class="surface wb-pad res__sheet">
          <ExamAnswerSheet :questions="detail.questions" :active-id="activeId" :graded="detail.status === 'graded'" :labels="labels" @select="jumpTo" />
        </aside>
        <div ref="listEl" class="res__list">
          <el-empty v-if="!shown.length" description="没有符合条件的题" :image-size="48" />
          <template v-for="g in groups" :key="g.title ?? '_none'">
            <div v-if="g.title" class="sec"><b>{{ g.title }}</b><span class="wb-muted">共 {{ g.items.length }} 题</span></div>
            <ExamQuestionCard v-for="q in g.items" :key="q.id" :q="q" :label="labels[q.id]" :figure-redraw="detail?.figure_redraw" :active="q.id === activeId" :busy="busy[q.id] ?? null" :figure-grading="detail.figure_grading"
                              @override="onOverride" @rejudge="onRejudge" @correct="openCorrect" @add-book="onAddBook" @open-book="openBook" @view-page="(x) => openPage(x.page_no)" @redraw-figure="onRedrawFigure" />
          </template>
        </div>
      </div>
    </template>

    <el-drawer v-model="drawer" title="试卷原图" size="min(560px, 92vw)" append-to-body>
      <ExamImageViewer v-if="detail" v-model="pageNo" :pages="detail.pages" @refresh="refresh" />
    </el-drawer>

    <ExamImportDialog v-model="importVisible" :candidates="candidates" :loading="importing" :failed="importFailed" :labels="labels" @confirm="doImport" />

    <el-dialog v-model="regrade.visible" title="重新批改" width="420px" align-center>
      <p class="wb-sub" style="margin: 0 0 12px">让 AI 重新判一遍分，大约需要 1 分钟。已加入错题本的题不受影响。</p>
      <el-checkbox v-model="regrade.keep">保留我改判过的题</el-checkbox>
      <template #footer>
        <el-button @click="regrade.visible = false">取消</el-button>
        <el-button type="primary" :loading="regrade.loading" @click="doRegrade">开始重新批改</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="fix.visible" title="修正识别内容" width="560px" align-center>
      <p class="wb-sub" style="margin: 0 0 12px">照着试卷改正 AI 识别错的地方，保存后 AI 会按改后的内容重判这一题（占用 1 次重判），之前的手动改判会被覆盖。</p>
      <el-form label-position="top">
        <el-form-item label="题干"><el-input v-model="fix.stem" type="textarea" :rows="4" maxlength="2000" show-word-limit /></el-form-item>
        <el-form-item label="题型">
          <el-select v-model="fix.type" clearable placeholder="不确定可不选" style="width: 100%">
            <el-option v-for="(label, key) in QUESTION_TYPES" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="我的作答">
          <el-checkbox v-model="fix.blank">这题我没作答</el-checkbox>
          <el-input v-if="!fix.blank" v-model="fix.answer" type="textarea" :rows="3" maxlength="2000" show-word-limit style="margin-top: 6px" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="fix.visible = false">取消</el-button>
        <el-button type="primary" @click="submitCorrect">保存并重判</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import WbTabs from '@/components/wrong-book/WbTabs.vue'
import ExamAnswerSheet from '@/components/exam-grading/ExamAnswerSheet.vue'
import ExamQuestionCard from '@/components/exam-grading/ExamQuestionCard.vue'
import ExamImageViewer from '@/components/exam-grading/ExamImageViewer.vue'
import ExamImportDialog from '@/components/exam-grading/ExamImportDialog.vue'
import { examGradingApi } from '@/api/examGrading'
import type { ExamQuestion, FailReason, OverrideResult, PaperDetail, PaperSummary, QuestionResult } from '@/types/examGrading'
import { FAIL_TEXT, RESULT_META } from './constants'
import { QUESTION_TYPES } from '@/views/wrong-book/constants'
import { applyUpdate, displayLabels, failedPageNos, filterQuestions, formatAccuracy, groupBySection, hasPendingFigures, importResultText, isProcessing, keepFigureUrls, paperRoute, pollInterval, wrongBookCandidates, type QuestionFilter } from './examLogic'
import { useExamPolling } from './useExamPolling'
import '@/views/wrong-book/wrongBook.css'

const route = useRoute()
const router = useRouter()
const paperId = route.params.id as string

const detail = ref<PaperDetail | null>(null)
const filter = ref<QuestionFilter>('all')
const activeId = ref<string | null>(null)
const listEl = ref<HTMLElement | null>(null)
const busy = reactive<Record<string, 'override' | 'rejudge' | 'correct' | 'book' | null>>({})
const retrying = ref(false)
const drawer = ref(false)
const pageNo = ref(1)
const importVisible = ref(false)
const importing = ref(false)
const importFailed = ref<{ question_id: string; reason: string }[]>([])
const fix = reactive({ visible: false, q: null as ExamQuestion | null, stem: '', answer: '', type: '' as string, blank: false })
const regrade = reactive({ visible: false, keep: true, loading: false })

const COUNTS: { key: QuestionResult; field: keyof PaperSummary }[] = [
  { key: 'correct', field: 'correct_count' }, { key: 'wrong', field: 'wrong_count' }, { key: 'partial', field: 'partial_count' },
  { key: 'blank', field: 'blank_count' }, { key: 'unjudged', field: 'unjudged_count' },
]

async function load() {
  const d = await examGradingApi.detail(paperId)
  // 还在识别 / 待校对 / 识别失败：去校对页
  if (d.status === 'recognizing' || d.status === 'to_check' || (d.status === 'failed' && d.fail_stage !== 'grade')) {
    router.replace(paperRoute(d))
    return
  }
  d.questions = keepFigureUrls(detail.value?.questions, d.questions)
  detail.value = d
}
const { refresh } = useExamPolling(load, () => !!detail.value && (isProcessing(detail.value.status) || hasPendingFigures(detail.value.questions)), pollInterval('detail'))

const questions = computed(() => detail.value?.questions ?? [])
const shown = computed(() => filterQuestions(questions.value, filter.value))
const groups = computed(() => groupBySection(shown.value))                 // 按试卷上的大题分组显示
const labels = computed(() => displayLabels(questions.value))                // 试卷原题号可靠就显示原题号
const failedNos = computed(() => failedPageNos(detail.value?.pages ?? []))
const candidates = computed(() => wrongBookCandidates(questions.value))
/** 判定分布条：只画有题的判定，按题数占比分宽度 */
const segments = computed(() => COUNTS.map((c) => ({ key: c.key, n: Number(detail.value?.summary[c.field] ?? 0) })).filter((c) => c.n > 0))
const bookPct = computed(() => { const t = detail.value?.summary.wrong_total ?? 0; return t ? Math.round(((detail.value?.summary.in_book_count ?? 0) / t) * 100) : 0 })
const progressPct = computed(() => (detail.value?.progress.total ? Math.round((detail.value.progress.done / detail.value.progress.total) * 100) : 0))
const filterOptions = computed(() => {
  const n = (f: QuestionFilter) => filterQuestions(questions.value, f).length
  const opts: { label: string; value: QuestionFilter }[] = [{ label: `全部 ${questions.value.length}`, value: 'all' }]
  if (detail.value?.status === 'graded') {
    opts.push({ label: `仅错题 ${n('wrong')}`, value: 'wrong' })
    if (n('unjudged')) opts.push({ label: `无法判定 ${n('unjudged')}`, value: 'unjudged' })
    opts.push({ label: `未入本 ${n('unbooked')}`, value: 'unbooked' })
  }
  return opts
})
watch(filterOptions, (o) => { if (!o.some((x) => x.value === filter.value)) filter.value = 'all' })

// ── 原图 ──
function openPage(no?: number | null) {
  const pages = detail.value?.pages ?? []
  pageNo.value = no && pages.some((p) => p.page_no === no) ? no : pages[0]?.page_no ?? 1
  drawer.value = true
}

// ── 答题卡：跳转 + 当前可视题高亮 ──
function jumpTo(q: ExamQuestion) {
  if (filter.value !== 'all' && !shown.value.some((x) => x.id === q.id)) filter.value = 'all'
  activeId.value = q.id
  nextTick(() => document.getElementById(`q-${q.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}
let observer: IntersectionObserver | undefined
const visible = new Set<string>()
function observe() {
  observer?.disconnect()
  visible.clear()
  observer = new IntersectionObserver((entries) => {
    for (const e of entries) {
      const id = (e.target as HTMLElement).id.slice(2)
      if (e.isIntersecting) visible.add(id)
      else visible.delete(id)
    }
    const first = shown.value.find((q) => visible.has(q.id))
    if (first) activeId.value = first.id
  }, { root: listEl.value, threshold: 0.3 })     // 题目列表是自己滚动的容器，要以它为视口
  shown.value.forEach((q) => { const el = document.getElementById(`q-${q.id}`); if (el) observer!.observe(el) })
}
watch(shown, async () => { await nextTick(); observe() }, { flush: 'post' })
onBeforeUnmount(() => observer?.disconnect())

// ── 改判 / 重判 / 入本 ──
function applyResp(resp: Awaited<ReturnType<typeof examGradingApi.override>>) {
  if (!detail.value) return
  const { questions: qs, summary } = applyUpdate(detail.value, resp)
  detail.value = { ...detail.value, questions: qs, summary }
  if (resp.warning) ElMessage.warning(resp.warning)
}

async function onOverride(q: ExamQuestion, result: OverrideResult) {
  busy[q.id] = 'override'
  try { applyResp(await examGradingApi.override(paperId, q.id, result)) } catch { /* 拦截器已提示 */ } finally { busy[q.id] = null }
}

async function onRejudge(q: ExamQuestion) {
  let note: string
  try {
    const r = await ElMessageBox.prompt('写下你想让 AI 注意的地方，它会结合这些说明重新判这道题。', 'AI 重判', {
      inputPlaceholder: '如：答案写在草稿区、第二步我是这样想的…', confirmButtonText: '重判', cancelButtonText: '取消',
      inputValidator: (v: string) => (!v?.trim() ? '请先写下补充说明' : v.trim().length > 200 ? '不能超过 200 字' : true),
    })
    note = r.value.trim()
  } catch { return }
  busy[q.id] = 'rejudge'
  try {
    applyResp(await examGradingApi.rejudge(paperId, q.id, note))
    ElMessage.success('AI 已重新判定')
  } catch { /* 拦截器已提示 */ } finally { busy[q.id] = null }
}

async function onRedrawFigure(q: ExamQuestion) {
  try {
    await examGradingApi.redrawFigures(paperId, [q.id])
    await refresh()                                           // 题图变成「生成中」，之后由轮询刷新
  } catch { /* 拦截器已提示 */ }
}

function openCorrect(q: ExamQuestion) {
  Object.assign(fix, { visible: true, q, stem: q.stem_text || '', answer: q.student_answer || '', type: q.question_type || '', blank: !!q.is_blank })
}
async function submitCorrect() {
  const q = fix.q
  if (!q) return
  if (!fix.stem.trim()) { ElMessage.warning('题干不能为空'); return }
  const body: Record<string, unknown> = { stem_text: fix.stem.trim(), question_type: fix.type || null }
  if (fix.blank) body.is_blank = true
  else body.student_answer = fix.answer.trim() || null
  fix.visible = false
  busy[q.id] = 'correct'
  try {
    applyResp(await examGradingApi.correct(paperId, q.id, body))
    ElMessage.success('已按修正后的内容重新判定')
  } catch { /* 拦截器已提示 */ } finally { busy[q.id] = null }
}

async function onAddBook(q: ExamQuestion) {
  busy[q.id] = 'book'
  try {
    await examGradingApi.toWrongBook(paperId, q.id)
    ElMessage.success('已加入错题本')
    await refresh()
  } catch { /* 拦截器已提示 */ } finally { busy[q.id] = null }
}
function openBook() { router.push('/wrong-book/mine') }

async function doImport(ids: string[]) {
  importing.value = true
  try {
    const r = await examGradingApi.toWrongBookMany(paperId, ids)
    importFailed.value = r.failed
    ElMessage[r.failed.length ? 'warning' : 'success'](importResultText(r))
    await refresh()
    if (!r.failed.length) importVisible.value = false
  } catch { /* 拦截器已提示 */ } finally { importing.value = false }
}

// ── 重试识别失败的页：识别完会自动批改新增的题，页面随状态自动跳回识别进度再回到结果 ──
const retryingPages = ref(false)
async function onRetryPages() {
  retryingPages.value = true
  try {
    await examGradingApi.retryPages(paperId)
    await refresh()
  } catch { /* 拦截器已提示 */ } finally { retryingPages.value = false }
}

// ── 重新批改 / 重试 ──
async function doRegrade() {
  regrade.loading = true
  try {
    await examGradingApi.regrade(paperId, regrade.keep)
    regrade.visible = false
    ElMessage.success('已开始重新批改')
    await refresh()
  } catch { /* 拦截器已提示 */ } finally { regrade.loading = false }
}
async function retry() {
  retrying.value = true
  try { await examGradingApi.retry(paperId); await refresh() } catch { /* 拦截器已提示 */ } finally { retrying.value = false }
}
</script>

<style scoped>
.state { text-align: center; padding: 48px 24px; }
.state h3 { margin: 0 0 8px; font-size: 16px; }
.state p { margin: 0 0 14px; font-size: 13.5px; color: var(--text-2); }
.state__bad { color: var(--red); }
.grading { flex-shrink: 0; color: var(--text-1); }       /* b 标签没有继承文字色，暗色主题下会是黑色 */
.grading b { color: var(--text-1); }

.sum { flex-shrink: 0; display: flex; align-items: center; flex-wrap: wrap; gap: 10px 16px; padding: 12px 20px; }
.sum__acc { flex: none; display: flex; align-items: baseline; gap: 8px; padding-right: 16px; border-right: 1px solid var(--border); }
.sum__acc > b { font-size: 28px; line-height: 1.1; color: var(--text-1); }
.sum__acct { display: inline-flex; align-items: center; gap: 3px; font-size: 12.5px; color: var(--text-3); }
.sum__tip { display: inline-flex; cursor: help; }

.sum__mid { flex: 1 1 120px; min-width: 100px; }
.sum__bar { display: flex; gap: 2px; height: 8px; border-radius: 999px; overflow: hidden; background: color-mix(in srgb, var(--text-3) 14%, transparent); }
.sum__bar i { background: var(--c); min-width: 4px; }

.sum__tiles { flex: none; display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.sum__total { margin-right: 4px; font-size: 13px; color: var(--text-2); }
.sum__total b { margin: 0 2px; font-size: 16px; color: var(--text-1); }
.sum__tile { display: inline-flex; align-items: center; gap: 4px; padding: 3px 10px; border-radius: 999px; font-size: 12.5px; white-space: nowrap; color: var(--c);
  background: color-mix(in srgb, var(--c) 10%, transparent); border: 1px solid color-mix(in srgb, var(--c) 22%, transparent); }
.sum__tile b { font-size: 14px; color: var(--text-1); }
.sum__tile.is-zero { opacity: 0.45; }

.sum__book { flex: none; display: flex; align-items: center; flex-wrap: wrap; gap: 2px 8px; min-width: 112px; padding-left: 16px; border-left: 1px solid var(--border); font-size: 12.5px; color: var(--text-3); }
.sum__book b { font-size: 16px; color: var(--text-1); }
.sum__book em { font-style: normal; font-size: 12.5px; color: var(--text-3); }
.sum__bookbar { flex-basis: 100%; height: 3px; border-radius: 999px; overflow: hidden; background: color-mix(in srgb, var(--text-3) 18%, transparent); }
.sum__bookbar i { display: block; height: 100%; background: var(--indigo); border-radius: inherit; }
@media (max-width: 900px) { .sum__mid { flex-basis: 100%; order: 5; } .sum__book { border-left: 0; padding-left: 0; } }

.tools { flex-shrink: 0; }
.notice { flex-shrink: 0; align-items: center; flex-wrap: wrap; }
.notice > span { flex: 1; min-width: 200px; }
.sec { display: flex; align-items: baseline; gap: 10px; margin: 6px 0 -2px; padding-left: 2px; font-size: 14px; color: var(--text-1); }
.sec > span { font-size: 12px; }
.res { flex: 1 1 0; min-height: 360px; display: grid; grid-template-columns: 270px minmax(0, 1fr); gap: 10px; }
/* 答题卡和题目列表各自在区域内滚动，页面本身不再被长列表撑出滚动条 */
.res__sheet { min-height: 0; overflow-y: auto; }
.res__list { display: flex; flex-direction: column; gap: 10px; min-width: 0; min-height: 0; overflow-y: auto; padding-right: 4px; }
@media (max-width: 1100px) { .res { grid-template-columns: 1fr; flex: none; min-height: 0; } .res__sheet { max-height: 260px; } .res__list { max-height: 70vh; } }
</style>
