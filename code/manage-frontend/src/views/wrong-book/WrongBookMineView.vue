<template>
  <div class="page-root wb-stack">
    <StudentPickerBar @change="reloadAll" />

    <!-- 概览：一块紧凑的面板——第一行「问候 / 关键数字 / 操作」，第二行「掌握之路」是一条分段进度条（不再是大柱状图） -->
    <div v-if="overview" class="surface wb-pad ov">
      <div class="ov__top">
        <div class="ov__who">
          <h1 class="ov__h1">{{ greeting }}，{{ who }}</h1>
          <p class="ov__p">{{ heroSub }}</p>
        </div>
        <div class="ov__stats">
          <div class="ov__stat" style="--c: var(--amber)"><b class="wb-mono">{{ overview.pending_count }}</b><span>待攻克</span></div>
          <div class="ov__stat" style="--c: var(--green)"><b class="wb-mono">{{ overview.mastered_count }}</b><span>已攻克</span></div>
          <div class="ov__stat" style="--c: var(--indigo)"><b class="wb-mono">{{ overview.today_review_count }}</b><span>今日复习</span></div>
          <button v-if="unconfirmed" type="button" class="ov__stat ov__stat--link" style="--c: var(--purple)" @click="router.push('/wrong-book/entry')">
            <b class="wb-mono">{{ unconfirmed }}</b><span>待确认 ›</span>
          </button>
        </div>
        <div class="ov__actions">
          <el-button type="primary" @click="router.push('/wrong-book/review')">开始今日复习</el-button>
          <el-button @click="router.push('/wrong-book/entry')"><SvgIcon name="add" :size="13" style="margin-right: 4px" />录入错题</el-button>
        </div>
      </div>

      <div class="ov__road">
        <div class="ov__bar" role="img" :aria-label="roadLabel">
          <i v-for="g in roadSegments" :key="g.label" :style="{ flexGrow: g.count, background: g.color, minWidth: g.count ? '6px' : '0' }" :title="g.tip" />
        </div>
        <div class="ov__legend">
          <span class="ov__legend-t"><SvgIcon name="wb_steps" :size="13" />掌握之路</span>
          <span v-for="g in roadSegments" :key="g.label" class="ov__lg" :class="{ 'is-zero': !g.count }" :title="g.tip">
            <i :style="{ background: g.color }" />{{ g.label }}<b class="wb-mono">{{ g.count }}</b>
          </span>
        </div>
      </div>
    </div>

    <!-- 筛选 -->
    <div class="filters">
      <WbSeg v-model="query.status" :options="[{ label: `待攻克 ${overview?.pending_count ?? ''}`.trim(), value: 'pending' }, { label: `已攻克 ${overview?.mastered_count ?? ''}`.trim(), value: 'mastered' }]" @update:model-value="search" />
      <WbSeg v-model="query.subject_code" :options="[{ label: '全部学科', value: '' }, ...SUBJECTS.map((s) => ({ label: s.name, value: s.code }))]" @update:model-value="search" />
      <WbSeg v-model="query.source" :options="[{ label: '全部来源', value: 'all' }, { label: '平台训练', value: 'training' }, { label: '我录入的', value: 'external' }]" @update:model-value="search" />
      <el-input v-model="query.keyword" clearable placeholder="搜索题干" class="wb-sp" style="width: 200px" @keyup.enter="search" @clear="search" />
    </div>

    <!-- 错题卡片 -->
    <div v-loading="loading" class="cards">
      <el-empty v-if="!loading && !items.length" :description="query.status === 'pending' ? '还没有待攻克的错题' : '还没有已攻克的错题'" class="surface" />
      <article v-for="it in items" :key="it.id" class="surface q" :class="{ 'q--star': it.teacher_flag }" :style="{ '--c': powerColor(it.power) }" @click="openDetail(it.id)">
        <span class="wb-stripe" />
        <div class="q__top">
          <WbTag :color="reviewState(it).color" dot>{{ reviewState(it).text }}</WbTag>
          <WbTag v-if="it.teacher_flag" color="var(--amber)">★ 老师重点</WbTag>
          <WbTag>{{ it.subject }}</WbTag>
          <DifficultyBadge :difficulty="it.difficulty" />
          <WbTag v-if="it.power" :color="powerColor(it.power)" class="wb-sp"><SvgIcon :name="POWER_ICONS[it.power]" :size="12" />{{ POWER_NAMES[it.power] }}</WbTag>
          <WbTag v-else-if="it.error_cause_name" class="wb-sp">{{ it.error_cause_name }}</WbTag>
        </div>
        <el-tooltip :content="it.stem_preview" placement="top" :show-after="250" :disabled="!clamped[it.id]" popper-class="wb-stem-tip">
          <div class="q__stem" @mouseenter="checkClamp($event, it.id)">{{ it.stem_preview }}</div>
        </el-tooltip>
        <div class="q__kps">
          <WbTag v-for="k in it.knowledge_points.slice(0, 3)" :key="k.id" color="var(--indigo)">{{ k.name }}</WbTag>
        </div>
        <div class="q__m">
          <span class="wb-mono">{{ Math.round(it.mastery_prob * 100) }}%</span>
          <MasteryBar :value="it.mastery_prob" />
          <ReviewLadder :stage="it.review_stage" :mastered="it.status === 'mastered'" :overdue="it.overdue_days > 0" />
        </div>
        <div class="q__foot">
          <span class="q__src" :title="sourceText(it.source_type, it.source_note)">
            <SvgIcon :name="(SOURCE_TYPES[it.source_type] ?? SOURCE_TYPES.training).icon" :size="12" />
            <span class="q__src-t">{{ sourceText(it.source_type, it.source_note) }}<template v-if="it.error_cause_name"> · 错因：{{ it.error_cause_name }}</template></span>
          </span>
          <span class="q__round"><template v-if="it.status === 'mastered'">已掌握</template><template v-else>第 <b class="wb-round-n" :style="{ '--c': it.overdue_days > 0 ? 'var(--red)' : 'var(--amber)' }">{{ it.review_stage }}</b> 轮</template></span>
        </div>
        <div v-if="it.teacher_note" class="q__note">老师说：{{ it.teacher_note }}</div>
      </article>
    </div>
    <el-pagination v-if="total > query.size" v-model:current-page="query.page" :page-size="query.size" :total="total" layout="prev, pager, next" class="pager" @current-change="load" />

    <!-- 详情抽屉 -->
    <el-drawer v-model="drawer" size="540px" title="错题详情" destroy-on-close>
      <div v-if="detail" class="dt">
        <div class="wb-row wb-wrap">
          <WbTag :color="reviewState(detail).color" dot>{{ reviewState(detail).text }}</WbTag>
          <WbTag v-if="detail.teacher_flag" color="var(--amber)">★ 老师重点</WbTag>
        </div>
        <h3 class="dt__stem">{{ detail.stem }}</h3>
        <div class="dt__src"><SvgIcon :name="(SOURCE_TYPES[detail.source_type] ?? SOURCE_TYPES.training).icon" :size="12" />来源：{{ sourceText(detail.source_type, detail.source_note) }}</div>
        <div class="wb-row wb-wrap" style="margin-top: 8px">
          <WbTag>{{ detail.subject }}</WbTag>
          <WbTag v-for="k in detail.knowledge_points" :key="k.id" color="var(--indigo)">{{ k.name }}</WbTag>
          <WbTag v-if="detail.power" :color="powerColor(detail.power)"><SvgIcon :name="POWER_ICONS[detail.power]" :size="12" />{{ detail.power_tip }}</WbTag>
        </div>
        <el-image v-if="detail.image" :src="detail.image" :preview-src-list="[detail.image]" fit="contain" class="dt__img" />

        <div class="surface dt__mastery">
          <div class="wb-row">
            <span class="wb-mono dt__pct" :style="{ color: masteryColor(detail.mastery_prob) }">{{ Math.round(detail.mastery_prob * 100) }}%</span>
            <div style="flex: 1"><MasteryBar :value="detail.mastery_prob" :height="8" /><div class="wb-muted" style="font-size: 12px; margin-top: 6px">{{ detail.mastery_text }}</div></div>
          </div>
          <div class="wb-row" style="margin-top: 10px; justify-content: space-between">
            <span class="wb-muted" style="font-size: 12px">复习进度 · 第 <b class="wb-round-n" :style="{ '--c': detail.overdue_days > 0 ? 'var(--red)' : 'var(--amber)' }">{{ detail.review_stage }}</b> 轮</span>
            <ReviewLadder :stage="detail.review_stage" :mastered="detail.status === 'mastered'" :overdue="detail.overdue_days > 0" />
          </div>
        </div>

        <div v-if="detail.teacher_note" class="wb-callout" style="--c: var(--amber); margin-top: 10px"><b>★ 老师说</b><span>{{ detail.teacher_note }}</span></div>

        <h4>错因</h4>
        <div class="wb-row wb-wrap">
          <el-select v-model="causeDraft" clearable placeholder="选择错因" style="width: 220px" :loading="savingCause" @change="saveCause">
            <el-option v-for="c in detail.cause_options" :key="c.code" :label="c.name" :value="c.code" />
          </el-select>
          <WbTag v-if="detail.error_cause_source === 'ai'" color="var(--indigo)"><SvgIcon name="sparkle" :size="12" style="margin-right: 4px" />AI 判断</WbTag>
          <WbTag v-else-if="detail.error_cause_source === 'student'">我选的</WbTag>
          <WbTag v-if="detail.power" :color="powerColor(detail.power)"><SvgIcon :name="POWER_ICONS[detail.power]" :size="12" />{{ detail.power_tip }}</WbTag>
        </div>
        <div v-if="detail.error_cause_source === 'ai' && detail.error_cause_reason" class="wb-muted dt__why">AI 的依据：{{ detail.error_cause_reason }}。判断不准的话，可以直接改。</div>
        <div v-else-if="!detail.error_cause && detail.error_cause_source !== 'student'" class="wb-muted dt__why">还没有判断出错因，可以自己选一个。</div>

        <template v-if="detail.student_answer"><h4>我的错误解答</h4><div class="dt__txt">{{ detail.student_answer }}</div></template>
        <template v-if="detail.ai_solution"><h4>AI 解答</h4><AiSolutionCard :solution="detail.ai_solution" /></template>
        <template v-else-if="detail.correct_answer"><h4>参考答案</h4><div class="dt__txt">{{ detail.correct_answer }}</div></template>

        <h4>我的笔记</h4>
        <el-input v-model="noteDraft" type="textarea" :autosize="{ minRows: 3 }" maxlength="500" show-word-limit resize="none" placeholder="记下这道题的关键点" />
        <div class="wb-row" style="margin-top: 8px; justify-content: flex-end"><el-button type="primary" :loading="savingNote" @click="saveNote">保存笔记</el-button></div>

        <template v-if="detail.review_logs.length">
          <h4>复习记录</h4>
          <div v-for="(l, i) in detail.review_logs" :key="i" class="dt__log">
            <span class="wb-mono wb-muted">{{ formatTime(l.created_at) }}</span>
            <WbTag :color="RESULT_COLOR[l.result]" dot>{{ logText(l) }}</WbTag>
            <span class="wb-mono wb-muted">掌握 {{ Math.round(l.mastery_after * 100) }}%</span>
          </div>
        </template>
      </div>
      <template v-if="detail" #footer>
        <div class="dt__foot">
          <el-button v-if="detail.source_type !== 'training'" type="danger" plain :loading="busyAction === 'remove'" :disabled="!!busyAction" @click="removeItem">
            <template #icon><SvgIcon name="delete" :size="14" /></template>移出错题本
          </el-button>
          <el-button v-if="detail.status !== 'mastered'" type="primary" :loading="busyAction === 'master'" :disabled="!!busyAction" @click="markMastered">
            <template #icon><SvgIcon name="check_circle" :size="14" /></template>标记已掌握
          </el-button>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import dayjs from 'dayjs'
