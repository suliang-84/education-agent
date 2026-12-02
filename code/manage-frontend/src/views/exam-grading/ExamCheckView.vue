<template>
  <div class="page-root wb-stack">
    <!-- 顶部操作栏（同「新增测试题」页）：返回在左，保存状态和主操作靠右 -->
    <div class="chk-topbar">
      <el-button @click="router.push('/exam-grading/papers')">← 返回</el-button>
      <div style="flex: 1" />
      <template v-if="detail?.status === 'to_check'">
        <span class="chk__save" :class="`is-${saveState}`">
          <template v-if="saveState === 'saving'"><span class="wb-spin" /> 保存中…</template>
          <template v-else-if="saveState === 'error'">
            <SvgIcon name="wb_alert" :size="14" /> 保存失败，<button type="button" class="wb-link" @click="retrySave">点这里重试</button>
          </template>
          <template v-else><SvgIcon name="check_circle" :size="14" /> 已自动保存</template>
        </span>
        <el-button type="primary" :disabled="!rows.length" :loading="confirming" @click="confirmGrade">确认并批改 →</el-button>
      </template>
    </div>

    <!-- 识别中 -->
    <div v-if="detail?.status === 'recognizing'" class="surface wb-pad rec">
      <div class="wb-row wb-wrap">
        <WbTitle icon="analyse">{{ detail.queued ? '排队中，前面还有试卷在处理' : '正在识别试卷' }}</WbTitle>
        <span class="wb-muted wb-sp wb-mono">已处理 {{ progress.finished }} / {{ progress.total }} 页<template v-if="progress.failed">（{{ progress.failed }} 页失败）</template></span>
      </div>
      <el-progress :percentage="progress.percent" :stroke-width="6" :show-text="false" class="rec__bar" />
      <div class="wb-muted rec__tip">每一页单独识别，某一页失败不影响其它页。识别完会按试卷上的页码整理页序和题目，并自动开始 AI 批改，不需要手动确认；可以先离开，稍后在「我的试卷」里查看结果。</div>
      <ExamPageGrid :pages="detail.pages" :can-retry="false" />
    </div>

    <!-- 识别失败 -->
    <div v-else-if="detail?.status === 'failed' && detail.fail_stage !== 'grade'" class="surface wb-pad state">
      <h3 class="state__bad">识别失败</h3>
      <p>{{ FAIL_TEXT[(detail.fail_reason ?? 'other') as FailReason] }}</p>
      <p v-if="detail.fail_detail" class="wb-muted">{{ detail.fail_detail }}</p>
      <div class="wb-row" style="justify-content: center">
        <el-button type="primary" :loading="retrying" @click="retry">重试</el-button>
      </div>
      <ExamPageGrid v-if="detail.pages.length" :pages="detail.pages" class="state__pages" @retry="retry" />
    </div>

    <!-- 校对 -->
    <template v-else-if="detail?.status === 'to_check'">
      <div class="chk">
        <div class="surface wb-pad chk__img">
          <div class="chk__viewer"><ExamImageViewer v-model="pageNo" :pages="detail.pages" @refresh="refresh" /></div>
          <!-- 所有页的缩略图：每张有状态标识和进度条，点击切换大图；失败的页可以单独重试 -->
          <ExamPageGrid variant="strip" :pages="detail.pages" :active-no="pageNo" @select="pageNo = $event" @retry="onRetryPage" />
        </div>

        <div class="surface wb-pad chk__list">
          <div class="wb-row wb-wrap">
            <WbTitle icon="detail">识别出 {{ rows.length }} 题，请核对</WbTitle>
            <el-switch v-if="needCheckCount" v-model="onlyCheck" class="wb-sp" :active-text="`只看建议核对（${needCheckCount}）`" />
          </div>
          <div v-if="failedNos.length" class="wb-callout chk__failed" style="--c: var(--amber)">
            <b>{{ failedNos.length }} 页识别失败</b>
            <span>第 {{ failedNos.join('、') }} 页。可以点缩略图下的「重试这一页」，也可以忽略它们直接确认（这些页的题目不会被批改）。</span>
            <el-button size="small" @click="onRetryPage()">全部重试</el-button>
          </div>
          <div class="wb-muted chk__tip">对照左边的原图，改正识别错的题干和作答；识别错的整道题可以删除，漏掉的可以新增。修改会自动保存。</div>

          <div class="chk__rows">
            <el-empty v-if="!shown.length" :description="onlyCheck ? '没有需要核对的题' : '还没有题目，请新增一题或补传页'" :image-size="48" />
            <div v-for="r in shown" :key="r.id" class="qrow" :class="{ 'is-active': r.id === activeId }" @click="activate(r)">
              <div class="wb-row qrow__head">
                <b class="wb-mono">第 {{ r.seq_no }} 题</b>
                <span v-if="r.section_title" class="wb-muted qrow__sec">{{ r.section_title }}</span>
                <WbTag v-if="r.needs_check" color="var(--amber)">建议核对</WbTag>
                <span class="wb-muted wb-mono qrow__page">第 {{ r.page_no ?? '—' }} 页</span>
                <el-select v-model="r.question_type" size="small" clearable placeholder="题型" class="qrow__type" @click.stop @change="edit(r, { question_type: r.question_type })">
                  <el-option v-for="(n, k) in QUESTION_TYPES" :key="k" :label="n" :value="k" />
                </el-select>
                <button type="button" class="wb-link wb-link--warn wb-sp" @click.stop="removeRow(r)">删除</button>
              </div>
              <el-input v-model="r.stem_text" type="textarea" :autosize="{ minRows: 2, maxRows: 8 }" maxlength="5000" placeholder="题干" @input="edit(r, { stem_text: r.stem_text })" />
              <div class="wb-row qrow__ans" @click.stop>
                <el-input v-model="r.student_answer" :disabled="r.is_blank" maxlength="5000" placeholder="我的作答（没写就留空）" @input="onAnswer(r)" />
                <el-checkbox v-model="r.is_blank" @change="onBlank(r)">未作答</el-checkbox>
              </div>
            </div>
          </div>

          <div class="wb-row chk__acts">
            <el-button @click="openAdd">＋ 新增一题</el-button>
            <el-button :disabled="pagesFull" @click="pickPages?.click()">补传页{{ pagesFull ? '（已达上限）' : '' }}</el-button>
            <input ref="pickPages" type="file" multiple accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif" class="chk__file" @change="onPickPages" />
          </div>
        </div>
      </div>
    </template>

    <!-- 其余状态（已批改 / 判分中）会跳转到结果页，这里只显示加载 -->
    <div v-else class="surface wb-pad state" v-loading="true" style="min-height: 140px" />

    <el-dialog v-model="add.visible" title="新增一题" width="520px" align-center>
      <div class="wb-field"><label><span class="wb-req">*</span>题干</label>
        <el-input v-model="add.stem_text" type="textarea" :rows="4" maxlength="5000" placeholder="输入漏掉的这道题的题干" /></div>
      <div class="wb-field" style="margin-top: 12px"><label>我的作答（选填）</label>
        <el-input v-model="add.student_answer" maxlength="5000" placeholder="没写就留空" /></div>
      <div class="wb-field" style="margin-top: 12px"><label>题型（选填）</label>
        <el-select v-model="add.question_type" clearable placeholder="选择题型" style="width: 100%">
          <el-option v-for="(n, k) in QUESTION_TYPES" :key="k" :label="n" :value="k" />
        </el-select></div>
      <div class="wb-muted" style="margin-top: 10px; font-size: 12.5px">{{ activeRow ? `将插入到第 ${activeRow.seq_no} 题之后` : '将加在最后' }}</div>
      <template #footer>
        <el-button @click="add.visible = false">取消</el-button>
        <el-button type="primary" :disabled="!add.stem_text.trim()" :loading="add.loading" @click="submitAdd">新增</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import WbTitle from '@/components/wrong-book/WbTitle.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import ExamImageViewer from '@/components/exam-grading/ExamImageViewer.vue'
