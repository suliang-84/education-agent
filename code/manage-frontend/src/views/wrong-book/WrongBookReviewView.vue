<template>
  <div class="page-root wb-stack">
    <StudentPickerBar @change="load" />

    <!-- 答题卡：每题一格，点哪题跳哪题 -->
    <div v-if="queue.length && !done" class="surface rv-sheet">
      <div class="rv-sheet__top">
        <b class="wb-mono">第 {{ idx + 1 }} / {{ totalCount }} 题</b>
        <span class="wb-muted">已复习 <b class="wb-mono">{{ reviewed }}</b> 道 · 点题号可以跳到那一题</span>
      </div>
      <ReviewSheet :statuses="sheetStatuses" :current="idx" @jump="goto" />
    </div>

    <!-- 答题卡在剩余空间里水平 + 垂直居中；卡片比空间高时撑开，页面内部滚动 -->
    <div class="rv-stage" :class="{ 'rv-stage--split': practiceOpen && !!cur && !done }">
    <div v-if="loading" class="surface wb-pad rv-card"><el-skeleton :rows="5" animated /></div>

    <div v-else-if="!queue.length && !done" class="surface wb-pad rv-card rv-center">
      <el-empty description="今天没有要复习的题，真棒！" :image-size="90">
        <el-button type="primary" @click="router.push('/wrong-book/mine')">去我的错题本</el-button>
      </el-empty>
    </div>

    <!-- 小结 -->
    <div v-else-if="done" class="surface wb-pad rv-card rv-center">
      <el-result icon="success" title="今日复习完成" :sub-title="`本次复习 ${reviewed} 道`">
        <template #extra>
          <div class="sum">
            <div class="sum__i" style="--c: var(--green)"><b class="wb-mono">{{ correct }}</b><span>做对</span></div>
            <div class="sum__i" style="--c: var(--indigo)"><b class="wb-mono">{{ advanced }}</b><span>进入下一轮</span></div>
            <div class="sum__i" style="--c: var(--amber)"><b class="wb-mono">{{ reset }}</b><span>回到第 1 轮</span></div>
          </div>
          <div class="wb-muted sum__t">{{ summaryText }}</div>
          <el-button type="primary" @click="router.push('/wrong-book/mine')">回到我的错题本</el-button>
        </template>
      </el-result>
    </div>

    <!-- 题目卡片：与「我的错题本」卡片同一套标签、掌握度条和复习阶梯 -->
    <article v-else :key="cur.id" class="surface rv-card q" :style="{ '--c': powerColor(cur.power) }">
      <span class="wb-stripe" />
      <div class="q__top">
        <WbTag>{{ cur.subject }}</WbTag>
        <DifficultyBadge :difficulty="cur.difficulty" />
        <WbTag v-if="cur.teacher_flag" color="var(--amber)">★ 老师重点</WbTag>
        <WbTag v-if="cur.power" :color="powerColor(cur.power)" class="wb-sp"><SvgIcon :name="POWER_ICONS[cur.power]" :size="12" />{{ POWER_NAMES[cur.power] }}</WbTag>
      </div>
      <div class="q__kps">
        <WbTag v-for="k in cur.knowledge_points.slice(0, 3)" :key="k.id" color="var(--indigo)">{{ k.name }}</WbTag>
      </div>
      <div v-if="cur.teacher_note" class="wb-callout" style="--c: var(--amber); margin-top: 12px"><b>★ 老师说</b><span>{{ cur.teacher_note }}</span></div>

      <div class="rv-stem">{{ cur.stem }}</div>
      <QuestionFigure :figure="cur.figure" hide-failed />
      <el-image v-if="cur.image" :src="cur.image" :preview-src-list="[cur.image]" fit="contain" class="rv-img" />

      <div class="q__m">
        <span class="wb-mono">{{ Math.round(cur.mastery_prob * 100) }}%</span>
        <MasteryBar :value="cur.mastery_prob" />
        <ReviewLadder :stage="cur.review_stage" :overdue="cur.overdue_days > 0" />
      </div>
      <div class="q__foot">
        <span class="q__src" :title="sourceText(cur.source_type, cur.source_note)">
          <SvgIcon :name="(SOURCE_TYPES[cur.source_type] ?? SOURCE_TYPES.training).icon" :size="12" />
          <span class="q__src-t">{{ sourceText(cur.source_type, cur.source_note) }}<template v-if="cur.error_cause_name"> · 错因：{{ cur.error_cause_name }}</template></span>
        </span>
        <span class="q__round">第 <b class="wb-round-n" :style="{ '--c': cur.overdue_days > 0 ? 'var(--red)' : 'var(--amber)' }">{{ cur.review_stage }}</b> 轮</span>
      </div>

      <div class="rv-sep" />

      <!-- ① 未作答 -->
      <template v-if="phase === 'answering'">
        <ReviewAnswer :key="cur.id" :item="cur" :disabled="busy" @change="body = $event" />
        <div class="wb-row rv-act">
          <span class="wb-muted rv-act__tip">{{ submitting && needsAi ? '这道题由 AI 批改，请稍等一会儿' : '提交后就不能再改了；直接看答案，这道题会回到第 1 轮' }}</span>
          <el-button :disabled="busy" @click="reveal"><template #icon><SvgIcon name="view_answer" :size="14" /></template>查看答案</el-button>
          <el-button type="primary" :disabled="!body" :loading="submitting" @click="submit">
            <template #icon><SvgIcon name="submit_answer" :size="14" /></template>{{ submitting ? '批改中…' : '提交答案' }}
          </el-button>
        </div>
      </template>

      <!-- AI 判不了：答案已展示，孩子对照后自评 -->
      <template v-else-if="phase === 'self_check'">
        <div class="wb-callout" style="--c: var(--indigo)"><b>对照答案，自己判断</b><span>这道题 AI 暂时没法批改，请对照下面的答案看看自己做得怎么样。</span></div>
        <div class="rv-ans"><ReviewAnswerView :view="answer" /></div>
        <div class="rate">
          <button type="button" class="rate__btn" style="--c: var(--green)" :disabled="busy" @click="selfJudge('correct')">我做对了<small>进入下一轮</small></button>
          <button type="button" class="rate__btn" style="--c: var(--amber)" :disabled="busy" @click="selfJudge('wrong')">我做错了<small>回到第 1 轮</small></button>
        </div>
      </template>

      <!-- ②③④ 已有结果 -->
      <template v-else>
        <div class="rv-fb" :class="{ 'rv-fb--ok': tone === 'ok' }">
          <div class="rv-fb__t">{{ feedbackTitle }}</div>
          <div v-if="aiReason" class="rv-fb__r"><WbTag color="var(--indigo)">AI 判断</WbTag><span>{{ aiReason }}</span></div>
          <div v-if="change" class="rv-fb__m">
            <span class="wb-mono wb-muted">{{ Math.round(change.mastery_before * 100) }}%</span>
            <MasteryBar :value="shownMastery" :height="8" />
            <b class="wb-mono" :style="{ color: tone === 'ok' ? 'var(--green)' : 'var(--amber)' }">{{ Math.round(change.mastery_after * 100) }}%</b>
          </div>
          <div v-if="change" class="wb-muted rv-fb__s">{{ change.status === 'mastered' ? '这道题已经攻克啦 🎉' : change.mastery_text }}<template v-if="change.next_review_at && change.status !== 'mastered'"> · 下次复习：{{ dayjs(change.next_review_at).format('M 月 D 日') }}</template></div>
        </div>
        <div v-if="answer" class="rv-ans"><ReviewAnswerView :view="answer" /></div>
        <div class="wb-row rv-act">
          <span v-if="!answer" class="wb-muted rv-act__tip">现在查看答案，不会影响这次的结果</span>
          <el-button v-if="!answer" :loading="revealing" @click="reveal"><template #icon><SvgIcon name="view_answer" :size="14" /></template>查看答案</el-button>
          <el-button v-if="!practiceOpen" @click="practiceOpen = true"><template #icon><SvgIcon name="sparkle" :size="14" /></template>举一反三</el-button>
          <el-button type="primary" @click="next"><template #icon><SvgIcon :name="hasMore ? 'next_question' : 'check_circle'" :size="14" /></template>{{ hasMore ? '下一题' : '完成' }}</el-button>
        </div>
      </template>
    </article>

    <!-- 举一反三：答题卡往左靠，右侧出现一组同知识点的新题 -->
    <ReviewPractice v-if="practiceOpen && cur && !done" ref="practiceRef" :key="cur.id" :record-id="cur.id" :student-id="acting.studentParam" @close="practiceOpen = false" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import dayjs from 'dayjs'