import StudentPickerBar from '@/components/StudentPickerBar.vue'
import AiSolutionCard from '@/components/AiSolutionCard.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import MasteryBar from '@/components/wrong-book/MasteryBar.vue'
import ReviewLadder from '@/components/wrong-book/ReviewLadder.vue'
import { wrongBookApi, type Overview, type WrongItem, type WrongItemDetail } from '@/api/wrongBook'
import { useActingStudentStore } from '@/stores/actingStudent'
import { useAuthStore } from '@/stores/auth'
import { POWER_ICONS, POWER_NAMES, ROAD_STEPS, SOURCE_TYPES, SUBJECTS, powerColor, sourceText } from './constants'
import DifficultyBadge from '@/components/wrong-book/DifficultyBadge.vue'
import './wrongBook.css'

const router = useRouter()
const acting = useActingStudentStore()
const authStore = useAuthStore()

const RESULT_TEXT: Record<string, string> = { correct: '做对了', wrong: '做错了', unknown: '不会做' }
/** 复习记录的文案：手动标记单独写明；举一反三加前缀，免得和正式复习混淆 */
const logText = (l: { method: string; result: string }) => (l.method === 'manual' ? '手动标记已掌握' : `${l.method === 'practice' ? '举一反三 · ' : ''}${RESULT_TEXT[l.result]}`)
const RESULT_COLOR: Record<string, string> = { correct: 'var(--green)', wrong: 'var(--amber)', unknown: 'var(--text-2)' }