import ExamPageGrid from '@/components/exam-grading/ExamPageGrid.vue'
import { examGradingApi } from '@/api/examGrading'
import { compressImage } from '@/utils/compressImage'
import type { ExamQuestion, FailReason, PaperDetail, QuestionPatch, QuestionType } from '@/types/examGrading'
import { QUESTION_TYPES } from '@/views/wrong-book/constants'
import { FAIL_TEXT, UPLOAD_DEFAULTS } from './constants'
import { createAutoSaver, type SaveState } from './autosave'
import { failedPageNos, isProcessing, paperRoute, pickImages, pollInterval, recognizeProgress } from './examLogic'
import { useExamPolling } from './useExamPolling'
import '@/views/wrong-book/wrongBook.css'

interface Row {
  id: string; seq_no: number; page_no: number | null; section_title: string | null
  question_type: QuestionType | null; stem_text: string; student_answer: string; is_blank: boolean; needs_check: boolean
}

const route = useRoute()
const router = useRouter()
const paperId = route.params.id as string

const detail = ref<PaperDetail | null>(null)
const rows = ref<Row[]>([])
let rowsReady = false                       // 题目行是否已经用服务端数据初始化（初始化后以本地编辑为准，不被轮询覆盖）
const pageNo = ref(1)
const activeId = ref<string | null>(null)
const onlyCheck = ref(false)
const retrying = ref(false)
const confirming = ref(false)
const saveState = ref<SaveState>('saved')
const pickPages = ref<HTMLInputElement | null>(null)

