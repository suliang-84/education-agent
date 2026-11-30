<template>
  <div class="page-root wb-stack">
    <div class="wb-row wb-wrap" style="flex-shrink: 0">
      <div>
        <WbTitle icon="wb_pulse" page>错题识别监控</WbTitle>
        <div class="wb-page-sub">学生、家长录入错题后，识别、分析与 AI 解答的运行情况（只读，管理端不代录入）</div>
      </div>
      <div class="wb-row wb-sp">
        <WbSeg v-model="days" :options="[{ label: '近 7 天', value: 7 }, { label: '近 30 天', value: 30 }, { label: '近 90 天', value: 90 }]" @update:model-value="reloadAll" />
        <el-button @click="reloadAll">刷新</el-button>
      </div>
    </div>

    <div v-if="stats" class="kpis">
      <div class="surface kpi" style="--c: var(--indigo)"><span class="wb-stripe" /><b class="wb-mono">{{ stats.total }}</b><span>识别任务</span><em>进行中 {{ stats.running }}</em></div>
      <div class="surface kpi" :style="{ '--c': (stats.success_rate ?? 100) < 80 ? 'var(--red)' : 'var(--green)' }"><span class="wb-stripe" /><b class="wb-mono">{{ stats.success_rate === null ? '—' : stats.success_rate + '%' }}</b><span>成功率</span><em>成功 {{ stats.done }} · 失败 {{ stats.failed }}</em></div>
      <div class="surface kpi" style="--c: var(--sky)"><span class="wb-stripe" /><b class="wb-mono">{{ (stats.avg_ms / 1000).toFixed(1) }}<small>s</small></b><span>平均耗时</span><em>最慢 {{ (stats.max_ms / 1000).toFixed(1) }}s</em></div>
      <div class="surface kpi" style="--c: var(--purple)"><span class="wb-stripe" /><b class="wb-mono">{{ formatTokens(stats.total_tokens) }}</b><span>token 用量</span><em>输入 {{ formatTokens(stats.prompt_tokens) }} · 输出 {{ formatTokens(stats.completion_tokens) }}</em></div>
      <div class="surface kpi" style="--c: var(--amber)"><span class="wb-stripe" /><b class="wb-mono">{{ stats.items_by_status.to_confirm || 0 }}</b><span>待学生确认</span><em>已入本 {{ stats.items_by_status.confirmed || 0 }}</em></div>
    </div>

    <div v-if="stats" class="panels">
      <div class="surface wb-pad">
        <div class="wb-row">
          <WbTitle icon="wb_bars">每日识别任务与失败</WbTitle>
          <span class="wb-row wb-sp legend"><span><i class="lg lg--bar" />任务数</span><span><i class="lg lg--dot" />失败数</span></span>
        </div>
        <div ref="chartRef" class="chart" />
      </div>
      <div class="surface wb-pad">
        <WbTitle icon="wb_alert">失败原因</WbTitle>
        <el-empty v-if="!stats.fail_reasons.length" description="没有失败记录" :image-size="48" />
        <div v-for="(r, i) in stats.fail_reasons" :key="r.category" class="bars" :style="{ '--c': REASON_COLORS[i % REASON_COLORS.length] }">
          <span class="bars__l">{{ r.category }}</span><span class="bars__t"><i :style="{ width: Math.round((r.count / Math.max(stats.failed, 1)) * 100) + '%' }" /></span><b class="wb-mono">{{ r.count }}</b>
        </div>
        <WbTitle icon="wb_user" style="margin-top: 18px">今日识别用量<span class="wb-muted" style="font-weight: 400; font-size: 12px; margin-left: 6px">上限 {{ stats.daily_cap }}/人</span></WbTitle>
        <el-empty v-if="!stats.heavy_users.length" description="今天还没有图片识别" :image-size="40" />
        <div v-for="u in stats.heavy_users" :key="u.student_id" class="bars" :style="{ '--c': u.hit_cap ? 'var(--red)' : 'var(--indigo)' }">
          <span class="bars__l">{{ u.name }}</span><span class="bars__t"><i :style="{ width: Math.min(100, Math.round((u.used / stats.daily_cap) * 100)) + '%' }" /></span>
          <b class="wb-mono">{{ u.used }}<em v-if="u.hit_cap">已触顶</em></b>
        </div>
      </div>
    </div>

    <div class="surface surface--table table-card">
      <div class="wb-row wb-wrap tbar">
        <WbTitle icon="wb_check_list">识别任务</WbTitle>
        <div class="wb-row wb-sp">
          <el-input v-model="q.keyword" clearable placeholder="学生姓名 / 题干" style="width: 180px" @keyup.enter="search" @clear="search" />
          <WbSeg v-model="q.status" :options="[{ label: '全部', value: '' }, { label: '失败', value: 'failed' }, { label: '进行中', value: 'running' }, { label: '成功', value: 'done' }]" @update:model-value="search" />
        </div>
      </div>
      <el-table :data="tasks" v-loading="loading" style="width: 100%">
        <el-table-column label="时间" width="140"><template #default="{ row }"><span class="wb-mono wb-muted">{{ fmt(row.created_at) }}</span></template></el-table-column>
        <el-table-column label="学生" width="170">
          <template #default="{ row }">{{ row.student_name }}<WbTag v-if="row.created_by_role === 'PARENT'" style="margin-left: 6px">家长录入</WbTag></template>
        </el-table-column>
        <el-table-column label="题目" min-width="220">
          <template #default="{ row }"><span class="wb-muted">{{ row.subject }} · {{ row.source_type === 'photo' ? '图片' : '手输' }}</span> {{ row.stem || '（未识别出题干）' }}</template>
        </el-table-column>
        <el-table-column label="阶段" width="100"><template #default="{ row }">{{ row.stage === 'recognize' ? '识别题干' : '分析解答' }}</template></el-table-column>
        <el-table-column label="状态" width="100"><template #default="{ row }"><WbTag :color="TASK_COLOR[row.status]" dot>{{ TASK_TEXT[row.status] }}</WbTag></template></el-table-column>
        <el-table-column label="失败原因" min-width="130"><template #default="{ row }"><span :title="row.fail_reason || ''" style="color: var(--red)">{{ row.fail_category || '' }}</span></template></el-table-column>
        <el-table-column label="耗时" width="80" align="right"><template #default="{ row }"><span class="wb-mono">{{ row.cost_ms ? (row.cost_ms / 1000).toFixed(1) + 's' : '—' }}</span></template></el-table-column>
        <el-table-column label="token" width="90" align="right"><template #default="{ row }"><span class="wb-mono">{{ (row.prompt_tokens || 0) + (row.completion_tokens || 0) || '—' }}</span></template></el-table-column>
        <el-table-column label="操作" width="130" fixed="right" align="center">
          <template #default="{ row }">
            <button type="button" class="wb-link" @click="openItem(row.item_id)">详情</button>
            <button v-if="row.item_status === 'failed'" type="button" class="wb-link wb-link--warn" @click="retry(row.item_id)">重试</button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination v-if="total > q.size" v-model:current-page="q.page" :page-size="q.size" :total="total" layout="total, prev, pager, next" class="pager" @current-change="loadTasks" />
    </div>

    <AppDrawer v-model="drawer" size="540px" title="外部题详情" icon="drawer_external">
      <div v-if="item" class="dt">
        <div class="wb-row wb-wrap">
          <WbTag :color="ITEM_COLOR[item.status]" dot>{{ ITEM_TEXT[item.status] || item.status }}</WbTag>
          <span class="wb-sub">{{ item.student_name }}（{{ item.created_by_role === 'PARENT' ? '家长录入' : '学生录入' }}）· {{ item.subject }}</span>
        </div>
        <el-alert v-if="item.fail_reason" type="error" :closable="false" :title="item.fail_reason" style="margin-top: 10px" />
        <h4>题干</h4><div class="dt__txt">{{ item.stem_text || '（空）' }}</div>
        <el-image v-if="item.image" :src="item.image" :preview-src-list="[item.image]" fit="contain" class="dt__img" />
        <p v-if="item.image" class="wb-muted" style="margin: 4px 0 0; font-size: 12px">图片为临时链接，30 分钟内有效，请勿转发。</p>
        <template v-if="item.student_answer"><h4>学生的错误解答</h4><div class="dt__txt">{{ item.student_answer }}</div></template>
        <template v-if="item.student_note"><h4>卡在哪</h4><div class="dt__txt">{{ item.student_note }}</div></template>
        <h4>系统分析</h4>
        <div class="wb-row wb-wrap" style="font-size: 12.5px">
          <WbTag v-for="k in item.knowledge_points" :key="k.id" color="var(--indigo)">{{ k.name }}</WbTag>
          <WbTag v-if="!item.knowledge_points.length" color="var(--amber)">知识点未映射</WbTag>
          <span v-if="item.question_type" class="wb-muted">{{ item.question_type }}</span>
          <span v-if="item.difficulty" class="wb-muted">{{ item.difficulty }}</span>
          <span v-if="item.confidence !== null" class="wb-muted">置信度 {{ Math.round(item.confidence * 100) }}%</span>
        </div>
        <template v-if="item.ai_solution">
          <h4>AI 解答</h4>
          <div class="dt__txt"><b>答案：</b>{{ item.ai_solution.answer }}</div>
          <ol class="dt__steps"><li v-for="(s, i) in item.ai_solution.steps" :key="i">{{ s }}</li></ol>
        </template>
        <h4>任务记录</h4>
        <div v-for="t in item.tasks" :key="t.id" class="dt__task">
          <span class="wb-mono wb-muted">{{ fmt(t.created_at) }}</span><span>{{ t.stage === 'recognize' ? '识别' : '分析' }}</span>
          <WbTag :color="TASK_COLOR[t.status]" dot>{{ TASK_TEXT[t.status] }}</WbTag>
          <span class="wb-muted">{{ t.model || '' }} {{ t.cost_ms ? (t.cost_ms / 1000).toFixed(1) + 's' : '' }}</span>
        </div>
      </div>
    </AppDrawer>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import * as echarts from 'echarts'
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppDrawer from '@/components/AppDrawer.vue'
import WbTitle from '@/components/wrong-book/WbTitle.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import { wrongBookMonitorApi, type MonitorItem, type MonitorStats, type MonitorTask } from '@/api/wrongBookMonitor'
import './wrongBook.css'

