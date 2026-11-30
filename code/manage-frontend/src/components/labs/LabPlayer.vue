<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { LabEngine, type LabEvent, type LabSnapshot, type LabSpec, type SpecIssue } from './engine'

const props = defineProps<{ spec: LabSpec; dark?: boolean }>()
const emit = defineEmits<{
  (e: 'ready'): void
  (e: 'spec-error', issues: SpecIssue[]): void
  (e: 'progress', p: { event: 'lesson_done'; lessonId: string }): void
}>()

const host = ref<HTMLElement>()
const engine = shallowRef<LabEngine>()
const snap = ref<LabSnapshot>()
const lessonIdx = ref(0)
const status = ref<'loading' | 'ready' | 'error'>('loading')
const issues = ref<SpecIssue[]>([])
const speed = ref(1)
const timedOut = ref(false)
let timer = 0
const canvases = ref<HTMLCanvasElement[]>([])

const lesson = computed(() => props.spec.lessons[lessonIdx.value])
const task = computed(() => lesson.value?.task)

function handle(e: LabEvent) {
  if (e.type === 'tick') { snap.value = e.snapshot; drawCharts(); return }
  if (e.type === 'ready') { status.value = 'ready'; clearTimeout(timer); emit('ready') }
  else if (e.type === 'spec-error') { status.value = 'error'; issues.value = e.issues; emit('spec-error', e.issues) }
  else if (e.type === 'progress') emit('progress', { event: e.event, lessonId: e.lessonId })
}

function mount() {
  engine.value?.dispose()
  status.value = 'loading'; timedOut.value = false; lessonIdx.value = 0
  if (!host.value) return
  const eng = new LabEngine(host.value, props.spec, props.dark)
  eng.on(handle)
  engine.value = eng
  clearTimeout(timer)
  timer = window.setTimeout(() => { if (status.value === 'loading') timedOut.value = true }, 10000)
}

onMounted(mount)
onBeforeUnmount(() => { clearTimeout(timer); engine.value?.dispose() })
watch(() => props.spec, mount)
watch(() => props.dark, d => engine.value?.setTheme(!!d))

function pick(i: number) { lessonIdx.value = i; engine.value?.openLesson(i) }
function onParam(k: string, v: number) { engine.value?.setParam(k, v) }
function togglePlay() { snap.value?.playing ? engine.value?.pause() : engine.value?.play() }
function onSpeed() { engine.value?.setSpeed(speed.value) }
function download() {
  const csv = engine.value?.toCsv(); if (!csv) return
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv' }))
  a.download = `${props.spec.meta.code}-records.csv`; a.click(); URL.revokeObjectURL(a.href)
}
function fullscreen() { host.value?.parentElement?.requestFullscreen?.() }

function drawCharts() {
  const cs = snap.value?.charts ?? []
  cs.forEach((c, i) => {
    const cv = canvases.value[i]; if (!cv) return
    const ctx = cv.getContext('2d'); if (!ctx) return
    const w = cv.width, h = cv.height
    ctx.clearRect(0, 0, w, h)
    ctx.strokeStyle = 'rgba(127,127,127,.35)'; ctx.strokeRect(0.5, 0.5, w - 1, h - 1)
    const pts = c.points; if (pts.length < 2) return
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1])
    const x0 = Math.min(...xs), x1 = Math.max(...xs, x0 + 1e-6)
    let y0 = Math.min(...ys), y1 = Math.max(...ys)
    if (y1 - y0 < 1e-6) { y0 -= 1; y1 += 1 }
    ctx.strokeStyle = '#4f7cff'; ctx.lineWidth = 1.5; ctx.beginPath()
    pts.forEach(([x, y], k) => {
      const px = 4 + ((x - x0) / (x1 - x0)) * (w - 8), py = h - 4 - ((y - y0) / (y1 - y0)) * (h - 8)
      k ? ctx.lineTo(px, py) : ctx.moveTo(px, py)
    })
    ctx.stroke()
  })
}
</script>

