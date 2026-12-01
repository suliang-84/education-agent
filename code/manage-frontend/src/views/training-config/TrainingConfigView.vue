<template>
  <div class="page-root" v-loading="loading">

    <!-- 配置项标签：每一项配置单独一个标签、单独保存；标签上的小点表示这一项有未保存的修改 -->
    <nav class="cfg-tabs surface" aria-label="配置项">
      <button v-for="f in forms" :key="f.dimension" type="button" class="cfg-tab" :class="{ on: activeTab === f.dimension }" @click="activeTab = f.dimension">
        {{ f.label }}<i v-if="isDirty(f.dimension)" class="cfg-tab__dot" title="有未保存的修改" />
      </button>
      <span class="cfg-tabs__sep" />
      <button v-for="t in OTHER_TABS" :key="t.key" type="button" class="cfg-tab" :class="{ on: activeTab === t.key }" @click="activeTab = t.key">
        {{ t.label }}<i v-if="isDirty(t.key)" class="cfg-tab__dot" title="有未保存的修改" />
      </button>
    </nav>
    <!-- 操作栏：在标签栏和配置框之间，靠右；按钮对应当前标签的配置 -->
    <div class="cfg__act cfg__bar">
      <span v-if="isDirty(activeTab)" class="cfg__dirty">有未保存的修改</span>
      <el-button v-if="resetLabel" title="只恢复页面上的数值，点「保存配置」后才生效" @click="resetActive"><SvgIcon name="reset_default" :size="14" style="margin-right: 4px" />{{ resetLabel }}</el-button>
      <el-button type="primary" :loading="savingActive" @click="saveActive"><SvgIcon v-if="!savingActive" name="save" :size="14" style="margin-right: 4px" />保存配置</el-button>
    </div>

    <!-- ══ 各训练方式的出题参数 ══ -->
    <section v-for="f in forms" v-show="activeTab === f.dimension" :key="f.dimension" class="surface cfg">
      <header class="cfg__hd">
        <div class="cfg__t">
          <h3>{{ f.label }}</h3>
          <p>{{ f.smart ? '按学生画像自动选题：先分「槽位」，再给每道候选题打分抽取。保存后学生下一次开始训练时生效。' : '设置每次训练抽多少题、题型和难度怎么搭配。保存后学生下一次开始训练时生效。' }}</p>
        </div>
      </header>

      <div class="cfg__bd">
        <div class="grp">
          <h4 class="grp__t">出题规模</h4>
          <div class="fgrid">
            <div class="fld">
              <label>每次抽取题数</label>
              <el-input-number v-model="f.questions_per_session" :min="1" :max="100" :step="1" />
            </div>
            <div class="fld">
              <label>避开最近做过的题</label>
              <el-input-number v-model="f.dedup_window_size" :min="0" :max="500" :step="5" />
            </div>
          </div>
        </div>

        <template v-if="f.dimension !== 'SMART'">
          <div class="grp">
            <h4 class="grp__t">题型比例<span class="grp__n" :class="{ bad: sumOf(f.typeR) !== 100 }">合计 {{ sumOf(f.typeR) }}%</span></h4>
            <div class="ratio">
              <div v-for="t in cfg.question_types" :key="t" class="ratio__it">
                <span class="ratio__lb"><SvgIcon :name="QT_ICONS[t] ?? 'qt_application'" :size="14" class="type-icon" :class="`type-icon--${t}`" />{{ typeLabel(t) }}</span>
                <el-input-number v-model="f.typeR[t]" :min="0" :max="100" :step="5" :precision="0" controls-position="right" class="ratio__in" />
              </div>
            </div>
            <div class="rbar" :class="{ bad: sumOf(f.typeR) !== 100 }"><i v-for="t in cfg.question_types" :key="t" :style="{ flexGrow: Math.max(f.typeR[t] || 0, 0), background: QT_COLOR[t] ?? 'var(--indigo)' }" /></div>
          </div>

          <div class="grp">
            <h4 class="grp__t">难度比例<span class="grp__n" :class="{ bad: sumOf(f.diffR) !== 100 }">合计 {{ sumOf(f.diffR) }}%</span></h4>
            <div class="ratio">
              <div v-for="d in cfg.difficulties" :key="d" class="ratio__it">
                <span class="ratio__lb"><span class="diff-dot" :style="{ background: DIFF_COLOR[d] }" />{{ diffLabel(d) }}</span>
                <el-input-number v-model="f.diffR[d]" :min="0" :max="100" :step="5" :precision="0" controls-position="right" class="ratio__in" />
              </div>
            </div>
            <div class="rbar" :class="{ bad: sumOf(f.diffR) !== 100 }"><i v-for="d in cfg.difficulties" :key="d" :style="{ flexGrow: Math.max(f.diffR[d] || 0, 0), background: DIFF_COLOR[d] }" /></div>
          </div>
        </template>

        <!-- 智能训练：算法参数 -->
        <template v-if="f.dimension === 'SMART' && f.smart">
          <div class="grp">
            <h4 class="grp__t">槽位配比<span class="grp__n" :class="{ bad: sumOf(f.smart.slots) !== 100 }">合计 {{ sumOf(f.smart.slots) }}%</span></h4>
            <div class="ratio">
              <div v-for="sl in SLOTS" :key="sl.key" class="ratio__it">
                <span class="ratio__lb"><SvgIcon :name="sl.icon" :size="14" class="slot-icon" :class="`slot-icon--${sl.key}`" />{{ sl.label }}</span>
                <el-input-number v-model="f.smart.slots[sl.key]" :min="0" :max="100" :step="5" :precision="0" controls-position="right" class="ratio__in" />
              </div>
            </div>
            <div class="rbar" :class="{ bad: sumOf(f.smart.slots) !== 100 }"><i v-for="sl in SLOTS" :key="sl.key" :style="{ flexGrow: Math.max(f.smart.slots[sl.key] || 0, 0), background: SLOT_COLOR[sl.key] }" /></div>
            <div class="fgrid fgrid--top">
              <div class="fld">
                <label>近期困惑保底题数</label>
                <el-input-number v-model="f.smart.intent_min_slots" :min="0" :max="5" />
                <p class="hint">学生在 AI 助教里提到的困惑知识点，至少出几道题</p>
              </div>
            </div>
          </div>

          <div class="grp">
            <h4 class="grp__t">打分权重<span class="grp__n">数值越大越优先</span></h4>
            <div class="ratio">
              <div v-for="w in WEIGHTS" :key="w.key" class="ratio__it">
                <span class="ratio__lb">{{ w.label }}</span>
                <el-input-number v-model="f.smart.weights[w.key]" :min="0" :max="5" :step="0.1" :precision="2" controls-position="right" class="ratio__in" />
              </div>
            </div>
          </div>

          <div class="grp">
            <h4 class="grp__t">时间衰减与随机性</h4>
            <div class="fgrid">
              <div class="fld">
                <label>做题历史半衰期（天）</label>
                <el-input-number v-model="f.smart.half_life_days" :min="1" :max="365" controls-position="right" />
                <p class="hint">做题记录每过这么多天，对「薄弱度」的影响减半；越小越看重最近的表现，默认 14</p>
              </div>
              <div class="fld">
                <label>聊天困惑半衰期（天）</label>
                <el-input-number v-model="f.smart.intent_half_life_days" :min="1" :max="365" controls-position="right" />
                <p class="hint">助教里提过的困惑，每过这么多天影响减半；越小越只关注最近聊的，默认 7</p>
              </div>
              <div class="fld">
                <label>平滑先验（错）</label>
                <el-input-number v-model="f.smart.prior[0]" :min="0.1" :max="20" :step="0.5" :precision="1" controls-position="right" />
                <p class="hint">做题很少时假装多错了这么多道，避免「做 1 错 1 就判成 100% 错」，默认 1</p>
              </div>
              <div class="fld">
                <label>平滑先验（对）</label>
                <el-input-number v-model="f.smart.prior[1]" :min="0.1" :max="20" :step="0.5" :precision="1" controls-position="right" />
                <p class="hint">做题很少时假装多做对了这么多道；默认 错 1 : 对 2，没有记录时错误率按 1/3 算，默认 2</p>
              </div>
              <div class="fld">
                <label>最近做过的题扣分</label>
                <el-input-number v-model="f.smart.recent_penalty" :min="0" :max="5" :step="0.1" :precision="2" controls-position="right" />
                <p class="hint">最近做过的题得分减去这个值，越大越避免重复出同一道题，默认 0.8</p>
              </div>
              <div class="fld">
                <label>抽取随机程度</label>
                <el-input-number v-model="f.smart.temperature" :min="0.05" :max="2" :step="0.05" :precision="2" controls-position="right" />
                <p class="hint">越小越只选得分最高的题，越大越随机，默认 0.35</p>
              </div>
              <div class="fld">
                <label>同题型降权倍数</label>
                <el-input-number v-model="f.smart.diversity_type" :min="0.1" :max="1" :step="0.1" :precision="2" controls-position="right" />
                <p class="hint">同一张卷里，同题型每多出现一道，下一道的得分乘这个值；越小越分散，1 表示不限制，默认 0.5</p>
              </div>
              <div class="fld">
                <label>同知识点降权倍数</label>
                <el-input-number v-model="f.smart.diversity_kp" :min="0.1" :max="1" :step="0.1" :precision="2" controls-position="right" />
                <p class="hint">同一张卷里，同知识点每多出现一道，下一道的得分乘这个值；越小越分散，1 表示不限制，默认 0.7</p>
              </div>
              <div class="fld">
                <label>已攻克题复习间隔（天）</label>
                <el-input-number v-model="f.smart.review_interval_days" :min="1" :max="365" :step="1" controls-position="right" />
                <p class="hint">已攻克的题每隔多少天复习一次，默认 7 天</p>
              </div>
            </div>
          </div>
        </template>
      </div>
    </section>

    <!-- ══ 题目分析（大模型）══ -->
    <section v-show="activeTab === 'analysis'" class="surface cfg">
      <header class="cfg__hd">
        <div class="cfg__t"><h3>题目分析（大模型）</h3><p>批量分析题目时调用大模型的并发数和超时时间。保存后，新触发的分析按新设置执行。</p></div>
      </header>
      <div class="cfg__bd">
        <div class="grp">
          <div class="fgrid">
            <div class="fld">
              <label>批量分析并发数</label>
              <el-input-number v-model="analysis.question_analysis_concurrency" :min="1" :max="10" />
              <p class="hint">批量分析时同时调用大模型的题数，其余排队；大模型繁忙时调小更稳</p>
            </div>
            <div class="fld">
              <label>单题分析超时（秒）</label>
              <el-input-number v-model="analysis.question_analysis_timeout_sec" :min="30" :max="600" :step="30" />
              <p class="hint">超过后该题退回草稿，可重新分析；排队时间不计入</p>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ══ 画像预警规则 ══ -->
    <section v-show="activeTab === 'rules'" class="surface cfg">
      <header class="cfg__hd">
        <div class="cfg__t"><h3>画像预警规则</h3><p>决定学生画像页出现哪些预警、各是什么级别。保存后，管理员下次打开学生画像页时按新规则计算。</p></div>
      </header>
      <div class="cfg__bd cfg__bd--list">
        <div v-for="r in rules" :key="r.code" class="rule" :class="{ off: !r.enabled }">
          <el-switch v-model="r.enabled" class="rule__sw" />
          <div class="rule__main">
            <div class="rule__name">{{ r.name }}</div>
            <div class="rule__desc">{{ r.desc }}</div>
          </div>
          <div class="rule__ctl">
            <el-select v-if="!r.tiered" v-model="r.level" class="rule__lv">
              <el-option v-for="l in profileLevels" :key="l.value" :label="l.label" :value="l.value" />
            </el-select>
            <span v-else class="rule__tier">按天数分档定级</span>
            <div v-for="fd in r.fields" :key="fd.key" class="rule__fd">
              <span class="rule__fl">{{ fd.label }}</span>
              <el-select v-if="fd.type === 'select'" v-model="r.params[fd.key]" style="width: 130px">
                <el-option v-for="o in fd.options" :key="o.value" :label="o.label" :value="o.value" />
              </el-select>
              <el-input-number v-else v-model="(r.params[fd.key] as number)" :min="fd.min" :max="fd.max" :step="1" controls-position="right" class="rule__in" />
              <span class="rule__fl">{{ fd.unit }}</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ══ 学习投入度权重 ══ -->
    <section v-show="activeTab === 'weights'" class="surface cfg">
      <header class="cfg__hd">
        <div class="cfg__t"><h3>学习投入度权重</h3><p>学习投入度由下面几项指标加权得出，权重合计需为 100%。保存后，画像页按新权重计算。</p></div>
      </header>
      <div class="cfg__bd">
        <div class="grp">
          <h4 class="grp__t">权重分配<span class="grp__n" :class="{ bad: sumOf(weights) !== 100 }">合计 {{ sumOf(weights) }}%</span></h4>
          <div class="ratio">
            <div v-for="(label, k, i) in weightLabels" :key="k" class="ratio__it">
              <span class="ratio__lb"><span class="diff-dot" :style="{ background: WEIGHT_COLORS[i % WEIGHT_COLORS.length] }" />{{ label }}</span>
              <el-input-number v-model="weights[k]" :min="0" :max="100" :step="5" :precision="0" controls-position="right" class="ratio__in" />
            </div>
          </div>
          <div class="rbar" :class="{ bad: sumOf(weights) !== 100 }"><i v-for="(label, k, i) in weightLabels" :key="k" :style="{ flexGrow: Math.max(weights[k] || 0, 0), background: WEIGHT_COLORS[i % WEIGHT_COLORS.length] }" /></div>
        </div>
        <div class="grp">
          <h4 class="grp__t">各项指标怎么算</h4>
          <p class="note">按画像页所选的日期范围计算：训练频次（每 30 天 12 次满分，按所选天数折算，如 7 天为 3 次）、连续天数（7 天满分）、答题完成度、认真作答（「快而错」的题占比越低越高，40% 及以上为 0）、错题复盘（错题攻克率占 60%、时间范围内用错题集训练的次数占 40%，每 30 天 4 次满分，按所选天数折算）。</p>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { trainingConfigApi } from '@/api'