const overview = ref<Overview | null>(null)
const items = ref<WrongItem[]>([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ status: 'pending', subject_code: '', source: 'all', keyword: '', page: 1, size: 12 })

/** 题干最多显示两行，超出省略；只有真的被省略了，悬停才弹出 tooltip 显示全文 */
const clamped = reactive<Record<string, boolean>>({})
function checkClamp(e: MouseEvent, id: string) {
  const el = e.currentTarget as HTMLElement
  clamped[id] = el.scrollHeight > el.clientHeight + 1
}

const drawer = ref(false)
const detail = ref<WrongItemDetail | null>(null)
const noteDraft = ref('')
const savingNote = ref(false)
const causeDraft = ref<string | null>(null)
const savingCause = ref(false)
const busyAction = ref<'remove' | 'master' | null>(null)   // 抽屉底部两个操作哪个在进行

const who = computed(() => acting.current?.nickname || authStore.user?.username || '同学')
const greeting = computed(() => { const h = new Date().getHours(); return h < 6 ? '夜深了' : h < 12 ? '上午好' : h < 18 ? '下午好' : '晚上好' })
const heroSub = computed(() => {
  const n = overview.value?.today_review_count ?? 0
  return n > 0 ? `今天有 ${n} 道题到期，大约 ${Math.max(1, Math.round(n * 1.25))} 分钟能复习完。` : '今天没有到期的题，可以录入新的错题，或看看已有的错题。'
})