const toRows = (qs: ExamQuestion[]): Row[] => qs.map((q) => ({
  id: q.id, seq_no: q.seq_no, page_no: q.page_no, section_title: q.section_title, question_type: q.question_type,
  stem_text: q.stem_text, student_answer: q.student_answer ?? '', is_blank: q.is_blank, needs_check: q.needs_check,
}))

const saver = createAutoSaver<Record<string, unknown>>({
  save: (qid, patch) => examGradingApi.updateQuestion(paperId, qid, patch as QuestionPatch),
  onState: (s) => { saveState.value = s },
})

async function load() {
  const d = await examGradingApi.detail(paperId)
  detail.value = d
  // 已批改 / 判分中 / 判分失败：校对已结束，去结果页
  if (d.status === 'graded' || d.status === 'grading' || (d.status === 'failed' && d.fail_stage === 'grade')) {
    router.replace(paperRoute(d))
    return
  }
  if (d.status === 'to_check' && !rowsReady) {
    rows.value = toRows(d.questions)
    rowsReady = true
    if (!activeId.value && rows.value.length) activeId.value = rows.value[0].id
  }
}

const { refresh } = useExamPolling(load, () => !!detail.value && isProcessing(detail.value.status), pollInterval('detail'))

watch(() => detail.value?.pages, (pages) => {          // 页号初始化到第一页（页号不一定从 1 开始连续）
  if (pages?.length && !pages.some((p) => p.page_no === pageNo.value)) pageNo.value = pages[0].page_no
})

const needCheckCount = computed(() => rows.value.filter((r) => r.needs_check).length)
const shown = computed(() => (onlyCheck.value ? rows.value.filter((r) => r.needs_check) : rows.value))
const activeRow = computed(() => rows.value.find((r) => r.id === activeId.value) ?? null)
const progress = computed(() => recognizeProgress(detail.value?.pages ?? []))
const failedNos = computed(() => failedPageNos(detail.value?.pages ?? []))
const pagesFull = computed(() => (detail.value?.pages.length ?? 0) >= UPLOAD_DEFAULTS.maxPages)

function activate(r: Row) {
  activeId.value = r.id
  if (r.page_no) pageNo.value = r.page_no           // 原图跳到这道题所在页
}

// ── 编辑与自动保存 ──
function edit(r: Row, patch: QuestionPatch) {
  r.needs_check = false                              // 改过 = 已核对
  saver.push(r.id, patch as Record<string, unknown>)
}
function onAnswer(r: Row) {
  r.is_blank = !r.student_answer.trim()
  edit(r, { student_answer: r.student_answer })
}
function onBlank(r: Row) {
  if (r.is_blank) r.student_answer = ''
  edit(r, { is_blank: r.is_blank })
}
async function retrySave() {
  if (await saver.retry()) ElMessage.success('已保存')
}