import { QuestionTypeLabels } from '@/types'
import type { DimensionConfig, SmartParams, TrainingConfigList, AnalysisConfig, ProfileRule, ProfileConfig } from '@/types'

interface Form {
  dimension: string
  label: string
  questions_per_session: number
  dedup_window_size: number
  typeR: Record<string, number>
  diffR: Record<string, number>
  smart: SmartParams | null
  saving: boolean
}

const SLOTS = [
  { key: 'weak', label: '弱项强化', icon: 'slot_weak' },
  { key: 'strong', label: '强项拓展', icon: 'slot_strong' },
  { key: 'review', label: '复习探索', icon: 'slot_review' },
] as const
const WEIGHTS = [
  { key: 'kp_weak', label: '知识点薄弱度' },
  { key: 'pending', label: '在待攻克里' },
  { key: 'type_weak', label: '题型薄弱度' },
  { key: 'power_fit', label: '五力匹配' },
  { key: 'intent', label: '近期困惑' },
  { key: 'fav', label: '收藏' },
  { key: 'novelty', label: '没做过的新题' },
] as const
// 题目类型图标（与训练题管理列表「题目类型」列一致）
const QT_ICONS: Record<string, string> = {
  SINGLE_CHOICE: 'qt_single', MULTIPLE_CHOICE: 'qt_multi', TRUE_FALSE: 'qt_judge', FILL_BLANK: 'qt_fill', APPLICATION: 'qt_application',
}
const QT_COLOR: Record<string, string> = {
  SINGLE_CHOICE: 'var(--qt-single)', MULTIPLE_CHOICE: 'var(--qt-multi)', TRUE_FALSE: 'var(--qt-judge)', FILL_BLANK: 'var(--qt-fill)', APPLICATION: 'var(--qt-application)',
}
const DIFF_COLOR: Record<string, string> = { basic: 'var(--green)', advanced: 'var(--amber)', challenge: 'var(--red)' }
const SLOT_COLOR: Record<string, string> = { weak: 'var(--amber)', strong: 'var(--green)', review: 'var(--teal)' }
const WEIGHT_COLORS = ['var(--indigo)', 'var(--teal)', 'var(--amber)', 'var(--purple)', 'var(--green)', 'var(--red)']
const DIFF_LABELS: Record<string, string> = { basic: '基础', advanced: '进阶', challenge: '挑战' }

