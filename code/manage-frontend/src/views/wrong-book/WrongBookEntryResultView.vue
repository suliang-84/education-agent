<template>
  <div class="page-root wb-stack">
    <div class="wb-row wb-wrap res-top form-topbar">
      <el-button @click="router.push('/wrong-book/entry')">← 返回录入</el-button>
      <div class="flow">
        <template v-for="(st, i) in steps" :key="st.label">
          <span v-if="i" class="flow__line" />
          <span class="flow__item" :class="'is-' + st.state"><b>{{ st.state === 'done' ? '✓' : i + 1 }}</b>{{ st.label }}</span>
        </template>
      </div>

      <!-- 操作按钮在右上角（核对完直接点，不用滚到页面底部） -->
      <div v-if="view && !readonly && (view.status === 'to_confirm' || view.status === 'failed')" class="wb-row wb-sp res-actions">
        <el-button v-if="view.status === 'to_confirm'" :loading="busy" @click="retry"><SvgIcon name="slot_review" :size="14" style="margin-right: 4px" />重新识别</el-button>
        <el-button :loading="busy" @click="discard"><SvgIcon name="pause" :size="14" style="margin-right: 4px" />暂不入本</el-button>
        <el-button type="primary" :loading="busy" :disabled="!draft.stem.trim() || !isCauseFilled(draft.cause)" :title="isCauseFilled(draft.cause) ? '确认后进入「我的错题本」，明天开始复习' : '请先选择错因（不确定可选「不确定，让 AI 判断」）'" @click="confirm"><SvgIcon name="check_circle" :size="14" style="margin-right: 4px" />确认入本</el-button>
      </div>
    </div>

    <div v-if="!view" class="surface wb-pad"><el-skeleton :rows="6" animated /></div>

    <template v-else>
      <!-- 进行中 -->
      <div v-if="view.status === 'parsing' || view.status === 'analyzing'" class="surface wb-pad res-wait">
        <span class="res-spinner" />
        <div class="res-wait__t">{{ view.status === 'parsing' ? '正在识别题目…' : '正在分析并生成 AI 解答…' }}</div>
        <div class="res-wait__s">一般几十秒内完成，可以先离开，稍后在「录入错题」页的右侧列表里继续。</div>
        <div v-if="waitedLong" class="res-wait__s res-wait__s--warn">等待时间有点长了，AI 服务可能比较忙，可以稍后再回来看。</div>
      </div>

      <!-- 失败 -->
      <div v-else-if="view.status === 'failed'" class="surface wb-pad">
        <el-alert type="error" :closable="false" show-icon title="没有识别成功" :description="view.fail_reason || '请重试，或手动补充题干后入本'" />
        <div class="wb-row" style="margin-top: 12px">
          <el-button type="primary" :loading="busy" @click="retry">重新识别</el-button>
          <span class="wb-muted" style="font-size: 12.5px">也可以直接在下面补充题干后入本</span>
        </div>
      </div>

      <div v-if="view.status === 'confirmed'" class="wb-callout" style="--c: var(--green)">
        <b>已确认入本</b><span>明天开始进入复习。</span><router-link to="/wrong-book/mine" class="res-link">去我的错题本 ›</router-link>
      </div>

      <!-- 核对 -->
      <template v-if="view.status === 'to_confirm' || view.status === 'failed' || view.status === 'confirmed'">
        <div class="surface wb-pad">
          <div v-if="view.needs_attention && view.status === 'to_confirm'" class="wb-callout" style="--c: var(--amber); margin-bottom: 14px">
            <b>有几项把握不大</b><span>知识点或错因用橙色边框标出了，请重点看一眼。</span>
          </div>
          <div class="res-grid" :class="{ 'res-grid--noimg': !view.image }">
            <div v-if="view.image" class="res-img"><el-image :src="view.image" fit="contain" :preview-src-list="[view.image]" /><div class="wb-muted res-img__cap">原图 · 点击放大</div></div>
            <div class="res-form">
              <div class="wb-field"><label>题干（可修改）</label>
                <el-input v-model="draft.stem" type="textarea" :autosize="{ minRows: 3 }" maxlength="5000" resize="none" :disabled="readonly" />
              </div>
              <div class="res-row3">
                <div class="wb-field" :class="{ 'is-warn': kpWarn }"><label>知识点<i v-if="kpWarn">没映射上，请选择</i></label>
                  <el-select v-model="draft.kps" multiple filterable :multiple-limit="5" placeholder="选择知识点" :disabled="readonly" style="width: 100%">
                    <el-option v-for="k in view.kp_candidates" :key="k.id" :label="k.name" :value="k.id" />
                  </el-select>
                </div>
                <div class="wb-field"><label>题型</label>
                  <el-select v-model="draft.question_type" clearable placeholder="题型" :disabled="readonly" style="width: 100%">
                    <el-option v-for="(n, k) in QUESTION_TYPES" :key="k" :label="n" :value="k" />
                  </el-select>
                </div>
                <div class="wb-field"><label>难度</label>
                  <el-select v-model="draft.difficulty" clearable placeholder="难度" :disabled="readonly" style="width: 100%">
                    <el-option v-for="(n, k) in DIFFICULTIES" :key="k" :label="n" :value="k" />
                  </el-select>
                </div>
              </div>
              <div class="wb-field" :class="{ 'is-warn': view.status === 'to_confirm' && !readonly && !isCauseFilled(draft.cause) }"><label><b class="wb-req">*</b>错因</label>
                <div class="wb-row wb-wrap">
                  <CauseSelect v-model="draft.cause" :options="view.cause_options" :disabled="readonly" />
                  <WbTag v-if="causePower" :color="POWER_COLORS[causePower]"><SvgIcon :name="POWER_ICONS[causePower]" :size="12" />这题主要练「{{ POWER_NAMES[causePower] }}」</WbTag>
                </div>
              </div>
              <div v-if="view.student_answer || view.student_note" class="wb-callout" style="--c: var(--text-3)">
                <b style="color: var(--text-2)">我填写的</b>
                <span><template v-if="view.student_answer">错误解答：{{ view.student_answer }}</template><template v-if="view.student_note"> · 卡在：{{ view.student_note }}</template></span>
              </div>
            </div>
          </div>
        </div>

        <AiSolutionCard :solution="view.ai_solution" :can-regenerate="view.status !== 'failed' && !!view.stem_text" :regenerating="regenerating" @regenerate="regenerate" />

      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import AiSolutionCard from '@/components/AiSolutionCard.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import CauseSelect from '@/components/wrong-book/CauseSelect.vue'
