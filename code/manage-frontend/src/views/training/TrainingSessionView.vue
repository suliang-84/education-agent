<template>
  <div class="page-root wb-stack">
    <!-- 答题卡：每题一格，点哪题跳哪题（同今日复习） -->
    <div v-if="q && !summary" class="surface rv-sheet">
      <div class="rv-sheet__top">
        <b class="wb-mono">第 {{ idx + 1 }} / {{ total }} 题</b>
        <span class="wb-muted">已作答 <b class="wb-mono">{{ answeredCount }}</b> 道 · 点题号可以跳到那一题</span>
        <span class="wb-sp" />
        <span class="rv-timer wb-mono" :class="{ 'is-stop': submitted }" title="本题用时">{{ fmt(elapsed) }}</span>
        <el-button size="small" @click="exit"><SvgIcon name="close_circle" :size="13" style="margin-right: 5px" />退出训练</el-button>
      </div>
      <ReviewSheet :statuses="sheetStatuses" :current="idx" wrong-label="答错" wrong-tip="答错了" @jump="jump" />
    </div>

    <!-- 卡片在剩余空间里水平 + 垂直居中；卡片比空间高时撑开，页面内部滚动 -->
    <div class="rv-stage" :class="{ 'rv-stage--split': splitOpen }">
      <!-- 训练完成：小结 -->
      <div v-if="summary" class="surface wb-pad rv-card rv-center">
        <el-result icon="success" title="训练完成" :sub-title="`本次共 ${summary.total_questions} 题`">
          <template #extra>
            <div class="sum">
              <div class="sum__i" style="--c: var(--green)"><b class="wb-mono">{{ summary.correct_count }}</b><span>答对</span></div>
              <div class="sum__i" style="--c: var(--amber)"><b class="wb-mono">{{ summary.total_questions - summary.correct_count }}</b><span>答错</span></div>
              <div class="sum__i" style="--c: var(--indigo)"><b class="wb-mono">{{ Math.round(summary.accuracy_rate * 100) }}%</b><span>正确率</span></div>
            </div>
            <div class="wb-muted sum__t"><template v-if="wrongAdded">{{ wrongAdded }} 道错题已加入「我的错题本」，按遗忘曲线安排复习。</template><template v-else>这一组全部答对，继续保持！</template></div>
            <el-button @click="router.push('/wrong-book/mine')">查看错题本</el-button>
            <el-button type="primary" @click="router.push('/training')">再练一组</el-button>
          </template>
        </el-result>
      </div>

      <!-- 题目卡片：与今日复习、我的错题本同一套标签与排版 -->
      <article v-else-if="q" :key="q.question_id" class="surface rv-card q" :style="{ '--c': powerColor(q.power_type) }">
        <span class="wb-stripe" />
        <div class="q__top">
          <WbTag>{{ subjectName }}</WbTag>
          <WbTag v-if="typeMeta" :color="typeMeta.color"><SvgIcon :name="typeMeta.icon" :size="12" />{{ typeMeta.label }}</WbTag>
          <DifficultyBadge :difficulty="q.difficulty" />
          <WbTag v-if="q.reason" color="var(--purple)">{{ q.reason.label }}</WbTag>
          <WbTag v-if="q.power_type && POWER_NAMES[q.power_type]" :color="powerColor(q.power_type)" class="wb-sp"><SvgIcon :name="POWER_ICONS[q.power_type]" :size="12" />{{ POWER_NAMES[q.power_type] }}</WbTag>
          <button type="button" class="q__fav" :class="{ 'is-on': isFav }" :title="isFav ? '取消收藏' : '收藏这道题'" @click="toggleFav"><SvgIcon :name="isFav ? 'star_fill' : 'star'" :size="18" /></button>
        </div>
        <div v-if="store.scopeLabel" class="q__kps"><WbTag color="var(--indigo)">{{ store.scopeLabel }}</WbTag></div>

        <div class="rv-stem">{{ q.stem }}</div>
        <el-image v-if="q.image_url" :src="q.image_url" :preview-src-list="[q.image_url]" preview-teleported fit="contain" class="rv-img" />

        <div class="rv-sep" />

        <!-- 作答 -->
        <AnswerPanel v-model="answer" :question="q" :readonly="submitted" class="q__ans" />

        <!-- 结果反馈 -->
        <div v-if="submitted && isCorrect !== null" class="rv-fb" :class="{ 'rv-fb--ok': isCorrect }">
          <div class="rv-fb__t"><SvgIcon :name="isCorrect ? 'check_circle' : 'close_circle'" :size="16" :style="{ color: isCorrect ? 'var(--green)' : 'var(--red)', marginRight: '6px', verticalAlign: '-3px' }" />{{ isCorrect ? '回答正确！' : '回答错误，别灰心，点「智能解答」看看思路' }}</div>
        </div>

        <!-- 操作 -->
        <div class="wb-row rv-act">
          <span v-if="!submitted" class="wb-muted rv-act__tip">{{ tip }}</span>
          <span v-else-if="!allAnswered" class="wb-muted rv-act__tip">点上方题号，继续做下一题</span>
          <template v-if="!submitted">
            <el-button type="primary" :loading="submitting" @click="submit"><template #icon><SvgIcon name="submit_answer" :size="14" /></template>{{ submitting ? '提交中…' : '提交答案' }}</el-button>
          </template>
          <template v-else>
            <el-button v-if="isCorrect === false" :type="inBook[idx] ? 'success' : 'primary'" :plain="!inBook[idx]" :disabled="inBook[idx]" :loading="addingWrong" @click="addWrong"><template #icon><SvgIcon :name="inBook[idx] ? 'check_circle' : 'add'" :size="14" /></template>{{ inBook[idx] ? '已在错题本' : '加入错题本' }}</el-button>
            <el-button :loading="analysis?.status === 'loading'" @click="askAi(false)"><template #icon><SvgIcon name="sparkle" :size="14" /></template>智能解答</el-button>
            <el-button v-if="allAnswered" type="primary" :loading="completing" @click="finish"><template #icon><SvgIcon name="check_circle" :size="14" /></template>完成训练</el-button>
          </template>
        </div>
      </article>

    <!-- 智能解答：答题卡往左靠，右侧展示 AI 解析（同今日复习的举一反三） -->
    <aside v-if="splitOpen" ref="analysisEl" class="surface wb-pad rv-card rag">
      <button type="button" class="rag__x" title="收起解析" @click="closeAnalysis"><SvgIcon name="close_circle" :size="16" /></button>
          <template v-if="analysis.status === 'loading'">
            <div class="rag__h"><span class="wb-spin" /><b>AI 正在生成解析，请稍候…</b></div>
            <div class="rag__skel"><i v-for="n in 4" :key="n" :style="{ width: `${92 - n * 9}%` }" /></div>
          </template>
          <template v-else-if="analysis.status === 'completed' && analysis.content">
            <div class="rag__h"><SvgIcon name="sparkle" :size="16" class="rag__i" /><b>AI 参考解析</b></div>
            <div class="rag__body" v-html="renderMarkdown(analysis.content)" />
          </template>
          <template v-else>
            <div class="rag__h"><SvgIcon name="book" :size="16" class="rag__i" /><b>参考解析</b></div>
            <div class="rag__body"><p>{{ analysis.staticSolution || '暂无解析' }}</p></div>
            <button type="button" class="wb-link" @click="askAi(true)">重新生成 AI 解析</button>
          </template>
        </aside>

      <div v-if="!q && !summary" class="surface wb-pad rv-card rv-center">
        <el-empty description="没有进行中的训练"><el-button type="primary" @click="router.push('/training')">去选择训练</el-button></el-empty>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import WbTag from '@/components/wrong-book/WbTag.vue'