const loading = ref(false)
const cfg = reactive<TrainingConfigList>({
  list: [], question_types: [], difficulties: [], default_difficulty_ratio: {},
  default_smart_params: null as unknown as SmartParams,
  analysis: { question_analysis_concurrency: 3, question_analysis_timeout_sec: 180 },
})
const forms = ref<Form[]>([])

// ── 配置分组标签 + 未保存标记 ──
const OTHER_TABS = [
  { key: 'analysis', label: '题目分析（大模型）' },
  { key: 'rules', label: '画像预警规则' },
  { key: 'weights', label: '学习投入度权重' },
] as const
const activeTab = ref('')
/** 每一项配置「已保存」时的内容快照；和当前内容不一样就是有未保存的修改 */
const baseline = reactive<Record<string, string>>({})
function snapshot(key: string): string {
  if (key === 'analysis') return JSON.stringify(analysis)
  if (key === 'rules') return JSON.stringify(rules.value)
  if (key === 'weights') return JSON.stringify(weights)
  const f = forms.value.find((x) => x.dimension === key)
  return f ? JSON.stringify({ q: f.questions_per_session, d: f.dedup_window_size, t: f.typeR, r: f.diffR, s: f.smart }) : ''
}
const activeForm = computed(() => forms.value.find((x) => x.dimension === activeTab.value) ?? null)
/** 每个配置项都能恢复默认配置（只恢复页面上的数值，点「保存配置」后才生效） */
const resetLabel = computed(() => '恢复默认配置')
const savingActive = computed(() => (activeForm.value ? activeForm.value.saving : activeTab.value === 'analysis' ? analysisSaving.value : activeTab.value === 'rules' ? rulesSaving.value : weightsSaving.value))
function saveActive() {
  const f = activeForm.value
  if (f) return saveDimension(f)
  if (activeTab.value === 'analysis') return saveAnalysis()
  if (activeTab.value === 'rules') return saveRules()
  return saveWeights()
}
function resetActive() {
  const f = activeForm.value
  if (f) resetForm(f)
  else if (activeTab.value === 'analysis') Object.assign(analysis, ANALYSIS_DEFAULTS)
  else if (activeTab.value === 'rules') resetRules()
  else Object.assign(weights, defaultWeights.value)
}
const mark = (key: string) => { baseline[key] = snapshot(key) }
const isDirty = (key: string) => key in baseline && baseline[key] !== snapshot(key)
const analysis = reactive<AnalysisConfig>({ question_analysis_concurrency: 3, question_analysis_timeout_sec: 180 })
const analysisSaving = ref(false)
const ANALYSIS_DEFAULTS = { question_analysis_concurrency: 3, question_analysis_timeout_sec: 180 }
const defaultWeights = ref<Record<string, number>>({})