/** 「掌握之路」：1~6 轮 + 已掌握，一条分段进度条（分段宽度 = 题数占比）+ 一行图例 */
const roadSegments = computed(() => {
  const o = overview.value
  if (!o) return []
  const stages = ROAD_STEPS.map((st, i) => ({ label: st.label, color: st.color, count: o.stages[i] ?? 0, tip: `${st.label} · 复习间隔 ${st.days} · ${o.stages[i] ?? 0} 道` }))
  return [...stages, { label: '已掌握', color: 'var(--green)', count: o.mastered_count, tip: `已掌握（掌握概率 ≥ ${Math.round(o.mastery_threshold * 100)}%）· ${o.mastered_count} 道` }]
})
const roadLabel = computed(() => '掌握之路：' + roadSegments.value.map((g) => `${g.label} ${g.count} 道`).join('，'))
const unconfirmed = computed(() => (overview.value?.to_confirm_count ?? 0) + (overview.value?.parsing_count ?? 0))

/** 复习状态标签：已逾期（橙）/ 今天复习（琥珀）/ 明天 · N 天后复习（天蓝）/ 已掌握（绿） */
function reviewState(it: Pick<WrongItem, 'status' | 'overdue_days' | 'next_review_at'>) {
  if (it.status === 'mastered') return { text: '已掌握', color: 'var(--green)' }
  if (!it.next_review_at) return { text: '复习已完成', color: 'var(--green)' }
  if (it.overdue_days > 0) return { text: `已逾期 ${it.overdue_days} 天`, color: 'var(--red)' }
  const days = dayjs(it.next_review_at).startOf('day').diff(dayjs().startOf('day'), 'day')
  if (days <= 0) return { text: '今天复习', color: 'var(--amber)' }
  return { text: days === 1 ? '明天复习' : `${days} 天后复习`, color: 'var(--sky)' }   // 天蓝：比主色薰衣草蓝更醒目，又和逾期（橙）、今天（琥珀）、已掌握（绿）分得开
}
const masteryColor = (p: number) => (p >= 0.8 ? 'var(--green)' : p >= 0.4 ? 'var(--teal)' : 'var(--amber)')
const formatTime = (t: string) => dayjs(t).format('MM-DD HH:mm')

async function load() {
  if (!acting.currentId) return
  loading.value = true
  try {
    const r = await wrongBookApi.items({ student_id: acting.studentParam, ...query, subject_code: query.subject_code || undefined, keyword: query.keyword || undefined })
    items.value = r.items
    total.value = r.total
  } finally { loading.value = false }
}
function search() { query.page = 1; load() }
async function reloadAll() {
  if (!acting.currentId) return
  overview.value = await wrongBookApi.overview({ student_id: acting.studentParam })
  await load()
}