import AnswerPanel from '@/components/training/AnswerPanel.vue'
import DifficultyBadge from '@/components/wrong-book/DifficultyBadge.vue'
import ReviewSheet, { type SheetStatus } from '@/components/wrong-book/ReviewSheet.vue'
import { POWER_ICONS, POWER_NAMES, powerColor } from '@/views/wrong-book/constants'
import { favoriteApi, trainingApi } from '@/api/learning'
import { useTrainingStore } from '@/stores/training'
import { answerMode, answerText, buildSubmit, emptyAnswer, restoreAnswer, type AnswerState } from '@/utils/trainingAnswer'
import { renderMarkdown } from '@/utils/miniMarkdown'
import { QUESTION_TYPE_META, SUBJECTS } from './constants'
import '@/views/wrong-book/wrongBook.css'

const router = useRouter()
const store = useTrainingStore()
const q = computed(() => store.current())
const idx = computed(() => store.currentIndex)
const total = computed(() => store.questions.length)
const answeredCount = computed(() => Object.keys(store.answers).length)
const typeMeta = computed(() => QUESTION_TYPE_META[String(q.value?.question_type || '').toUpperCase()] ?? null)
const subjectName = computed(() => SUBJECTS.find((x) => x.code === store.subjectCode)?.name ?? '')
const sheetStatuses = computed<SheetStatus[]>(() => store.questions.map((_, i) => (store.isAnswered(i) ? (store.answers[i].is_correct ? 'correct' : 'wrong') : 'pending')))