const typeLabel = (t: string) => QuestionTypeLabels[t as keyof typeof QuestionTypeLabels] ?? t
const diffLabel = (d: string) => DIFF_LABELS[d] ?? d
const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v))

/** 把比例换算成合计 100 的整数百分比（没配置时平均分；尾差补到最大的一项） */
function toPercent(r: Record<string, number> | null | undefined, keys: string[]): Record<string, number> {
  const w = keys.map((k) => (r ? Number(r[k]) || 0 : 1))
  const total = w.reduce((a, b) => a + b, 0) || keys.length
  const vals = (w.some((x) => x > 0) ? w : keys.map(() => 1)).map((x) => Math.round((x / total) * 100))
  const diff = 100 - vals.reduce((a, b) => a + b, 0)
  vals[vals.indexOf(Math.max(...vals))] += diff
  return Object.fromEntries(keys.map((k, i) => [k, vals[i]]))
}

/** 槽位配比库里存的是小数（0.6 / 0.2 / 0.2），页面按百分比（60 / 20 / 20）填写 */
function slotsToPercent(sp: SmartParams): SmartParams {
  const p = toPercent(sp.slots as unknown as Record<string, number>, ['weak', 'strong', 'review'])
  sp.slots = { weak: p.weak, strong: p.strong, review: p.review }
  return sp
}