import { causeBody, choiceFrom, emptyChoice, isCauseFilled, type CauseChoice } from '@/components/wrong-book/causeChoice'
import { wrongBookApi, type ExternalView } from '@/api/wrongBook'
import { useActingStudentStore } from '@/stores/actingStudent'
import { DIFFICULTIES, POWER_COLORS, POWER_ICONS, POWER_NAMES, QUESTION_TYPES } from './constants'
import './wrongBook.css'

const route = useRoute()
const router = useRouter()
const acting = useActingStudentStore()
const id = route.params.id as string

const view = ref<ExternalView | null>(null)
const draft = reactive<{ stem: string; kps: number[]; question_type: string | null; difficulty: string | null; cause: CauseChoice }>({
  stem: '', kps: [], question_type: null, difficulty: null, cause: emptyChoice(),
})
const busy = ref(false)
const regenerating = ref(false)
const waitedLong = ref(false)
let timer: ReturnType<typeof setInterval> | undefined
let started = Date.now()

const readonly = computed(() => view.value?.status === 'confirmed')
// 三步进度：识别题干 → 分析与解答 → 核对确认；done 绿、now 琥珀（正在做 / 等你核对）、failed 橙
type StepState = 'done' | 'now' | 'wait' | 'bad'
const STEP_STATES: Record<string, StepState[]> = {
  parsing: ['now', 'wait', 'wait'], analyzing: ['done', 'now', 'wait'], to_confirm: ['done', 'done', 'now'],
  failed: ['bad', 'wait', 'wait'], confirmed: ['done', 'done', 'done'],
}
const steps = computed(() => {
  const st = STEP_STATES[view.value?.status ?? 'parsing']
  return ['识别题干', '分析与解答', '核对确认'].map((label, i) => ({ label, state: st[i] }))
})
const kpWarn = computed(() => view.value?.status === 'to_confirm' && !draft.kps.length)
const causePower = computed(() => {
  const c = view.value?.error_cause
  return c && draft.cause.mode === 'pick' && c.code === draft.cause.code ? c.power : null
})

function fillDraft(v: ExternalView) {
  draft.stem = v.stem_text
  draft.kps = v.knowledge_points.map((k) => k.id)
  draft.question_type = v.question_type
  draft.difficulty = v.difficulty
  draft.cause = choiceFrom(v)
}

async function load(first = false) {
  const prev = view.value?.status
  view.value = await wrongBookApi.getExternal(id, acting.studentParam)
  const busyNow = view.value.status === 'parsing' || view.value.status === 'analyzing'
  if (first || (prev && (prev === 'parsing' || prev === 'analyzing') && !busyNow)) fillDraft(view.value)
  waitedLong.value = busyNow && Date.now() - started > 60000
  if (!busyNow && timer) { clearInterval(timer); timer = undefined }
}

function startPolling() {
  started = Date.now()
  if (!timer) timer = setInterval(() => load().catch(() => {}), 2000)
}

function body() {
  return { stem: draft.stem, knowledge_point_ids: draft.kps, question_type: draft.question_type, difficulty: draft.difficulty, ...causeBody(draft.cause) }
}