/** 先把没保存的修改存掉，再用服务端数据重建题目行（增删题 / 补传页之后用，题号会重新编排） */
async function reloadRows() {
  if (!(await saver.flush())) throw new Error('save failed')
  rowsReady = false
  await refresh()
}

// ── 增删题 ──
const add = reactive({ visible: false, stem_text: '', student_answer: '', question_type: null as QuestionType | null, loading: false })
function openAdd() {
  Object.assign(add, { visible: true, stem_text: '', student_answer: '', question_type: null })
}
async function submitAdd() {
  add.loading = true
  try {
    if (!(await saver.flush())) { ElMessage.error('还有修改没保存成功，请先重试保存'); return }
    const r = await examGradingApi.addQuestion(paperId, {
      stem_text: add.stem_text.trim(), student_answer: add.student_answer.trim() || undefined, question_type: add.question_type,
      after_seq_no: activeRow.value?.seq_no,
    })
    add.visible = false
    await reloadRows()
    activeId.value = r.question.id
  } catch { /* 拦截器已提示 */ } finally {
    add.loading = false
  }
}
async function removeRow(r: Row) {
  try {
    await ElMessageBox.confirm(`确定删除第 ${r.seq_no} 题吗？`, '删除题目', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch { return }
  try {
    if (!(await saver.flush())) { ElMessage.error('还有修改没保存成功，请先重试保存'); return }
    await examGradingApi.deleteQuestion(paperId, r.id)
    if (activeId.value === r.id) activeId.value = null
    await reloadRows()
  } catch { /* 拦截器已提示 */ }
}

// ── 补传页 ──
async function onPickPages(e: Event) {
  const input = e.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (!files.length || !detail.value) return
  const r = pickImages(detail.value.pages.length, files, UPLOAD_DEFAULTS.maxPages, UPLOAD_DEFAULTS.maxRawMb)
  if (r.notImage) ElMessage.warning(`有 ${r.notImage} 个文件不是图片，已忽略`)
  if (r.tooBig) ElMessage.warning(`有 ${r.tooBig} 张图片超过 ${UPLOAD_DEFAULTS.maxRawMb}MB，已忽略`)
  if (r.overflow) ElMessage.warning(`一份试卷最多 ${UPLOAD_DEFAULTS.maxPages} 页，多出的 ${r.overflow} 张已忽略`)
  if (!r.accepted.length) return
  const loadingMsg = ElMessage({ message: '正在处理图片…', type: 'info', duration: 0 })
  try {
    const out: File[] = []
    for (let i = 0; i < r.accepted.length; i++) {
      try {
        out.push(await compressImage(r.accepted[i], UPLOAD_DEFAULTS.maxEdge, UPLOAD_DEFAULTS.quality))
      } catch (err) {
        ElMessage.error(`${r.accepted[i].name}：${(err as Error).message}`)
        return
      }
    }
    if (!(await saver.flush())) { ElMessage.error('还有修改没保存成功，请先重试保存'); return }
    const fd = new FormData()
    out.forEach((f) => fd.append('images', f))
    await examGradingApi.addPages(paperId, fd)
    ElMessage.success('已提交，正在识别新页')
    rowsReady = false                                 // 回到待校对后用服务端数据（含新页题目）重建
    await refresh()
  } catch { /* 拦截器已提示 */ } finally {
    loadingMsg.close()
  }
}

// ── 重试 / 确认 ──
/** 重试识别失败的页：待校对时只重识别指定页（缺省 = 全部失败的页），整份识别失败时重新处理所有没识别成功的页 */
async function onRetryPage(no?: number) {
  if (detail.value?.status === 'failed') { await retry(); return }
  if (!(await saver.flush())) { ElMessage.error('还有修改没保存成功，请先重试保存'); return }
  try {
    await examGradingApi.retryPages(paperId, no ? [no] : undefined)
    rowsReady = false                                 // 回到待校对后用服务端数据重建（含新识别出的题目）
    await refresh()
  } catch { /* 拦截器已提示 */ }
}

async function retry() {
  retrying.value = true
  try {
    await examGradingApi.retry(paperId)
    rowsReady = false
    await refresh()
  } catch { /* 拦截器已提示 */ } finally {
    retrying.value = false
  }
}

async function confirmGrade() {
  if (!rows.value.length) return
  if (!(await saver.flush())) { ElMessage.error('还有修改没保存成功，请先重试保存'); return }
  try {
    const warn = failedNos.value.length ? `第 ${failedNos.value.join('、')} 页识别失败，这些页的题目不会被批改。\n` : ''
    await ElMessageBox.confirm(`${warn}确认后将开始判分，约需 1 分钟。判分后不能再修改题干和作答。`, '确认并批改', { confirmButtonText: '确认并批改', cancelButtonText: '再看看' })
  } catch { return }
  confirming.value = true
  try {
    await examGradingApi.confirm(paperId)
    router.replace(`/exam-grading/papers/${paperId}`)
  } catch { /* 拦截器已提示 */ } finally {
    confirming.value = false
  }
}

// ── 离开页面前保证修改已保存 ──
onBeforeRouteLeave(async () => {
  if (saver.pending() === 0 && saveState.value !== 'error') return true
  if (await saver.flush()) return true
  try {
    await ElMessageBox.confirm('有修改没保存成功，确定离开吗？离开后这些修改会丢失。', '提示', { type: 'warning', confirmButtonText: '离开', cancelButtonText: '留下' })
    return true
  } catch {
    return false
  }
})
const beforeUnload = (e: BeforeUnloadEvent) => {
  if (saver.pending() > 0 || saveState.value !== 'saved') e.preventDefault()
}
onMounted(() => window.addEventListener('beforeunload', beforeUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', beforeUnload))
</script>

<style scoped>
.state { text-align: center; padding: 48px 24px; }
.state h3 { margin: 12px 0 6px; font-size: 16px; color: var(--text-1); }
.state p { margin: 0 0 14px; font-size: 13.5px; color: var(--text-2); }
.state__bad { color: var(--red) !important; }
.state__spin { width: 22px; height: 22px; border-width: 3px; }
.state__pages { margin-top: 18px; text-align: left; }
.rec { display: flex; flex-direction: column; gap: 10px; }
.rec__bar { margin: 2px 0 0; }
.rec__tip { font-size: 12.5px; }
.chk__viewer { flex: 1; min-height: 240px; }
.chk__failed { margin: 10px 0 0; align-items: center; flex-wrap: wrap; }
.chk__failed > span { flex: 1; min-width: 200px; }

.chk { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(300px, 1fr) minmax(0, 1.25fr); gap: 10px; align-items: stretch; }
.chk__img { min-height: 360px; display: flex; flex-direction: column; gap: 10px; }
.chk__list { display: flex; flex-direction: column; min-height: 0; }
.chk__tip { margin: 6px 0 10px; font-size: 12.5px; line-height: 1.6; }
.chk__rows { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; padding-right: 2px; }
.chk__acts { flex-shrink: 0; margin-top: 12px; }
.chk__file { display: none; }
.chk-topbar { flex-shrink: 0; display: flex; align-items: center; gap: 10px; }
.chk__save { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: var(--text-3); }
.chk__save.is-error { color: var(--red); }

.qrow { padding: 10px 12px 12px; border: 1px solid var(--border); border-radius: 4px; display: flex; flex-direction: column; gap: 8px; cursor: pointer; }
.qrow.is-active { border-color: var(--indigo); box-shadow: 0 0 0 1px var(--indigo-border); }
.qrow__head { flex-wrap: wrap; gap: 8px; }
.qrow__sec, .qrow__page { font-size: 12px; }
.qrow__type { width: 108px; }
.qrow__ans { gap: 12px; }
.qrow__ans .el-input { flex: 1; }

@media (max-width: 1100px) { .chk { grid-template-columns: 1fr; flex: 1 0 auto; } .chk__rows { max-height: 60vh; } }
</style>