function toForm(c: DimensionConfig): Form {
  const typeR: Record<string, number> = {}
  const tp = toPercent(c.type_ratio, cfg.question_types)
  cfg.question_types.forEach((t) => { typeR[t] = tp[t] })
  const diffR: Record<string, number> = {}
  const dp = toPercent(c.difficulty_ratio ?? cfg.default_difficulty_ratio, cfg.difficulties)
  cfg.difficulties.forEach((d) => { diffR[d] = dp[d] })
  const smart = c.smart_params ? slotsToPercent(clone(c.smart_params)) : null
  return {
    dimension: c.dimension, label: c.label,
    questions_per_session: c.questions_per_session,
    dedup_window_size: c.dedup_window_size,
    typeR, diffR,
    smart,
    saving: false,
  }
}

// ── 画像预警规则 / 学习投入度权重 ──
const rules = ref<ProfileRule[]>([])
const profileLevels = ref<{ value: string; label: string }[]>([])
const weights = reactive<Record<string, number>>({})
const weightLabels = ref<Record<string, string>>({})
const rulesSaving = ref(false)
const weightsSaving = ref(false)

function applyProfileConfig(c: ProfileConfig) {
  rules.value = clone(c.rules)
  profileLevels.value = c.levels
  weightLabels.value = c.weight_labels
  defaultWeights.value = c.default_weights ?? {}
  Object.assign(weights, c.weights)
}