async function confirm() {
  if (!draft.kps.length) {
    try { await ElMessageBox.confirm('还没有选择知识点，入本后这道题不会出现在按知识点的统计里。仍要入本吗？', '提示', { confirmButtonText: '仍要入本', cancelButtonText: '去选择', type: 'warning' }) } catch { return }
  }
  busy.value = true
  try {
    await wrongBookApi.confirmExternal(id, body(), acting.studentParam)
    ElMessage.success('已入本，明天开始进入复习')
    router.push('/wrong-book/mine')
  } catch { /* 拦截器已提示 */ } finally { busy.value = false }
}

async function discard() {
  try { await ElMessageBox.confirm('暂不入本的题会被清除，确定吗？', '提示', { type: 'warning' }) } catch { return }
  busy.value = true
  try {
    await wrongBookApi.discardExternal(id, acting.studentParam)
    router.push('/wrong-book/entry')
  } catch { /* */ } finally { busy.value = false }
}

async function retry() {
  busy.value = true
  try {
    await wrongBookApi.retryExternal(id, acting.studentParam)
    await load(true)
    startPolling()
  } catch { /* */ } finally { busy.value = false }
}

async function regenerate(power: string | null) {
  regenerating.value = true
  try {
    const r = await wrongBookApi.regenerateSolution(id, power, acting.studentParam)
    if (view.value) view.value.ai_solution = r.ai_solution
  } catch { /* */ } finally { regenerating.value = false }
}

onMounted(async () => {
  await load(true)
  const s = view.value?.status
  if (s === 'parsing' || s === 'analyzing') startPolling()
})
onBeforeUnmount(() => timer && clearInterval(timer))
</script>
<style scoped>
.res-top { flex-shrink: 0; }
.res-actions { flex-shrink: 0; }
/* 三步进度：done 绿 / now 琥珀 / bad 橙 */
.flow { display: flex; align-items: center; flex-wrap: wrap; row-gap: 8px; margin-left: 6px; }
.flow__line { flex: 0 0 28px; height: 1px; background: var(--border-strong); }
.flow__item { display: inline-flex; align-items: center; gap: 6px; height: 30px; padding: 0 12px; border-radius: 4px; font-size: 13px; color: var(--text-2);
  border: 1px solid var(--border-hover); background: color-mix(in srgb, var(--bg-surface) 40%, transparent); }
.flow__item b { display: grid; place-items: center; width: 14px; height: 14px; border-radius: 50%; font-size: 9px; line-height: 1; font-weight: 700; color: #0b0d18; background: var(--text-3); }
.flow__item.is-done { color: var(--text-1); border-color: color-mix(in srgb, var(--green) 35%, transparent); background: color-mix(in srgb, var(--green) 9%, transparent); }
.flow__item.is-done b { background: var(--green); }
.flow__item.is-now { color: var(--text-1); border-color: color-mix(in srgb, var(--amber) 40%, transparent); background: color-mix(in srgb, var(--amber) 10%, transparent); }
.flow__item.is-now b { background: var(--amber); }
.flow__item.is-bad { color: var(--text-1); border-color: color-mix(in srgb, var(--red) 40%, transparent); background: color-mix(in srgb, var(--red) 10%, transparent); }
.flow__item.is-bad b { background: var(--red); }

.res-wait { text-align: center; padding-top: 40px; padding-bottom: 40px; }
.res-wait__t { margin-top: 16px; font-size: 15px; font-weight: 600; color: var(--text-1); }
.res-wait__s { margin-top: 6px; font-size: 13px; color: var(--text-2); }
.res-wait__s--warn { color: var(--amber); }
.res-spinner { display: block; width: 32px; height: 32px; margin: 0 auto; border-radius: 50%; border: 3px solid var(--indigo-border); border-top-color: var(--indigo); animation: res-spin 0.9s linear infinite; }
@keyframes res-spin { to { transform: rotate(360deg); } }
.res-link { margin-left: auto; color: var(--indigo); text-decoration: none; }

.res-grid { display: grid; grid-template-columns: 270px minmax(0, 1fr); gap: 20px; align-items: start; }
.res-grid--noimg { grid-template-columns: 1fr; }
.res-img { overflow: hidden; border-radius: 4px; }
.res-img :deep(.el-image) { width: 100%; border-radius: 4px; border: 1px solid var(--border-hover); background: var(--bg-muted); }
.res-img__cap { margin-top: 8px; font-size: 12px; text-align: center; }
.res-form { display: grid; gap: 14px; align-content: start; min-width: 0; }
.res-row3 { display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 12px; }
.wb-field > label i { margin-left: 8px; font-style: normal; color: var(--amber); }
/* 低置信度字段：琥珀边框（只提示，不阻止入本） */
.is-warn :deep(.el-select__wrapper), .is-warn :deep(.el-input__wrapper) { border-color: color-mix(in srgb, var(--amber) 65%, transparent) !important; }

@media (max-width: 1100px) { .res-grid { grid-template-columns: 1fr; } .res-row3 { grid-template-columns: 1fr; } }
</style>
