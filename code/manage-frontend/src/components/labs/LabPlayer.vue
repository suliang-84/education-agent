<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { LabEngine, type LabEvent, type LabSnapshot, type LabSpec, type SpecIssue } from './engine'

const props = defineProps<{ spec: LabSpec }>()
const emit = defineEmits<{
  (e: 'ready'): void
  (e: 'spec-error', issues: SpecIssue[]): void
  (e: 'progress', p: { event: 'lesson_done'; lessonId: string }): void
}>()

const stageWrap = ref<HTMLElement>()
const host = ref<HTMLElement>()
const engine = shallowRef<LabEngine>()
const snap = ref<LabSnapshot>()
const lessonIdx = ref(0)
const status = ref<'loading' | 'ready' | 'error'>('loading')
const issues = ref<SpecIssue[]>([])
const speed = ref(1)
const timedOut = ref(false)
const doneLessons = ref(new Set<string>())
const canvases = ref<HTMLCanvasElement[]>([])
let timer = 0
let themeObserver: MutationObserver | undefined

const lesson = computed(() => props.spec.lessons[lessonIdx.value])
const task = computed(() => lesson.value?.task)
/** 有微分方程（随时间演化）的课时才显示时间、播放 / 重置、倍速；纯参数驱动的（如函数图像）不需要 */
const dynamic = computed(() => (lesson.value?.equations.length ?? 0) > 0)
const need = computed(() => task.value?.done_when.records_at_least ?? 0)
const got = computed(() => snap.value?.records.length ?? 0)
const isDark = () => document.documentElement.getAttribute('data-theme') === 'dark'

function handle(e: LabEvent) {
  if (e.type === 'tick') {
    snap.value = e.snapshot
    if (e.snapshot.taskDone && lesson.value) doneLessons.value = new Set(doneLessons.value).add(lesson.value.id)
    drawCharts()
    return
  }
  if (e.type === 'ready') { status.value = 'ready'; clearTimeout(timer); emit('ready') }
  else if (e.type === 'spec-error') { status.value = 'error'; issues.value = e.issues; emit('spec-error', e.issues) }
  else if (e.type === 'progress') emit('progress', { event: e.event, lessonId: e.lessonId })
}

function mount() {
  engine.value?.dispose()
  status.value = 'loading'; timedOut.value = false; lessonIdx.value = 0; doneLessons.value = new Set()
  if (!host.value) return
  const eng = new LabEngine(host.value, props.spec, isDark())
  eng.on(handle)
  engine.value = eng
  clearTimeout(timer)
  timer = window.setTimeout(() => { if (status.value === 'loading') timedOut.value = true }, 10000)
}

onMounted(() => {
  mount()
  // 跟随系统的深浅主题切换 3D 场景的底色
  themeObserver = new MutationObserver(() => engine.value?.setTheme(isDark()))
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
})
onBeforeUnmount(() => { clearTimeout(timer); themeObserver?.disconnect(); engine.value?.dispose() })
watch(() => props.spec, mount)

function pick(i: number) { lessonIdx.value = i; engine.value?.openLesson(i) }
function onParam(k: string, v: number) { engine.value?.setParam(k, v) }
function togglePlay() { snap.value?.playing ? engine.value?.pause() : engine.value?.play() }
function setSpeed(s: number) { speed.value = s; engine.value?.setSpeed(s) }
function download() {
  const csv = engine.value?.toCsv(); if (!csv) return
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv' }))
  a.download = `${props.spec.meta.code}-records.csv`; a.click(); URL.revokeObjectURL(a.href)
}
function fullscreen() { stageWrap.value?.requestFullscreen?.() }