function resetRules() {
  // 默认值 = 每个参数的 default；开关全开；级别回到默认级别
  rules.value = rules.value.map((r) => ({
    ...r, enabled: true, level: defaultLevel(r.code),
    params: Object.fromEntries(r.fields.map((f) => [f.key, f.default])) as Record<string, number | string>,
  }))
}
const defaultLevelMap: Record<string, string> = {
  NO_TRAIN: 'notice', ACC_DROP: 'attention', KP_STREAK_WRONG: 'attention', STUBBORN_WRONG: 'notice', COMPLETION_LOW: 'notice',
  LATE_NIGHT: 'attention', FAST_WRONG: 'notice', TEST_MISSING: 'notice', PROFILE_STALE: 'notice', CHAT_NEGATIVE: 'critical',
}
const defaultLevel = (code: string) => (defaultLevelMap[code] ?? 'notice') as ProfileRule['level']

async function saveRules() {
  if (rulesSaving.value) return
  const no = rules.value.find((r) => r.code === 'NO_TRAIN')
  if (no && !(Number(no.params.notice_days) < Number(no.params.attention_days) && Number(no.params.attention_days) < Number(no.params.critical_days))) {
    ElMessage.warning('连续未训练的三档天数需要依次变大（提醒 < 关注 < 重点）'); return
  }
  rulesSaving.value = true
  try {
    const payload = Object.fromEntries(rules.value.map((r) => [r.code, {
      enabled: r.enabled, level: r.level, params: r.params,
    }]))
    applyProfileConfig(await trainingConfigApi.saveProfileRules(payload))
    mark('rules')
    ElMessage.success('已保存，管理员下次打开学生画像页时按新规则计算')
  } finally { rulesSaving.value = false }
}

async function saveWeights() {
  if (weightsSaving.value) return
  if (sumOf(weights) !== 100) { ElMessage.warning(`学习投入度权重合计需为 100%，当前为 ${sumOf(weights)}%`); return }
  weightsSaving.value = true
  try {
    Object.assign(weights, await trainingConfigApi.saveProfileWeights({ ...weights }))
    mark('weights')
    ElMessage.success('已保存')
  } finally { weightsSaving.value = false }
}

async function load() {
  loading.value = true
  try {
    Object.assign(cfg, await trainingConfigApi.getAll())
    forms.value = cfg.list.map(toForm)
    Object.assign(analysis, cfg.analysis)
    applyProfileConfig(await trainingConfigApi.getProfileConfig())
    ;[...forms.value.map((f) => f.dimension), ...OTHER_TABS.map((t) => t.key)].forEach(mark)
    if (!activeTab.value) activeTab.value = forms.value[0]?.dimension ?? 'analysis'
  } finally { loading.value = false }
}

/** 把一个训练方式恢复成系统默认：每次 5 题、避开最近 30 题、题型平均分配、难度按默认比例；智能训练的算法参数也恢复默认 */
function resetForm(f: Form) {
  f.questions_per_session = 5
  f.dedup_window_size = 30
  const tp = toPercent(null, cfg.question_types)
  cfg.question_types.forEach((t) => { f.typeR[t] = tp[t] })
  const dp = toPercent(cfg.default_difficulty_ratio, cfg.difficulties)
  cfg.difficulties.forEach((d) => { f.diffR[d] = dp[d] })
  if (f.smart) f.smart = slotsToPercent(clone(cfg.default_smart_params))
}