async function openDetail(id: string) {
  detail.value = await wrongBookApi.itemDetail(id, acting.studentParam)
  noteDraft.value = detail.value.note || ''
  causeDraft.value = detail.value.error_cause?.code ?? null
  drawer.value = true
}
/** 学生改错因：保存后刷新详情和列表卡片（色带、五力标签、「错因」行都会跟着变），改过的 AI 不再覆盖 */
async function saveCause(code: string | null) {
  if (!detail.value) return
  savingCause.value = true
  try {
    await wrongBookApi.saveCause(detail.value.id, code || null, acting.studentParam)
    detail.value = await wrongBookApi.itemDetail(detail.value.id, acting.studentParam)
    causeDraft.value = detail.value.error_cause?.code ?? null
    await load()
    ElMessage.success('错因已更新')
  } catch { causeDraft.value = detail.value?.error_cause?.code ?? null } finally { savingCause.value = false }
}

/** 标记已掌握：只把状态改成已攻克，掌握概率和复习日程不动；之后再作答，状态仍按概率重新判断 */
async function markMastered() {
  if (!detail.value) return
  try {
    await ElMessageBox.confirm('标记后这道题会算作已掌握，但系统算出的掌握概率不变，仍会按计划安排复习。确定吗？', '标记已掌握', { confirmButtonText: '确定标记', cancelButtonText: '先不', type: 'info' })
  } catch { return }
  busyAction.value = 'master'
  try {
    await wrongBookApi.markMastered(detail.value.id, acting.studentParam)
    detail.value = await wrongBookApi.itemDetail(detail.value.id, acting.studentParam)
    await reloadAll()
    ElMessage.success('已标记为已掌握')
  } catch { /* 拦截器已提示 */ } finally { busyAction.value = null }
}

/** 移出错题本：只有自己录入的题可以移出；移出后列表、今日复习里都看不到 */
async function removeItem() {
  if (!detail.value) return
  try {
    await ElMessageBox.confirm('移出后，这道题不会再出现在错题本和今日复习里。确定吗？', '移出错题本', { confirmButtonText: '确定移出', cancelButtonText: '先不', type: 'warning' })
  } catch { return }
  busyAction.value = 'remove'
  try {
    await wrongBookApi.removeItem(detail.value.id, acting.studentParam)
    drawer.value = false
    await reloadAll()
    ElMessage.success('已移出错题本')
  } catch { /* 拦截器已提示 */ } finally { busyAction.value = null }
}

async function saveNote() {
  if (!detail.value) return
  savingNote.value = true
  try {
    await wrongBookApi.saveNote(detail.value.id, noteDraft.value || null, acting.studentParam)
    detail.value.note = noteDraft.value || null
    ElMessage.success('笔记已保存')
  } catch { /* */ } finally { savingNote.value = false }
}

onMounted(reloadAll)
</script>