import StudentPickerBar from '@/components/StudentPickerBar.vue'
import ReviewSheet, { type SheetStatus } from '@/components/wrong-book/ReviewSheet.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import MasteryBar from '@/components/wrong-book/MasteryBar.vue'
import ReviewLadder from '@/components/wrong-book/ReviewLadder.vue'
import DifficultyBadge from '@/components/wrong-book/DifficultyBadge.vue'
import ReviewAnswer from '@/components/wrong-book/ReviewAnswer.vue'
import ReviewAnswerView from '@/components/wrong-book/ReviewAnswerView.vue'
import ReviewPractice from '@/components/wrong-book/ReviewPractice.vue'
import { wrongBookApi, type ReviewAnswerView as AnswerData, type ReviewChange, type ReviewItem, type ReviewSubmitBody } from '@/api/wrongBook'
import { useActingStudentStore } from '@/stores/actingStudent'
import QuestionFigure from '@/components/wrong-book/QuestionFigure.vue'
import { POWER_ICONS, POWER_NAMES, SOURCE_TYPES, powerColor, sourceText } from './constants'
import './wrongBook.css'

/** 单题的四种状态（docs 11 §3.2）：answering 未作答；self_check AI 判不了等自评；result 已有结果（提交 / 作答前查看 / 自评之后） */
type Phase = 'answering' | 'self_check' | 'result'
type Outcome = 'correct' | 'wrong' | 'unknown'