const TASK_TEXT: Record<string, string> = { queued: '排队中', running: '进行中', done: '成功', failed: '失败' }
const TASK_COLOR: Record<string, string> = { queued: 'var(--indigo)', running: 'var(--indigo)', done: 'var(--green)', failed: 'var(--red)' }
const ITEM_TEXT: Record<string, string> = { parsing: '识别中', analyzing: '分析中', to_confirm: '待确认', confirmed: '已入本', failed: '识别失败', removed: '已放弃' }
const ITEM_COLOR: Record<string, string> = { parsing: 'var(--indigo)', analyzing: 'var(--indigo)', to_confirm: 'var(--amber)', confirmed: 'var(--green)', failed: 'var(--red)', removed: 'var(--text-3)' }
const REASON_COLORS = ['var(--red)', 'var(--amber)', 'var(--purple)', 'var(--sky)', 'var(--teal)']

const days = ref(7)
const stats = ref<MonitorStats | null>(null)
const tasks = ref<MonitorTask[]>([])
const total = ref(0)
const loading = ref(false)
const q = reactive({ status: '', stage: '', keyword: '', page: 1, size: 20 })
const drawer = ref(false)
const item = ref<MonitorItem | null>(null)
const chartRef = ref<HTMLElement>()
let chart: echarts.ECharts | undefined