// ── 作答 ──
const answer = ref<AnswerState>(emptyAnswer(q.value?.blank_count ?? 0))
const mode = computed(() => answerMode(q.value))
const submitting = ref(false), submitted = ref(false), isCorrect = ref<boolean | null>(null)
const tip = computed(() => {
  const t = String(q.value?.question_type || '').toUpperCase()
  switch (mode.value) {
    case 'single': return '选择一个答案'
    case 'multi': return '可选多项，选出所有正确答案'
    case 'tf': return '判断对错'
    case 'fill': { const n = q.value?.blank_count ?? 0; return n > 1 ? `共 ${n} 个空，请依次作答` : '填写答案' }
    case 'application': return '写出过程，并填写最终答案'
    default: return t === 'SINGLE_CHOICE' ? '只填一个选项字母' : t === 'MULTIPLE_CHOICE' ? '填所有正确选项字母' : '写出思路和过程，解析更有针对性'
  }
})

// ── 计时 ──
const elapsed = ref(0)
let timer: ReturnType<typeof setInterval> | null = null
const startTimer = () => { stopTimer(); elapsed.value = 0; timer = setInterval(() => { elapsed.value++ }, 1000) }
const stopTimer = () => { if (timer) { clearInterval(timer); timer = null } }
const fmt = (s: number) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`

async function submit() {
  if (submitting.value || !q.value) return
  submitting.value = true; stopTimer()
  try {
    const r = await trainingApi.submitAnswer({ session_id: store.sessionId!, question_id: q.value.question_id, question_index: q.value.question_index, ...buildSubmit(mode.value, answer.value), time_spent_sec: elapsed.value })
    submitted.value = true; isCorrect.value = r.is_correct
    if (r.already_answered) { answer.value = restoreAnswer(q.value, r.student_answer ?? ''); ElMessage.info('这道题已经提交过了') }
    store.recordAnswer(q.value.question_index, answerText(mode.value, answer.value), r.is_correct)
    if (r.in_wrong_book) inBook.value = { ...inBook.value, [idx.value]: true }
    if (r.is_correct && !r.already_answered) goNextAfterCorrect()
  } catch { startTimer() } finally { submitting.value = false }
}

// 答对：稍作停顿给个反馈，直接进入下一道没做的题；已经是最后一题就停在原地，等点「完成训练」
let advanceTimer: ReturnType<typeof setTimeout> | null = null
function goNextAfterCorrect() {
  const from = idx.value
  let next = -1
  for (let k = 1; k < total.value; k++) { const i = (from + k) % total.value; if (!store.isAnswered(i)) { next = i; break } }
  if (next < 0) return
  ElMessage.success({ message: '回答正确，进入下一题', duration: 900 })
  if (advanceTimer) clearTimeout(advanceTimer)
  advanceTimer = setTimeout(() => { advanceTimer = null; if (idx.value === from && !summary.value) jump(next) }, 700)
}

// ── 加入错题本（答错后手动）──
const inBook = ref<Record<number, boolean>>({})
const addingWrong = ref(false)
async function addWrong() {
  const cur = q.value
  if (!cur || addingWrong.value) return
  addingWrong.value = true
  try {
    const r = await trainingApi.addWrongBook({ session_id: store.sessionId!, question_id: cur.question_id })
    inBook.value = { ...inBook.value, [idx.value]: true }
    ElMessage.success(r.created ? '已加入错题本' : '这道题已经在错题本里')
  } catch { /* 原因已由请求层弹出 */ } finally { addingWrong.value = false }
}

// ── 智能解答（点了才调用大模型，按题号缓存）──
type Analysis = { status: 'loading' | 'completed' | 'degraded'; content: string | null; staticSolution: string | null }
const analyses = ref<Record<number, Analysis>>({})
const analysis = computed(() => analyses.value[idx.value] ?? null)
const analysisEl = ref<HTMLElement>()
const panelHidden = ref<Record<number, boolean>>({})                   // 用户收起了某题的解析面板
const splitOpen = computed(() => !!q.value && !summary.value && submitted.value && !!analysis.value && !panelHidden.value[idx.value])
const closeAnalysis = () => { panelHidden.value = { ...panelHidden.value, [idx.value]: true } }
async function askAi(regenerate = false) {
  const cur = q.value
  if (!cur || !submitted.value) return
  const i = idx.value, old = analyses.value[i]
  if (old?.status === 'loading') return
  if (old?.status === 'completed' && !regenerate) { panelHidden.value = { ...panelHidden.value, [i]: false }; return }
  panelHidden.value = { ...panelHidden.value, [i]: false }
  analyses.value = { ...analyses.value, [i]: { status: 'loading', content: null, staticSolution: null } }
  try {
    const r = await trainingApi.analysis({ session_id: store.sessionId!, question_id: cur.question_id, regenerate })
    analyses.value = { ...analyses.value, [i]: { status: r.status, content: r.content, staticSolution: r.static_solution } }
  } catch { analyses.value = { ...analyses.value, [i]: { status: 'degraded', content: null, staticSolution: '网络异常，暂时无法生成解析，请稍后重试' } } }
}

// ── 切题 / 完成 ──
function resetQuestion() { answer.value = emptyAnswer(q.value?.blank_count ?? 0); submitted.value = false; isCorrect.value = null; startTimer() }
function jump(i: number) {
  store.jumpTo(i)
  if (store.isAnswered(i)) {            // 已答过：只读展示当时的作答
    const snap = store.answers[i]
    answer.value = restoreAnswer(q.value, snap.student_answer); submitted.value = true; isCorrect.value = snap.is_correct; stopTimer()
  } else resetQuestion()
}
const summary = ref<{ total_questions: number; correct_count: number; accuracy_rate: number } | null>(null)
const wrongAdded = ref(0), completing = ref(false)
const allAnswered = computed(() => total.value > 0 && answeredCount.value === total.value)
async function finish() {
  completing.value = true
  try {
    const r = await trainingApi.complete(store.sessionId!)
    summary.value = r.summary; wrongAdded.value = r.wrong_answer_count
    stopTimer(); store.reset()
  } catch { /* 原因已由请求层弹出，可重试 */ } finally { completing.value = false }
}
async function exit() {
  try { await ElMessageBox.confirm('退出后本次训练不保存进度，下次会重新抽题。已提交的答案已经记录，错题不受影响。', '退出训练', { confirmButtonText: '退出', cancelButtonText: '继续训练', type: 'warning' }) } catch { return }
  stopTimer()
  if (store.sessionId) trainingApi.abandon(store.sessionId).catch(() => { /* 退出不受影响 */ })
  store.reset()
  router.push('/training')
}

// ── 收藏 ──
const favs = ref<Record<number, boolean>>({})
const isFav = computed(() => !!(q.value && favs.value[q.value.question_id]))
let favBusy = false
async function loadFavs() {
  const ids = store.questions.map((x) => x.question_id)
  if (!ids.length) return
  try { const r = await favoriteApi.status(ids); favs.value = Object.fromEntries(r.favorite_ids.map((id) => [id, true])) } catch { /* 取不到就当都没收藏 */ }
}
async function toggleFav() {
  const cur = q.value
  if (!cur || favBusy) return
  favBusy = true
  const id = cur.question_id, will = !favs.value[id]
  favs.value = { ...favs.value, [id]: will }
  try { if (will) await favoriteApi.add(id); else await favoriteApi.remove(id); ElMessage.success(will ? '已收藏' : '已取消收藏') } catch { favs.value = { ...favs.value, [id]: !will } } finally { favBusy = false }
}

onMounted(() => {
  if (!store.sessionId) { router.replace('/training'); return }
  loadFavs(); startTimer()
})
onBeforeUnmount(() => { stopTimer(); if (advanceTimer) clearTimeout(advanceTimer) })
</script>

<style scoped>
.rv-sheet { flex-shrink: 0; padding: 12px 16px 14px; }
.rv-sheet__top { display: flex; align-items: center; gap: 12px; margin-bottom: 10px; font-size: 13px; }
.rv-sheet__top > b { font-size: 15px; color: var(--text-1); }
.rv-timer { min-width: 48px; font-size: 13px; color: var(--text-2); text-align: right; }
.rv-timer.is-stop { color: var(--text-3); }

/* 剩余空间上 35% / 下 65% 分配（同今日复习）；卡片撑满空间时两端留白为 0 */
.rv-stage { flex: 1 0 auto; display: flex; flex-direction: column; align-items: center; padding: 4px 0; }
.rv-stage::before, .rv-stage::after { content: ''; flex-shrink: 1; flex-basis: 0; }
.rv-stage::before { flex-grow: 35; }
.rv-stage::after { flex-grow: 65; }
.rv-card { position: relative; width: 100%; max-width: 760px; margin: 0 auto; overflow: hidden; }
.rv-center { text-align: center; }

.q { display: flex; flex-direction: column; padding: 16px 18px 18px 21px; }
.q__top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.q__kps { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
.q__fav { display: grid; place-items: center; width: 30px; height: 30px; margin-left: 4px; padding: 0; border: 0; border-radius: 4px; background: transparent; color: var(--text-3); cursor: pointer; }
.q__fav:hover { background: color-mix(in srgb, var(--amber) 12%, transparent); color: var(--amber); }
.q__fav.is-on { color: var(--amber); }
.q__ans { margin-top: 16px; }

.rv-stem { margin: 14px 0 4px; font-size: 17px; line-height: 1.85; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.rv-img { width: 100%; max-height: 360px; margin-top: 10px; border-radius: 4px; }
.rv-sep { height: 1px; margin: 16px 0 0; background: var(--border); }
.rv-act { margin-top: 16px; flex-wrap: wrap; justify-content: flex-end; gap: 10px; }
.rv-act :deep(.el-button + .el-button) { margin-left: 0; }
.rv-act__tip { margin-right: auto; font-size: 12.5px; }

.rv-fb { margin-top: 16px; padding: 10px 12px; border-radius: 4px; background: color-mix(in srgb, var(--red) 8%, transparent); border: 1px solid color-mix(in srgb, var(--red) 26%, transparent); }
.rv-fb--ok { background: color-mix(in srgb, var(--green) 9%, transparent); border-color: color-mix(in srgb, var(--green) 28%, transparent); }
.rv-fb__t { font-size: 14px; font-weight: 700; color: var(--text-1); }
.rv-fb__wb { display: flex; align-items: center; gap: 10px; margin-top: 8px; font-size: 12.5px; }
.rv-fb__done { display: inline-flex; align-items: center; gap: 5px; color: var(--green); }

/* 智能解答打开时：左右两栏，答题卡靠左，右侧是 AI 解析面板；顶部对齐，左右各自在页面内滚动（同今日复习的举一反三） */
.rv-stage--split { flex: 1 1 0; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); gap: 16px; align-items: stretch; width: 100%; max-width: 1320px; margin: 0 auto; }
.rv-stage--split::before, .rv-stage--split::after { display: none; }
.rv-stage--split > .rv-card { max-width: none; margin: 0; align-self: start; max-height: 100%; overflow-y: auto; }
html[data-theme] .surface.rag { border-top: 3px solid var(--purple) !important; }      /* 全局卡片边框带 !important，这里要更高权重才能盖住 */
.rag__x { position: absolute; top: 10px; right: 10px; display: grid; place-items: center; width: 26px; height: 26px; padding: 0; border: 0; border-radius: 4px; background: transparent; color: var(--text-3); cursor: pointer; }
.rag__x:hover { color: var(--text-1); background: color-mix(in srgb, var(--text-3) 14%, transparent); }
.rag__h { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; padding-right: 28px; font-size: 15px; color: var(--text-1); }
.rag__i { color: var(--purple); }
.rag__skel { display: grid; gap: 10px; }
.rag__skel i { display: block; height: 12px; border-radius: 3px; background: color-mix(in srgb, var(--text-3) 16%, transparent); animation: rag-pulse 1.4s ease-in-out infinite; }
@keyframes rag-pulse { 50% { opacity: 0.45; } }
.rag__body { font-size: 14px; line-height: 1.85; color: var(--text-1); word-break: break-word; }
.rag__body :deep(p) { margin: 0 0 8px; }
.rag__body :deep(ul), .rag__body :deep(ol) { margin: 0 0 8px; padding-left: 22px; }
.rag__body :deep(code) { padding: 1px 5px; border-radius: 3px; font-size: 13px; background: color-mix(in srgb, var(--text-3) 14%, transparent); }
.rag__body :deep(pre) { margin: 0 0 8px; padding: 10px 12px; overflow: auto; border-radius: 4px; background: color-mix(in srgb, var(--text-3) 12%, transparent); }

.sum { display: flex; justify-content: center; gap: 14px; margin-bottom: 12px; }
.sum__i { min-width: 96px; padding: 10px 14px; border-radius: 4px; background: color-mix(in srgb, var(--c) 10%, transparent); border: 1px solid color-mix(in srgb, var(--c) 26%, transparent); }
.sum__i b { display: block; font-size: 24px; color: var(--c); }
.sum__i span { font-size: 12px; color: var(--text-2); }
.sum__t { margin-bottom: 14px; font-size: 13px; }
@media (max-width: 1100px) { .rv-stage--split { flex: 1 0 auto; grid-template-columns: minmax(0, 1fr); grid-template-rows: none; } .rv-stage--split > .rv-card { max-height: none; overflow: visible; } }
@media (max-width: 860px) { .sum { flex-wrap: wrap; } }
</style>