<style scoped>
/* 概览面板：两行。第一行 问候 | 关键数字（竖线分隔，不套框）| 操作；第二行 掌握之路 = 一条 8px 的分段进度条 + 一行图例 */
.ov__top { display: flex; align-items: center; gap: 20px; flex-wrap: wrap; }
.ov__who { flex: 1 1 220px; min-width: 0; }
.ov__h1 { margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-1); }
.ov__p { margin: 3px 0 0; font-size: 12.5px; color: var(--text-2); }
.ov__stats { display: flex; align-items: center; }
.ov__stat { display: flex; align-items: baseline; gap: 6px; padding: 0 18px; border: 0; border-left: 1px solid var(--border-hover); background: transparent; font: inherit; }
.ov__stat:first-child { border-left: 0; padding-left: 0; }
.ov__stat b { font-size: 22px; line-height: 1.1; font-weight: 700; color: var(--c); }
.ov__stat span { font-size: 12px; color: var(--text-2); white-space: nowrap; }
.ov__stat--link { cursor: pointer; }
.ov__stat--link:hover span { color: var(--text-1); }
.ov__actions { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.ov__actions .el-button + .el-button { margin-left: 0; }

.ov__road { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border); }
.ov__bar { display: flex; gap: 2px; height: 8px; border-radius: 4px; overflow: hidden; background: color-mix(in srgb, var(--text-3) 22%, transparent); }
.ov__bar i { display: block; flex-basis: 0; height: 100%; transition: flex-grow 0.6s ease; }
.ov__legend { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; margin-top: 8px; font-size: 12px; color: var(--text-2); }
.ov__legend-t { display: inline-flex; align-items: center; gap: 5px; margin-right: 4px; font-weight: 600; color: var(--text-1); }
.ov__legend-t :deep(.svg-icon) { color: var(--indigo); }
.ov__lg { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.ov__lg i { width: 7px; height: 7px; border-radius: 50%; }
.ov__lg b { font-weight: 600; color: var(--text-1); }
.ov__lg.is-zero { opacity: 0.45; }

@media (max-width: 900px) { .ov__stats { width: 100%; } .ov__actions { width: 100%; } }

.filters { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; flex-shrink: 0; }

/* 卡片 */
/* 卡片网格：高度由内容决定，不能被压缩（没有 min-height，页面 flex-shrink: 0 见 wb-stack） */
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); grid-auto-rows: 1fr; align-content: start; gap: 10px; }   /* 1fr：所有行等高，每张卡片高度统一 */
.cards > .q { min-height: min-content; }
.cards > .el-empty { grid-column: 1 / -1; }
/* 卡片纵向 flex：上半（标签 / 题干 / 知识点）按内容排，下半（掌握度进度条 + 第几轮 / 错因）固定在卡片底部，
   同一行的卡片题干长短不同时，进度条和「第 N 轮」仍然上下对齐 */
.q { position: relative; display: flex; flex-direction: column; padding: 14px 15px 15px 18px; cursor: pointer; overflow: hidden; transition: border-color 0.15s; }
.q:hover { border-color: color-mix(in srgb, var(--c) 40%, var(--border-hover)) !important; }
.q--star { background-image: linear-gradient(160deg, color-mix(in srgb, var(--amber) 9%, transparent), transparent 55%); }
.q__top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
/* 题干最多占两行（按实际行数显示，不硬撑空白），超出省略；全文在悬停 tooltip 里看。卡片等高由网格 1fr 保证 */
.q__stem { margin: 9px 0; max-height: 46.2px; font-size: 14px; line-height: 1.65; color: var(--text-1); overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; word-break: break-word; }
.q__kps { display: flex; gap: 6px; flex-wrap: wrap; }
.q__m { display: flex; align-items: center; gap: 10px; margin-top: auto; padding-top: 11px; font-size: 12px; color: var(--text-2); }
/* 底部元信息：来源（小图标 + 弱化文字，放不下时省略）+ 错因，右侧是第几轮；来源不再做成标签 */
.q__foot { display: flex; align-items: center; gap: 10px; margin-top: 9px; font-size: 12px; color: var(--text-3); }
.q__src { display: inline-flex; align-items: center; gap: 5px; min-width: 0; flex: 1; }
.q__src :deep(.svg-icon) { flex-shrink: 0; opacity: 0.85; }
.q__src-t { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.q__round { flex-shrink: 0; }
.dt__foot { display: flex; justify-content: flex-end; gap: 10px; }
.dt__foot :deep(.el-button + .el-button) { margin-left: 0; }
.q__note { margin-top: 9px; padding: 5px 9px; border-radius: 4px; font-size: 12.5px; color: var(--amber); background: color-mix(in srgb, var(--amber) 10%, transparent); }
.pager { justify-content: center; }

/* 抽屉 */
.dt__stem { margin: 12px 0 0; font-size: 16px; line-height: 1.6; font-weight: 700; color: var(--text-1); white-space: pre-wrap; }
.dt__img { width: 100%; margin-top: 10px; border-radius: 4px; }
.dt__mastery { margin-top: 14px; padding: 14px 15px; }
.dt__pct { font-size: 28px; font-weight: 700; }
.dt h4 { margin: 18px 0 8px; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-3); }
.dt__txt { font-size: 14px; line-height: 1.75; color: var(--text-1); white-space: pre-wrap; }
.dt__src { display: flex; align-items: center; gap: 5px; margin-top: 8px; font-size: 12.5px; color: var(--text-3); }
.dt__why { margin-top: 8px; font-size: 12.5px; line-height: 1.6; }
.dt__log { display: flex; align-items: center; gap: 14px; padding: 5px 0; font-size: 12.5px; }

</style>