function sumOf(r: object) { return (Object.values(r) as number[]).reduce((a, b) => a + (Number(b) || 0), 0) }

async function saveDimension(f: Form) {
  if (f.saving) return
  // 点击后校验并提示（不做按钮置灰）
  if (sumOf(f.typeR) !== 100) { ElMessage.warning(`题型比例合计需为 100%，当前为 ${sumOf(f.typeR)}%`); return }
  if (sumOf(f.diffR) !== 100) { ElMessage.warning(`难度比例合计需为 100%，当前为 ${sumOf(f.diffR)}%`); return }
  const payload: Partial<DimensionConfig> = {
    questions_per_session: f.questions_per_session,
    dedup_window_size: f.dedup_window_size,
    type_ratio: { ...f.typeR },
    difficulty_ratio: { ...f.diffR },
  }
  if (f.smart) {
    if (sumOf(f.smart.slots) !== 100) { ElMessage.warning(`槽位配比合计需为 100%，当前为 ${sumOf(f.smart.slots)}%`); return }
    const sp = clone(f.smart)
    sp.slots = { weak: sp.slots.weak / 100, strong: sp.slots.strong / 100, review: sp.slots.review / 100 }
    payload.smart_params = sp
  }
  f.saving = true
  try {
    const saved = await trainingConfigApi.save(f.dimension, payload)
    Object.assign(f, toForm(saved))
    mark(f.dimension)
    ElMessage.success(`「${f.label}」已保存，学生下一次开始训练时生效`)
  } finally { f.saving = false }
}

async function saveAnalysis() {
  if (analysisSaving.value) return
  analysisSaving.value = true
  try {
    Object.assign(analysis, await trainingConfigApi.saveAnalysis({ ...analysis }))
    mark('analysis')
    ElMessage.success('已保存，新触发的分析按新设置执行')
  } finally { analysisSaving.value = false }
}

onMounted(load)
</script>