function drawCharts() {
  const cs = snap.value?.charts ?? []
  cs.forEach((c, i) => {
    const cv = canvases.value[i]; if (!cv) return
    const ctx = cv.getContext('2d'); if (!ctx) return
    const w = cv.width, h = cv.height
    ctx.clearRect(0, 0, w, h)
    const pts = c.points
    if (pts.length < 2) return
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1])
    const x0 = Math.min(...xs), x1 = Math.max(...xs, x0 + 1e-6)
    let y0 = Math.min(...ys), y1 = Math.max(...ys)
    if (y1 - y0 < 1e-6) { y0 -= 1; y1 += 1 }
    const px = (x: number) => 6 + ((x - x0) / (x1 - x0)) * (w - 12)
    const py = (y: number) => h - 6 - ((y - y0) / (y1 - y0)) * (h - 12)
    // 零线
    if (y0 < 0 && y1 > 0) { ctx.strokeStyle = 'rgba(127,127,127,.3)'; ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.moveTo(0, py(0)); ctx.lineTo(w, py(0)); ctx.stroke(); ctx.setLineDash([]) }
    const grad = ctx.createLinearGradient(0, 0, 0, h)
    grad.addColorStop(0, 'rgba(94,141,249,.28)'); grad.addColorStop(1, 'rgba(94,141,249,0)')
    ctx.beginPath(); pts.forEach(([x, y], k) => (k ? ctx.lineTo(px(x), py(y)) : ctx.moveTo(px(x), py(y))))
    ctx.lineTo(px(pts[pts.length - 1][0]), h); ctx.lineTo(px(pts[0][0]), h); ctx.closePath(); ctx.fillStyle = grad; ctx.fill()
    ctx.strokeStyle = '#5e8df9'; ctx.lineWidth = 2; ctx.lineJoin = 'round'; ctx.beginPath()
    pts.forEach(([x, y], k) => (k ? ctx.lineTo(px(x), py(y)) : ctx.moveTo(px(x), py(y))))
    ctx.stroke()
    const [lx, ly] = pts[pts.length - 1]
    ctx.fillStyle = '#5e8df9'; ctx.beginPath(); ctx.arc(px(lx), py(ly), 3.5, 0, Math.PI * 2); ctx.fill()
  })
}
</script>