<template>
  <div class="lab-player">
    <div class="lab-stage">
      <div ref="host" class="lab-canvas" />
      <div v-if="status === 'loading'" class="lab-mask">
        {{ timedOut ? '加载较慢，请检查网络或在电脑上使用' : '实验加载中…' }}
        <el-button v-if="timedOut" size="small" @click="mount">重新加载</el-button>
      </div>
      <div v-else-if="status === 'error'" class="lab-mask lab-err">
        实验规格有误，无法打开
        <ul><li v-for="(i, k) in issues.slice(0, 5)" :key="k">{{ i.path }}：{{ i.message }}</li></ul>
      </div>
      <div v-else-if="snap?.diverged" class="lab-mask">
        数值发散，请调整参数后重置 <el-button size="small" @click="engine?.reset()">重置</el-button>
      </div>
      <div class="lab-bar">
        <el-button size="small" @click="togglePlay">{{ snap?.playing ? '暂停' : '播放' }}</el-button>
        <el-button size="small" @click="engine?.reset()">重置</el-button>
        <el-button size="small" @click="engine?.resetView()">重置视角</el-button>
        <el-select v-model="speed" size="small" style="width: 80px" @change="onSpeed">
          <el-option v-for="s in [0.25, 0.5, 1, 2]" :key="s" :label="`${s}x`" :value="s" />
        </el-select>
        <el-button size="small" @click="fullscreen">大屏</el-button>
      </div>
    </div>

    <aside v-if="lesson" class="lab-side">
      <div v-if="spec.lessons.length > 1" class="lab-lessons">
        <el-button v-for="(l, i) in spec.lessons" :key="l.id" size="small" :type="i === lessonIdx ? 'primary' : 'default'" @click="pick(i)">
          {{ i + 1 }}. {{ l.title }}
        </el-button>
      </div>

      <section>
        <h4>{{ lesson.title }}</h4>
        <p class="lab-explain">{{ lesson.explain }}</p>
        <ol class="lab-steps"><li v-for="(s, i) in lesson.steps" :key="i">{{ s }}</li></ol>
      </section>

      <section v-if="task">
        <h4>探究任务 <el-tag v-if="snap?.taskDone" size="small" type="success">已完成</el-tag></h4>
        <p>目标：{{ task.goal }}</p>
        <p class="lab-muted">记录数据 {{ snap?.records.length ?? 0 }} / {{ task.done_when.records_at_least }} 次</p>
        <p v-if="snap?.taskDone" class="lab-summary">总结：{{ task.summary }}</p>
      </section>

      <section>
        <h4>参数</h4>
        <div v-for="p in lesson.params" :key="p.key" class="lab-param">
          <span>{{ p.label }}</span>
          <el-slider :model-value="snap?.params[p.key] ?? p.default" :min="p.min" :max="p.max" :step="p.step ?? (p.max - p.min) / 100"
            size="small" @update:model-value="(v: number | number[]) => onParam(p.key, v as number)" />
          <span class="lab-muted">{{ (snap?.params[p.key] ?? p.default).toFixed(2) }} {{ p.unit }}</span>
        </div>
      </section>

      <section>
        <h4>读数</h4>
        <div v-for="r in snap?.readouts ?? []" :key="r.label" class="lab-readout"><span>{{ r.label }}</span><b>{{ r.text }}</b></div>
        <div class="lab-actions">
          <el-button size="small" type="primary" @click="engine?.record()">记录数据</el-button>
          <el-button size="small" :disabled="!snap?.records.length" @click="download">导出 CSV</el-button>
          <el-button size="small" :disabled="!snap?.records.length" @click="engine?.clearRecords()">清空</el-button>
        </div>
      </section>

      <section v-if="snap?.charts.length">
        <h4>图表</h4>
        <div v-for="(c, i) in snap.charts" :key="c.spec.title">
          <div class="lab-muted">{{ c.spec.title }}</div>
          <canvas :ref="el => { if (el) canvases[i] = el as HTMLCanvasElement }" width="280" height="90" class="lab-chart" />
        </div>
      </section>

      <section v-if="snap?.records.length">
        <h4>数据表</h4>
        <el-table :data="snap.records.map(r => ({ t: r.t.toFixed(2), ...Object.fromEntries(Object.entries(r.values).map(([k, v]) => [k, v.toFixed(3)])) }))" size="small" max-height="180">
          <el-table-column prop="t" label="t/s" width="60" />
          <el-table-column v-for="k in Object.keys(snap.records[0].values)" :key="k" :prop="k" :label="k" min-width="80" />
        </el-table>
      </section>
    </aside>
  </div>
</template>

<style scoped>
.lab-player { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 12px; min-height: 520px; }
.lab-stage { position: relative; border-radius: 8px; overflow: hidden; min-height: 520px; }
.lab-canvas { position: absolute; inset: 0; }
.lab-mask { position: absolute; inset: 0; display: flex; flex-direction: column; gap: 8px; align-items: center; justify-content: center; background: rgba(0,0,0,.45); color: #fff; z-index: 2; }
.lab-err ul { margin: 0; padding-left: 18px; font-size: 12px; }
.lab-bar { position: absolute; left: 8px; bottom: 8px; display: flex; gap: 6px; z-index: 3; }
.lab-side { overflow: auto; max-height: 640px; display: flex; flex-direction: column; gap: 10px; }
.lab-side h4 { margin: 0 0 6px; font-size: 14px; }
.lab-lessons { display: flex; flex-wrap: wrap; gap: 6px; }
.lab-explain { margin: 0 0 6px; font-size: 13px; line-height: 1.6; }
.lab-steps { margin: 0; padding-left: 18px; font-size: 13px; line-height: 1.7; }
.lab-muted { font-size: 12px; opacity: .7; }
.lab-summary { background: rgba(79,124,255,.1); padding: 6px 8px; border-radius: 6px; font-size: 13px; }
.lab-param { display: grid; grid-template-columns: 64px 1fr 80px; align-items: center; gap: 8px; font-size: 13px; }
.lab-readout { display: flex; justify-content: space-between; font-size: 13px; padding: 2px 0; }
.lab-actions { display: flex; gap: 6px; margin-top: 6px; }
.lab-chart { width: 100%; height: 90px; display: block; }
@media (max-width: 900px) { .lab-player { grid-template-columns: 1fr; } }
</style>