<style lang="scss" scoped>
.cfg-tabs {
  display: flex; align-items: center; gap: 2px; flex-wrap: wrap; flex-shrink: 0;
  padding: 0 10px; margin-bottom: 5px;       // 页面纵向间距 10px + 5px = 标签栏、操作栏、配置框之间都是 15px
  border-radius: 4px !important; box-shadow: none !important; border: 1px solid rgba(96, 141, 248, 0.15) !important;
}
.cfg-tabs__grp { padding: 0 8px 0 4px; font-size: 11.5px; letter-spacing: 0.04em; color: var(--text-3); }
.cfg-tabs__sep { width: 1px; height: 18px; margin: 0 10px; background: var(--border-hover, var(--border)); }
.cfg-tab {
  position: relative; display: inline-flex; align-items: center; gap: 6px; height: 44px; padding: 0 14px;
  border: 0; background: transparent; font: inherit; font-size: 13px; color: var(--text-3); cursor: pointer; white-space: nowrap;
  &:hover { color: var(--text-1); }
  &.on { font-weight: 600; color: var(--text-1); }
  &.on::after { content: ''; position: absolute; left: 12px; right: 12px; bottom: -1px; height: 2px; border-radius: 2px; background: linear-gradient(90deg, #5e8df9, #7a6cf7); }
}
.cfg-tab__dot { width: 6px; height: 6px; border-radius: 50%; background: var(--amber, #f59e0b); }

.page-root {
  scrollbar-width: none;
  &::-webkit-scrollbar { display: none; }
}

// ── 配置卡片：头部（标题 + 说明 / 操作区）+ 正文（分组） ──
.cfg {
  flex-shrink: 0;            // 页面是纵向 flex 布局，不加这个卡片会被压扁
  padding: 0;
  border-radius: 4px !important;
  box-shadow: none !important;
  border: 1px solid rgba(96, 141, 248, 0.15) !important;
}
.cfg__hd {
  display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  padding: 16px 20px; border-bottom: 1px solid var(--border);
}
.cfg__t { min-width: 0; flex: 1 1 360px; }
.cfg__t h3 { margin: 0; font-size: 15px; font-weight: 700; letter-spacing: -0.01em; color: var(--text-1); }
.cfg__t p { margin: 4px 0 0; font-size: 12.5px; line-height: 1.6; color: var(--text-3); }
.cfg__act { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.cfg__bar { justify-content: flex-end; margin-bottom: 5px; }
.cfg__act :deep(.el-button + .el-button) { margin-left: 0; }
.cfg__dirty { display: inline-flex; align-items: center; gap: 6px; margin-right: 4px; font-size: 12.5px; color: var(--amber); }
.cfg__dirty::before { content: ''; width: 6px; height: 6px; border-radius: 50%; background: var(--amber); }
.cfg__bd { padding: 6px 20px 22px; }
.cfg__bd--list { padding: 0 20px; }

// ── 分组：用分割线区隔，不再套一层层的盒子 ──
.grp { padding: 18px 0 0; }
.grp + .grp { margin-top: 20px; border-top: 1px solid var(--border); }
.grp__t { display: flex; align-items: center; gap: 10px; margin: 0 0 14px; font-size: 13.5px; font-weight: 600; color: var(--text-1); }
.grp__t::before { content: ''; width: 3px; height: 13px; border-radius: 2px; background: linear-gradient(180deg, #5e8df9, #7a6cf7); }
.grp__n { margin-left: auto; font-size: 12px; font-weight: 400; color: var(--text-3); }
.grp__n.bad { color: var(--red); font-weight: 600; }
.note { margin: 0; font-size: 13px; line-height: 1.8; color: var(--text-2); }

// ── 字段：标签在上，控件，提示在下 ──
.fgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 20px 32px; }
.fgrid--top { margin-top: 18px; }
.fld label { display: block; margin-bottom: 8px; font-size: 13px; font-weight: 500; color: var(--text-1); }
.hint { margin: 6px 0 0; font-size: 12px; line-height: 1.6; color: var(--text-3); }
.fld :deep(.el-input-number) { width: 160px; }

// ── 比例：输入 + 彩色分布条（合计不是 100% 时变红）──
.ratio { display: flex; flex-wrap: wrap; gap: 14px 22px; }
.ratio__it { display: flex; flex-direction: column; gap: 8px; }
.ratio__lb { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: var(--text-2); white-space: nowrap; }
.ratio__in { width: 112px !important; }
.rbar { display: flex; gap: 2px; height: 8px; margin-top: 14px; border-radius: 4px; overflow: hidden; background: color-mix(in srgb, var(--text-3) 22%, transparent); }
.rbar i { display: block; flex-basis: 0; min-width: 0; height: 100%; transition: flex-grow 0.25s ease; }
.rbar.bad { box-shadow: 0 0 0 1px var(--red); }
.type-icon { flex-shrink: 0; color: var(--text-3); }
.type-icon--SINGLE_CHOICE { color: var(--qt-single); }
.type-icon--MULTIPLE_CHOICE { color: var(--qt-multi); }
.type-icon--FILL_BLANK { color: var(--qt-fill); }
.type-icon--TRUE_FALSE { color: var(--qt-judge); }
.type-icon--APPLICATION { color: var(--qt-application); }
.diff-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.slot-icon { flex-shrink: 0; }
.slot-icon--weak { color: var(--amber); }
.slot-icon--strong { color: var(--green); }
.slot-icon--review { color: var(--teal); }

// ── 预警规则：每条一行（开关 | 名称和说明 | 级别与阈值）──
.rule { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; padding: 14px 0; border-bottom: 1px solid var(--border); }
.rule:last-child { border-bottom: 0; }
.rule__main { flex: 1 1 260px; min-width: 0; }
.rule__name { font-size: 13.5px; font-weight: 600; color: var(--text-1); }
.rule__desc { margin-top: 3px; font-size: 12.5px; line-height: 1.6; color: var(--text-3); }
.rule__ctl { display: flex; align-items: center; flex-wrap: wrap; gap: 10px 20px; transition: opacity 0.15s; }
.rule.off .rule__ctl, .rule.off .rule__main { opacity: 0.5; }
.rule__lv { width: 100px; }
.rule__tier { font-size: 12.5px; color: var(--text-3); }
.rule__fd { display: inline-flex; align-items: center; gap: 6px; }
.rule__fl { font-size: 13px; color: var(--text-2); white-space: nowrap; }
.rule__in { width: 110px !important; }
</style>