const router = useRouter()
const acting = useActingStudentStore()

const loading = ref(true)
const queue = ref<ReviewItem[]>([])
const done = ref(false)
const reviewed = ref(0)
const correct = ref(0)
const advanced = ref(0)
const reset = ref(0)

const phase = ref<Phase>('answering')
const practiceOpen = ref(false)
const practiceRef = ref<InstanceType<typeof ReviewPractice> | null>(null)
const body = ref<ReviewSubmitBody | null>(null)
const submitting = ref(false)
const revealing = ref(false)
const judging = ref(false)
const outcome = ref<Outcome>('correct')
const change = ref<ReviewChange | null>(null)
const aiReason = ref<string | null>(null)
const answer = ref<AnswerData | null>(null)
const shownMastery = ref(0)     // 掌握度条从「复习前」长到「复习后」

/** 答题卡：当前第几题（下标）、每题的结果、离开时保存的现场（回看做完的题要能还原结果和答案） */
const idx = ref(0)
const results = reactive<Record<string, Outcome | 'skipped'>>({})
interface Saved { phase: Phase; outcome: Outcome; change: ReviewChange | null; aiReason: string | null; answer: AnswerData | null; shownMastery: number }
const saved = reactive<Record<string, Saved>>({})

const cur = computed(() => queue.value[idx.value])
const sheetStatuses = computed<SheetStatus[]>(() => queue.value.map((q) => {
  const r = results[q.id]
  return !r ? 'pending' : r === 'correct' ? 'correct' : r === 'skipped' ? 'skipped' : 'wrong'
}))
/** 除当前题外还有没做的题：决定按钮是「下一题」还是「完成」 */
const hasMore = computed(() => queue.value.some((q, i) => i !== idx.value && !results[q.id]))
const busy = computed(() => submitting.value || revealing.value || judging.value)
const needsAi = computed(() => cur.value?.answer_mode === 'text')
const totalCount = computed(() => queue.value.length)
const tone = computed(() => (outcome.value === 'correct' ? 'ok' : 'warn'))
const feedbackTitle = computed(() => {
  if (outcome.value === 'correct') return '答对了，这道题往前走了一步'
  if (outcome.value === 'wrong') return '这次没答对，先看看解析吧，明天再来一次'
  return '不会也没关系，先把解析看懂，明天再来一次'
})
const summaryText = computed(() => (reset.value === 0 ? '今天的题都往前走了，继续保持！' : '回到第 1 轮的题，明天会再来一次，多看一遍就记住啦。'))

async function load() {
  if (!acting.currentId) return
  loading.value = true
  done.value = false
  reviewed.value = correct.value = advanced.value = reset.value = 0
  idx.value = 0
  for (const k of Object.keys(results)) delete results[k]
  for (const k of Object.keys(saved)) delete saved[k]
  try {
    queue.value = (await wrongBookApi.reviewToday({ student_id: acting.studentParam })).items
    resetCard()
  } finally { loading.value = false }
}

function resetCard() {
  practiceOpen.value = false
  phase.value = 'answering'
  body.value = null
  change.value = null
  aiReason.value = null
  answer.value = null
}