const fmt = (t: string) => dayjs(t).format('MM-DD HH:mm')
const formatTokens = (n: number) => (n >= 10000 ? (n / 10000).toFixed(1) + '万' : String(n))
const cssVar = (name: string, fallback: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback

function render() {
  if (!chartRef.value || !stats.value) return
  if (!chart) chart = echarts.init(chartRef.value)
  const t = stats.value.trend
  const indigo = cssVar('--indigo', '#9aa4ef'), red = cssVar('--red', '#f97316'), text3 = cssVar('--text-3', '#94A3B8')
  chart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    grid: { left: 36, right: 16, top: 16, bottom: 24 },
    xAxis: { type: 'category', data: t.map((d) => d.date.slice(5)), axisLabel: { color: text3, fontSize: 10 }, axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: 1, axisLabel: { color: text3, fontSize: 10 }, splitLine: { lineStyle: { color: 'rgba(154,164,239,0.10)' } } },
    series: [
      { name: '任务数', type: 'bar', barMaxWidth: 22, data: t.map((d) => d.total), itemStyle: { color: indigo, opacity: 0.85, borderRadius: [3, 3, 0, 0] } },
      { name: '失败数', type: 'line', smooth: true, data: t.map((d) => d.failed), itemStyle: { color: red }, lineStyle: { width: 2 } },
    ],
  })
}