<template>
  <div class="lp">
    <!-- 课时导航：每个课时一个步骤，完成探究任务后打勾 -->
    <div v-if="spec.lessons.length > 1" class="surface lp__lessons">
      <button v-for="(l, i) in spec.lessons" :key="l.id" type="button" class="lp__ls" :class="{ on: i === lessonIdx, done: doneLessons.has(l.id) }" @click="pick(i)">
        <i class="lp__ls-n">{{ doneLessons.has(l.id) ? '✓' : i + 1 }}</i>
        <span>{{ l.title }}</span>
      </button>
    </div>

    <div class="lp__main">
      <!-- 左栏：舞台 + 讲解 + 记录 -->
      <div class="lp__left">
        <section ref="stageWrap" class="surface lp__stage">
          <div ref="host" class="lp__canvas" />
          <span v-if="snap?.interactive" class="lp__tip">可直接拖动 / 点击场景中的器具</span>
          <div v-if="status === 'loading'" class="lp__mask">
            {{ timedOut ? '加载较慢，请检查网络或在电脑上使用' : '实验加载中…' }}
            <el-button v-if="timedOut" size="small" @click="mount">重新加载</el-button>
          </div>
          <div v-else-if="status === 'error'" class="lp__mask">
            实验规格有误，无法打开
            <ul><li v-for="(i, k) in issues.slice(0, 5)" :key="k">{{ i.path }}：{{ i.message }}</li></ul>
          </div>
          <div v-else-if="snap?.halted" class="lp__done">实验已结束 <button type="button" @click="engine?.reset()">重置</button></div>
        <div v-else-if="snap?.diverged" class="lp__mask">
            数值发散，请调整参数后重置 <el-button size="small" @click="engine?.reset()">重置</el-button>
          </div>
          <div v-if="dynamic" class="lp__time wb-mono">t = {{ (snap?.t ?? 0).toFixed(2) }} s</div>

          <div class="lp__bar">
            <template v-if="dynamic">
              <button type="button" class="lp__btn" :title="snap?.playing ? '暂停' : '播放'" @click="togglePlay"><SvgIcon :name="snap?.playing ? 'pause' : 'play'" :size="16" /></button>
              <button type="button" class="lp__btn" title="重置实验" @click="engine?.reset()"><SvgIcon name="reset_default" :size="16" /></button>
            </template>
            <button type="button" class="lp__btn" title="重置视角" @click="engine?.resetView()"><SvgIcon name="lab_view" :size="16" /></button>
            <template v-if="dynamic">
              <span class="lp__sep" />
              <span class="lp__speed" role="group" aria-label="播放速度">
                <button v-for="s in [0.5, 1, 2]" :key="s" type="button" :class="{ on: speed === s }" @click="setSpeed(s)">{{ s }}×</button>
              </span>
            </template>
            <span class="lp__sep" />
            <button v-if="snap?.hasSound" type="button" class="lp__btn" :class="{ on: snap?.soundOn }" :title="snap?.soundOn ? '关闭声音' : '打开声音'" @click="engine?.setSound(!snap?.soundOn)"><SvgIcon name="lab_sound" :size="16" /></button>
          <button type="button" class="lp__btn" title="大屏（全屏）" @click="fullscreen"><SvgIcon name="lab_fullscreen" :size="16" /></button>
            <button type="button" class="lp__rec" @click="engine?.record()"><SvgIcon name="add" :size="13" />记录数据</button>
          </div>
        </section>

    <template v-if="lesson">
      <section class="surface wb-pad lp__card">
        <h4><SvgIcon name="wb_doc" :size="14" />{{ lesson.title }}</h4>
        <p class="lp__explain">{{ lesson.explain }}</p>
        <ol class="lp__steps"><li v-for="(s, i) in lesson.steps" :key="i"><i>{{ i + 1 }}</i><span>{{ s }}</span></li></ol>
      </section>

      <section class="surface wb-pad lp__card">
        <h4><SvgIcon name="wb_steps" :size="14" />测量记录
          <span class="lp__acts">
            <button type="button" :disabled="!snap?.records.length" @click="download">导出 CSV</button>
            <button type="button" :disabled="!snap?.records.length" @click="engine?.clearRecords()">清空</button>
          </span>
        </h4>
        <el-table v-if="snap?.records.length" :data="snap.records.map(r => ({ t: r.t.toFixed(2), q: r.quest ? `第 ${r.quest.no} 题 ${r.quest.ok ? '✓' : '✗'}` : '', ...Object.fromEntries(Object.entries(r.values).map(([k, v]) => [k, v.toFixed(3)])) }))" size="small" max-height="220">
          <el-table-column prop="t" label="t/s" width="64" />
          <el-table-column v-if="snap.quests.length" prop="q" label="判定" width="84" />
          <el-table-column v-for="k in Object.keys(snap.records[0].values)" :key="k" :prop="k" :label="k" min-width="84" />
        </el-table>
        <div v-else class="lp__empty">还没有记录。调好参数后，点舞台下方的「记录数据」把当前读数记下来。</div>
      </section>
      </template>
      </div>

      <!-- 右栏：任务 / 参数 / 读数 / 图表 -->
      <aside v-if="lesson" class="lp__side">
        <!-- 新版任务：三道探究题，按顺序一次一题；调好参数点「记录数据」，系统判定这一题 -->
        <section v-if="snap?.quests.length" class="surface wb-pad lp__card lp__quest" :class="{ 'is-done': snap.taskDone }">
          <h4><SvgIcon name="wb_check_list" :size="14" />探究任务<span class="lp__qn wb-mono">{{ snap.quests.filter(q => q.state === 'done').length }} / {{ snap.quests.length }}</span><span v-if="snap.taskDone" class="lp__ok">全部完成</span></h4>
          <ol class="lp__qs">
            <li v-for="(q, i) in snap.quests" :key="i" :class="q.state">
              <i class="lp__qdot">{{ q.state === 'done' ? '✓' : i + 1 }}</i>
              <div class="lp__qbody">
                <div v-if="q.state !== 'locked'" class="lp__qask">{{ q.ask }}</div>
                <div v-else class="lp__qask">完成上一题后解锁</div>
                <div v-if="q.state === 'done' && q.summary" class="lp__qsum">{{ q.summary }}</div>
              </div>
            </li>
          </ol>
          <div v-if="snap.feedback" class="lp__fb" :class="snap.feedback.ok ? 'is-ok' : 'is-bad'">
            <b>第 {{ snap.feedback.no }} 题</b>{{ snap.feedback.text }}
          </div>
          <p v-else-if="!snap.taskDone" class="lp__hint">调好参数后点「记录数据」，系统会检查你做的这一题。</p>
        </section>

        <section v-else-if="task" class="surface wb-pad lp__card lp__task" :class="{ 'is-done': snap?.taskDone }">
          <h4><SvgIcon name="wb_check_list" :size="14" />探究任务<span v-if="snap?.taskDone" class="lp__ok">已完成</span></h4>
          <p class="lp__goal">{{ task.goal }}</p>
          <div class="lp__dots" :aria-label="`已记录 ${got} / ${need} 次`">
            <i v-for="n in need" :key="n" :class="{ on: n <= got }" />
            <span class="wb-mono">{{ Math.min(got, need) }} / {{ need }}</span>
          </div>
          <div v-if="snap?.taskDone" class="lp__sum">{{ task.summary }}</div>
          <p v-else class="lp__hint">调整参数后点「记录数据」，记满 {{ need }} 次即完成。</p>
        </section>

        <section class="surface wb-pad lp__card">
          <h4><SvgIcon name="config" :size="14" />实验参数</h4>
          <div v-for="p in lesson.params" :key="p.key" class="lp__param" :class="{ 'is-inline': p.type === 'switch' }">
            <div class="lp__param-h">
              <span>{{ p.label }}</span>
              <el-switch v-if="p.type === 'switch'" :model-value="(snap?.params[p.key] ?? p.default) > 0" size="small" @update:model-value="(v: string | number | boolean) => onParam(p.key, v ? 1 : 0)" />
              <b v-else-if="p.type !== 'select'" class="wb-mono">{{ (snap?.params[p.key] ?? p.default).toFixed(2) }}<small>{{ p.unit }}</small></b>
            </div>
            <div v-if="p.type === 'select'" class="lp__opts">
              <button v-for="o in p.options" :key="o.value" type="button" :class="{ on: (snap?.params[p.key] ?? p.default) === o.value }" @click="onParam(p.key, o.value)">{{ o.label }}</button>
            </div>
            <el-slider v-else-if="p.type !== 'switch'" :model-value="snap?.params[p.key] ?? p.default" :min="p.min" :max="p.max" :step="p.step ?? ((p.max ?? 1) - (p.min ?? 0)) / 100" :show-tooltip="false"
              @update:model-value="(v: number | number[]) => onParam(p.key, v as number)" />
          </div>
        </section>

        <section class="surface wb-pad lp__card">
          <h4><SvgIcon name="wb_pulse" :size="14" />实时读数</h4>
          <div class="lp__reads">
            <div v-for="r in snap?.readouts ?? []" :key="r.label" class="lp__read"><span>{{ r.label }}</span><b class="wb-mono">{{ r.text }}</b></div>
          </div>
        </section>

        <section v-if="snap?.charts.length" class="surface wb-pad lp__card">
          <h4><SvgIcon name="wb_bars" :size="14" />变化曲线</h4>
          <div v-for="(c, i) in snap.charts" :key="c.spec.title" class="lp__chart">
            <div class="lp__chart-t"><span>{{ c.spec.title }}</span><span v-if="c.spec.yLabel">{{ c.spec.yLabel }}</span></div>
            <canvas :ref="el => { if (el) canvases[i] = el as HTMLCanvasElement }" width="360" height="110" />
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.lp { display: flex; flex-direction: column; gap: 10px; }
.lp > * { flex-shrink: 0; }