/** 记下一次「结果事件」（提交 / 作答前查看 / 自评），更新进度和小结的数字，并让掌握度条动起来 */
async function record(result: Outcome, c: ReviewChange) {
  outcome.value = result
  results[cur.value.id] = result
  change.value = c
  shownMastery.value = c.mastery_before
  reviewed.value++
  if (result === 'correct') correct.value++
  if (result === 'correct' && (c.stage_after > c.stage_before || !c.next_review_at)) advanced.value++
  if (result !== 'correct') reset.value++
  phase.value = 'result'
  await nextTick()
  requestAnimationFrame(() => { shownMastery.value = c.mastery_after })
}

async function submit() {
  if (!body.value) return
  submitting.value = true
  try {
    const r = await wrongBookApi.submitReview(cur.value.id, body.value, acting.studentParam)
    if (r.judged === 'need_self_check') {
      answer.value = { correct_answer: r.correct_answer, ai_solution: r.ai_solution, solution_text: r.solution_text }
      phase.value = 'self_check'
      return
    }
    aiReason.value = r.judged_by === 'ai' ? r.ai_reason : null
    await record(r.judged, r)
  } catch (e) { await handleError(e) } finally { submitting.value = false }
}

async function reveal() {
  const before = phase.value
  if (before === 'answering') {
    try {
      await ElMessageBox.confirm('看了答案，这道题将回到第 1 轮，确定吗？', '查看答案', { confirmButtonText: '确定看答案', cancelButtonText: '先不看', type: 'warning' })
    } catch { return }
  }
  revealing.value = true
  try {
    const r = await wrongBookApi.revealReview(cur.value.id, acting.studentParam)
    answer.value = { correct_answer: r.correct_answer, ai_solution: r.ai_solution, solution_text: r.solution_text }
    if (r.penalized && r.mastery_before !== undefined) await record('unknown', r as ReviewChange)
    else if (before === 'answering') phase.value = 'self_check'   // 已有待自评（AI 判不了时答案给过了）
  } catch (e) { await handleError(e) } finally { revealing.value = false }
}

async function selfJudge(result: 'correct' | 'wrong') {
  judging.value = true
  try {
    await record(result, await wrongBookApi.selfJudgeReview(cur.value.id, result, acting.studentParam))
  } catch (e) { await handleError(e) } finally { judging.value = false }
}

/** 这道题今天已经复习过了（比如另一个窗口先做了）：标记为已处理并跳到下一题，其余错误由拦截器提示 */
async function handleError(e: unknown) {
  if ((e as { response?: { status?: number } })?.response?.status === 409) { results[cur.value.id] = 'skipped'; await next() }
}

/** 跳到第 i 题：先结束举一反三（不留进行中的练习），保存当前题的现场，再还原目标题（做过的显示结果，没做的是空白答题区） */
async function goto(i: number) {
  if (i === idx.value || i < 0 || i >= queue.value.length) return
  await practiceRef.value?.finish()
  saved[cur.value.id] = { phase: phase.value, outcome: outcome.value, change: change.value, aiReason: aiReason.value, answer: answer.value, shownMastery: shownMastery.value }
  idx.value = i
  resetCard()
  const s = saved[cur.value.id]
  if (s) { phase.value = s.phase; outcome.value = s.outcome; change.value = s.change; aiReason.value = s.aiReason; answer.value = s.answer; shownMastery.value = s.shownMastery }
}

/** 下一题：从当前往后找第一道没做的（找到末尾再从头找）；都做完了就进入小结 */
async function next() {
  const n = queue.value.length
  for (let k = 1; k <= n; k++) {
    const i = (idx.value + k) % n
    if (i !== idx.value && !results[queue.value[i].id]) return goto(i)
  }
  await practiceRef.value?.finish()   // 举一反三没收起就结束：先把这组练习结束掉，不留进行中的
  done.value = true
}

onMounted(load)
</script>

<style scoped>
.rv-sheet { flex-shrink: 0; padding: 12px 16px 14px; }
.rv-sheet__top { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 10px; font-size: 13px; }
.rv-sheet__top > b { font-size: 15px; color: var(--text-1); }