async function loadTasks() {
  loading.value = true
  try {
    const r = await wrongBookMonitorApi.tasks({ ...q, days: days.value, status: q.status || undefined, stage: q.stage || undefined, keyword: q.keyword || undefined })
    tasks.value = r.items
    total.value = r.total
  } finally { loading.value = false }
}
function search() { q.page = 1; loadTasks() }
async function reloadAll() {
  stats.value = await wrongBookMonitorApi.stats(days.value)
  await nextTick()
  render()
  await loadTasks()
}
async function openItem(id: string) { item.value = await wrongBookMonitorApi.item(id); drawer.value = true }
async function retry(id: string) {
  try { await ElMessageBox.confirm('将重新识别这道题，不扣学生的每日额度。确定吗？', '重试识别', { type: 'warning' }) } catch { return }
  await wrongBookMonitorApi.retry(id)
  ElMessage.success('已提交重试，稍后刷新查看结果')
  setTimeout(reloadAll, 2500)
}

const onResize = () => chart?.resize()
onMounted(() => { reloadAll(); window.addEventListener('resize', onResize) })
onBeforeUnmount(() => { window.removeEventListener('resize', onResize); chart?.dispose() })
</script>

<style scoped>
.kpis { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; flex-shrink: 0; }
.kpi { position: relative; padding: 14px 16px; overflow: hidden; }
.kpi b { display: block; font-size: 24px; font-weight: 700; line-height: 1.2; color: var(--c); }
.kpi b small { margin-left: 2px; font-size: 14px; }
.kpi span:not(.wb-stripe) { font-size: 12.5px; color: var(--text-2); }
.kpi em { display: block; margin-top: 1px; font-style: normal; font-size: 12px; color: var(--text-3); }
.panels { display: grid; grid-template-columns: 1.9fr 1fr; gap: 10px; flex-shrink: 0; }
.chart { height: 220px; margin-top: 8px; }
.legend { gap: 12px; font-size: 12px; color: var(--text-3); }
.lg { display: inline-block; width: 8px; height: 8px; margin-right: 5px; }
.lg--bar { border-radius: 2px; background: var(--indigo); }
.lg--dot { border-radius: 50%; background: var(--red); }
.bars { display: flex; align-items: center; gap: 10px; padding: 5px 0; color: var(--text-2); }
.bars__l { width: 92px; flex-shrink: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bars__t { flex: 1; height: 6px; border-radius: 3px; overflow: hidden; background: color-mix(in srgb, var(--text-3) 24%, transparent); }
.bars__t i { display: block; height: 100%; border-radius: 3px; background: var(--c); }
.bars b { width: 56px; text-align: right; color: var(--text-1); }
.bars em { margin-left: 4px; font-style: normal; font-size: 11px; font-weight: 400; color: var(--red); }
.table-card { flex: none; }
.tbar { padding: 14px 15px 10px; }
.pager { margin: 12px 15px; justify-content: flex-end; }

.dt h4 { margin: 18px 0 8px; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-3); }
.dt__txt { font-size: 14px; line-height: 1.7; color: var(--text-1); white-space: pre-wrap; }
.dt__img { width: 100%; margin-top: 10px; border-radius: 4px; }
.dt__steps { margin: 6px 0 0; padding-left: 20px; font-size: 13.5px; line-height: 1.8; }
.dt__task { display: flex; align-items: center; gap: 12px; padding: 4px 0; font-size: 12.5px; }

@media (max-width: 1100px) { .kpis { grid-template-columns: repeat(2, 1fr); } .panels { grid-template-columns: 1fr; } }
</style>