/* 课时导航 */
.lp__lessons { display: flex; gap: 6px; flex-wrap: wrap; padding: 8px; }
.lp__ls { display: inline-flex; align-items: center; gap: 8px; height: 34px; padding: 0 14px 0 8px; border: 1px solid transparent; border-radius: 4px; background: transparent; font: inherit; font-size: 13px; color: var(--text-2); cursor: pointer; }
.lp__ls:hover { color: var(--indigo); background: color-mix(in srgb, var(--indigo) 6%, transparent); }
.lp__ls-n { display: grid; place-items: center; width: 20px; height: 20px; border-radius: 50%; font-style: normal; font-size: 11.5px; font-weight: 700; color: var(--text-2); background: color-mix(in srgb, var(--text-3) 22%, transparent); }
.lp__ls.on { color: var(--text-1); font-weight: 600; border-color: color-mix(in srgb, var(--indigo) 35%, transparent); background: color-mix(in srgb, var(--indigo) 8%, transparent); }
.lp__ls.on .lp__ls-n { color: #fff; background: var(--indigo); }
.lp__ls.done .lp__ls-n { color: #fff; background: var(--green); }

/* 主区：舞台 + 右栏 */
.lp__main { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 10px; align-items: start; }
.lp__stage { position: relative; height: clamp(440px, 62vh, 660px); padding: 0; overflow: hidden; }
.lp__canvas { position: absolute; inset: 0; }
.lp__time { position: absolute; top: 12px; left: 14px; z-index: 2; padding: 3px 9px; border-radius: 4px; font-size: 12px; color: #e6eaf5; background: rgba(15, 23, 42, 0.55); backdrop-filter: blur(6px); }
.lp__mask { position: absolute; inset: 0; z-index: 3; display: flex; flex-direction: column; gap: 8px; align-items: center; justify-content: center; background: rgba(15, 23, 42, 0.5); color: #fff; font-size: 13px; }
.lp__mask ul { margin: 0; padding-left: 18px; font-size: 12px; }

/* 悬浮控制条（毛玻璃） */
.lp__bar { white-space: nowrap; position: absolute; left: 50%; bottom: 14px; z-index: 2; transform: translateX(-50%); display: flex; align-items: center; gap: 4px; max-width: calc(100% - 24px); padding: 5px 6px; border: 1px solid rgba(255, 255, 255, 0.18); border-radius: 6px; background: rgba(15, 23, 42, 0.62); backdrop-filter: blur(12px) saturate(1.3); box-shadow: 0 8px 28px rgba(15, 23, 42, 0.28); }
.lp__btn { display: grid; place-items: center; width: 32px; height: 32px; border: 0; border-radius: 4px; background: transparent; color: #e6eaf5; cursor: pointer; transition: background 0.12s; }
.lp__btn:hover { background: rgba(255, 255, 255, 0.14); }
.lp__btn.on { color: #8fb0ff; background: rgba(122, 162, 255, 0.22); }
.lp__sep { width: 1px; height: 18px; margin: 0 4px; background: rgba(255, 255, 255, 0.2); }
.lp__speed { display: inline-flex; gap: 2px; }
.lp__speed button { height: 26px; padding: 0 8px; border: 0; border-radius: 4px; background: transparent; font: inherit; font-size: 12px; color: #c3cadb; cursor: pointer; }
.lp__speed button:hover { color: #fff; }
.lp__speed button.on { color: #fff; background: rgba(255, 255, 255, 0.18); font-weight: 600; }
.lp__rec { flex-shrink: 0; white-space: nowrap; display: inline-flex; align-items: center; gap: 5px; height: 30px; margin-left: 4px; padding: 0 14px; border: 0; border-radius: 4px; font: inherit; font-size: 13px; font-weight: 600; color: #fff; cursor: pointer; background: linear-gradient(135deg, #7aa2ff, #5e8df9); box-shadow: 0 2px 10px rgba(94, 141, 249, 0.45); }
.lp__rec:hover { background: linear-gradient(135deg, #6e9bff, #4a77f0); }

/* 右栏卡片 */
.lp__side { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.lp__card h4 { display: flex; align-items: center; gap: 6px; margin: 0 0 10px; font-size: 13px; font-weight: 700; color: var(--text-1); }
.lp__card h4 :deep(.svg-icon) { color: var(--indigo); }
.lp__ok { margin-left: auto; padding: 1px 9px; border-radius: 9999px; font-size: 11.5px; font-weight: 600; color: var(--green); background: color-mix(in srgb, var(--green) 12%, transparent); }
.lp__goal { margin: 0 0 10px; font-size: 14px; line-height: 1.6; color: var(--text-1); }
.lp__dots { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; }
.lp__dots i { width: 14px; height: 6px; border-radius: 3px; background: color-mix(in srgb, var(--text-3) 26%, transparent); transition: background 0.25s; }
.lp__dots i.on { background: linear-gradient(90deg, #7aa2ff, #5e8df9); }
.lp__task.is-done .lp__dots i.on { background: var(--green); }
.lp__dots span { margin-left: 6px; font-size: 12px; color: var(--text-2); }
.lp__qn { margin-left: 6px; font-size: 12px; font-weight: 600; color: var(--text-3); }
.lp__qs { margin: 0; padding: 0; list-style: none; display: grid; gap: 10px; }
.lp__qs li { display: flex; gap: 10px; align-items: flex-start; }
.lp__qdot { flex: 0 0 22px; height: 22px; margin-top: 1px; display: grid; place-items: center; border-radius: 50%; font-style: normal; font-size: 12px; font-weight: 700; color: var(--text-2); background: color-mix(in srgb, var(--text-3) 22%, transparent); }
.lp__qs li.active .lp__qdot { color: #fff; background: linear-gradient(135deg, #7aa2ff, #5e8df9); box-shadow: 0 0 0 4px color-mix(in srgb, #5e8df9 20%, transparent); }
.lp__qs li.done .lp__qdot { color: #fff; background: var(--green); }
.lp__qask { font-size: 13.5px; line-height: 1.65; color: var(--text-1); }
.lp__qs li.locked .lp__qask { color: var(--text-3); }
.lp__qs li.done .lp__qask { color: var(--text-2); }
.lp__qsum { margin-top: 3px; font-size: 12.5px; line-height: 1.6; color: var(--green); }
.lp__fb { margin-top: 10px; padding: 8px 10px; border-left: 3px solid var(--amber); border-radius: 4px; font-size: 13px; line-height: 1.65; color: var(--text-1); background: color-mix(in srgb, var(--amber) 10%, transparent); }
.lp__fb b { margin-right: 8px; }
.lp__fb.is-ok { border-left-color: var(--green); background: color-mix(in srgb, var(--green) 10%, transparent); }
.lp__tip { position: absolute; left: 14px; top: 12px; z-index: 2; padding: 3px 9px; border-radius: 4px; font-size: 12px; color: #fff; background: rgba(15, 23, 42, 0.55); pointer-events: none; }
.lp__hint { margin: 8px 0 0; font-size: 12px; color: var(--text-3); }
.lp__sum { margin-top: 10px; padding: 8px 10px; border-left: 3px solid var(--green); border-radius: 4px; font-size: 13px; line-height: 1.7; color: var(--text-1); background: color-mix(in srgb, var(--green) 9%, transparent); }

.lp__param + .lp__param { margin-top: 6px; }
.lp__param-h { display: flex; justify-content: space-between; align-items: baseline; font-size: 13px; color: var(--text-2); }
.lp__param-h b { font-size: 13px; color: var(--text-1); }
.lp__param.is-inline .lp__param-h { align-items: center; }
.lp__opts { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.lp__opts button { padding: 3px 12px; border: 1px solid var(--border-strong, var(--border)); border-radius: 4px; background: transparent; font: inherit; font-size: 12.5px; color: var(--text-2); cursor: pointer; }
.lp__opts button:hover { color: var(--indigo); border-color: var(--indigo); }
.lp__opts button.on { color: #fff; border-color: transparent; background: linear-gradient(135deg, #7aa2ff, #5e8df9); }
.lp__done { position: absolute; top: 12px; right: 14px; z-index: 2; display: flex; align-items: center; gap: 10px; padding: 4px 12px; border-radius: 4px; font-size: 12.5px; color: #fff; background: rgba(15, 23, 42, 0.62); }
.lp__done button { padding: 0; border: 0; background: transparent; font: inherit; font-weight: 600; color: #8fb0ff; cursor: pointer; }
.lp__param-h small { margin-left: 3px; font-size: 11px; font-weight: 400; color: var(--text-3); }
.lp__param :deep(.el-slider) { --el-slider-height: 4px; margin: 0 6px; width: auto; }
.lp__param :deep(.el-slider__runway) { background-color: color-mix(in srgb, var(--text-3) 30%, transparent) !important; }

.lp__reads { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.lp__read { display: flex; flex-direction: column; gap: 3px; padding: 8px 10px; border-radius: 4px; background: color-mix(in srgb, var(--text-3) 9%, transparent); min-width: 0; }
.lp__read span { font-size: 12px; color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.lp__read b { font-size: 16px; font-weight: 700; color: var(--text-1); white-space: nowrap; }

.lp__chart + .lp__chart { margin-top: 10px; }
.lp__chart-t { display: flex; justify-content: space-between; margin-bottom: 4px; font-size: 12px; color: var(--text-3); }
.lp__chart canvas { display: block; width: 100%; height: 110px; border-radius: 4px; background: color-mix(in srgb, var(--text-3) 7%, transparent); }

/* 下方 */
.lp__left { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.lp__left > * { flex-shrink: 0; }
.lp__explain { margin: 0 0 12px; font-size: 13.5px; line-height: 1.8; color: var(--text-2); }
.lp__steps { margin: 0; padding: 0; list-style: none; display: grid; gap: 8px; }
.lp__steps li { display: flex; align-items: flex-start; gap: 10px; font-size: 13.5px; line-height: 1.7; color: var(--text-1); }
.lp__steps i { flex: 0 0 20px; height: 20px; margin-top: 2px; display: grid; place-items: center; border-radius: 50%; font-style: normal; font-size: 11.5px; font-weight: 700; color: var(--indigo); background: color-mix(in srgb, var(--indigo) 12%, transparent); }
.lp__acts { margin-left: auto; display: inline-flex; gap: 12px; }
.lp__acts button { padding: 0; border: 0; background: transparent; font: inherit; font-size: 12.5px; font-weight: 500; color: var(--indigo); cursor: pointer; }
.lp__acts button:disabled { color: var(--text-3); cursor: not-allowed; }
.lp__empty { padding: 18px 8px; text-align: center; font-size: 13px; line-height: 1.7; color: var(--text-3); }

@media (max-width: 1000px) { .lp__main { grid-template-columns: 1fr; } .lp__stage { height: 420px; } }
</style>