/* 剩余空间上 35% / 下 65% 分配，相当于比正中间再往上偏 15%；卡片撑满空间时两端留白为 0，不会顶出去 */
.rv-stage { flex: 1 0 auto; display: flex; flex-direction: column; align-items: center; padding: 4px 0; }
.rv-stage::before, .rv-stage::after { content: ''; flex-shrink: 1; flex-basis: 0; }
.rv-stage::before { flex-grow: 35; }
.rv-stage::after { flex-grow: 65; }
/* 举一反三打开时：左右两栏，答题卡靠左，右侧是练习面板；顶部对齐，不再做垂直偏移 */
.rv-stage--split { flex: 1 1 0; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); gap: 16px; align-items: stretch; width: 100%; max-width: 1320px; margin: 0 auto; }
.rv-stage--split::before, .rv-stage--split::after { display: none; }
.rv-stage--split > .rv-card { max-width: none; margin: 0; align-self: start; max-height: 100%; overflow-y: auto; }   /* 左右各自在页面内滚动 */
.rv-card { position: relative; width: 100%; max-width: 760px; margin: 0 auto; overflow: hidden; }
.rv-center { text-align: center; }

/* 卡片：与「我的错题本」的 .q 一致 */
.q { display: flex; flex-direction: column; padding: 16px 18px 18px 21px; }
.q__top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.q__kps { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
.q__m { display: flex; align-items: center; gap: 10px; padding-top: 14px; font-size: 12px; color: var(--text-2); }
.q__foot { display: flex; align-items: center; gap: 10px; margin-top: 9px; font-size: 12px; color: var(--text-3); }
.q__src { display: inline-flex; align-items: center; gap: 5px; min-width: 0; flex: 1; }
.q__src :deep(.svg-icon) { flex-shrink: 0; opacity: 0.85; }
.q__src-t { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.q__round { flex-shrink: 0; }

.rv-stem { margin: 14px 0 4px; font-size: 17px; line-height: 1.85; color: var(--text-1); white-space: pre-wrap; }
.rv-img { width: 100%; max-height: 360px; margin-top: 10px; border-radius: 4px; }
.rv-sep { height: 1px; margin: 16px 0 0; background: var(--border); }
.rv-act { margin-top: 16px; flex-wrap: wrap; justify-content: flex-end; gap: 10px; }
.rv-act :deep(.el-button + .el-button) { margin-left: 0; }   /* 操作按钮靠右下角，提示语留在左边 */
.rv-act__tip { margin-right: auto; font-size: 12.5px; }
.rv-ans { margin-top: 14px; }

/* AI 判不了时的自评：给学生点的选择块（比 30px 按钮大，4px 圆角，语义色） */
.rate { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin-top: 14px; }
.rate__btn { padding: 14px 10px; border-radius: 4px; font: inherit; font-size: 15px; font-weight: 700; cursor: pointer; color: var(--c);
  border: 1px solid color-mix(in srgb, var(--c) 36%, transparent); background: color-mix(in srgb, var(--c) 9%, transparent); transition: background 0.15s, border-color 0.15s; }
.rate__btn small { display: block; margin-top: 3px; font-size: 12px; font-weight: 400; color: var(--text-2); }
.rate__btn:hover:not(:disabled) { background: color-mix(in srgb, var(--c) 18%, transparent); border-color: var(--c); }
.rate__btn:disabled { opacity: 0.5; cursor: not-allowed; }

.rv-fb { margin-top: 16px; padding: 10px 12px; border-radius: 4px; background: color-mix(in srgb, var(--amber) 9%, transparent); border: 1px solid color-mix(in srgb, var(--amber) 28%, transparent); }
.rv-fb--ok { background: color-mix(in srgb, var(--green) 9%, transparent); border-color: color-mix(in srgb, var(--green) 28%, transparent); }
.rv-fb__t { font-size: 14px; font-weight: 700; color: var(--text-1); }
.rv-fb__r { display: flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 13px; color: var(--text-2); }
.rv-fb__m { display: flex; align-items: center; gap: 12px; margin-top: 10px; }
.rv-fb__s { margin-top: 8px; font-size: 12.5px; }

.sum { display: flex; justify-content: center; gap: 14px; margin-bottom: 12px; }
.sum__i { min-width: 96px; padding: 10px 14px; border-radius: 4px; background: color-mix(in srgb, var(--c) 10%, transparent); border: 1px solid color-mix(in srgb, var(--c) 26%, transparent); }
.sum__i b { display: block; font-size: 24px; color: var(--c); }
.sum__i span { font-size: 12px; color: var(--text-2); }
.sum__t { margin-bottom: 14px; font-size: 13px; }

@media (max-width: 1100px) { .rv-stage--split { flex: 1 0 auto; grid-template-columns: minmax(0, 1fr); grid-template-rows: none; } .rv-stage--split > .rv-card { max-height: none; overflow: visible; } }
@media (max-width: 860px) { .rate { grid-template-columns: 1fr; } .sum { flex-wrap: wrap; } }
</style>
