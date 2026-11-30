import { validateSpec } from './spec/validate'
import type { ChartSpec, LabSpec, LessonSpec, SpecIssue } from './spec/types'
import { Simulation } from './solver/simulation'
import { LabScene } from './scene/render'

export interface ReadoutValue { label: string; text: string }
export interface ChartData { spec: ChartSpec; points: [number, number][] }
export interface RecordRow { t: number; values: Record<string, number> }

export interface LabSnapshot {
  t: number
  playing: boolean
  diverged: boolean
  /** 事件要求实验到此结束（如到达终点）：等待重置 */
  halted: boolean
  /** 当前课时有声音部件 / 声音是否开着 */
  hasSound: boolean
  soundOn: boolean
  params: Record<string, number>
  readouts: ReadoutValue[]
  charts: ChartData[]
  records: RecordRow[]
  taskDone: boolean
}

export type LabEvent =
  | { type: 'ready' }
  | { type: 'spec-error'; issues: SpecIssue[] }
  | { type: 'tick'; snapshot: LabSnapshot }
  | { type: 'progress'; event: 'lesson_done'; lessonId: string }

const MAX_POINTS = 600

/** 引擎对外控制器：不依赖 Vue / Element Plus，不发网络请求，不读存储。 */
export class LabEngine {
  private scene: LabScene
  private sim!: Simulation
  private lessonIdx = 0
  private playing = true
  private speed = 1
  private records: RecordRow[] = []
  private charts: ChartData[] = []
  private lastSample = 0
  private lastTick = 0
  private done = new Set<string>()
  private listeners = new Set<(e: LabEvent) => void>()

  constructor(host: HTMLElement, private spec: LabSpec, dark = false) {
    this.scene = new LabScene(host, dark)
    const issues = validateSpec(spec)
    if (issues.length) { queueMicrotask(() => this.emit({ type: 'spec-error', issues })); return }
    this.openLesson(0)
    this.scene.onFrame = dt => this.frame(dt)
    this.scene.start()
    queueMicrotask(() => this.emit({ type: 'ready' }))
  }

  get lesson(): LessonSpec { return this.spec.lessons[this.lessonIdx] }
  on(fn: (e: LabEvent) => void) { this.listeners.add(fn); return () => this.listeners.delete(fn) }
  private emit(e: LabEvent) { this.listeners.forEach(f => f(e)) }

  openLesson(i: number) {
    if (!this.spec.lessons[i]) return
    this.lessonIdx = i
    this.sim = new Simulation(this.lesson)
    this.records = []
    this.charts = (this.lesson.charts ?? []).map(spec => ({ spec, points: [] }))
    this.lastSample = 0
    this.scene.load(this.lesson, this.sim)
    this.playing = true
    this.pushTick(true)
  }

  setParam(k: string, v: number) { this.sim.setParam(k, v); if (this.lesson.params.find(p => p.key === k)?.resets) this.clearCharts() }
  play() { this.playing = true }
  pause() { this.playing = false }
  setSpeed(s: number) { this.speed = Math.min(4, Math.max(0.1, s)) }
  reset() { this.sim.reset(); this.clearCharts() }
  resetView() { this.scene.resetView() }
  setTheme(dark: boolean) { this.scene.setTheme(dark) }
  setSound(on: boolean) { this.scene.setSound(on); this.pushTick(true) }
  snapshotImage() { return this.scene.snapshot() }
  hasContent() { return this.scene.hasContent() }

  /** 记录数据：把当前所有读数 + 参数追加到表格 */
  record() {
    const row: RecordRow = { t: this.sim.t, values: {} }
    for (const r of this.lesson.readouts) row.values[r.label] = this.sim.value(r.expr)
    for (const p of this.lesson.params) row.values[p.label] = this.sim.params[p.key]
    this.records.push(row)
    this.checkTask()
    this.pushTick(true)
  }
  clearRecords() { this.records = []; this.pushTick(true) }

  toCsv(): string {
    if (!this.records.length) return ''
    const heads = Object.keys(this.records[0].values)
    const esc = (s: string) => /^[=+\-@]/.test(s) ? `'${s}` : s // 防 CSV 公式注入
    return [['t', ...heads].map(esc).join(','),
      ...this.records.map(r => [r.t, ...heads.map(h => r.values[h])].join(','))].join('\n')
  }

  /** 离线跑 seconds 秒，用于自检（不渲染） */
  simulate(seconds: number): { diverged: boolean; nonFinite: string[] } {
    const sim = new Simulation(this.lesson)
    for (let i = 0; i < seconds / 0.016 && !sim.diverged; i++) sim.advance(0.016)
    const bad = [...this.lesson.readouts.filter(r => !Number.isFinite(sim.value(r.expr))).map(r => r.label)]
    return { diverged: sim.diverged, nonFinite: bad }
  }

  dispose() { this.listeners.clear(); this.scene.dispose() }

  private clearCharts() { this.charts.forEach(c => (c.points = [])); this.lastSample = 0 }

  private frame(dt: number) {
    if (this.playing) {
      this.sim.advance(dt * this.speed)
      if (this.sim.t - this.lastSample >= 0.02) { this.lastSample = this.sim.t; this.sample() }
    }
    const now = performance.now()
    if (now - this.lastTick > 100) { this.lastTick = now; this.pushTick(false) }
  }

  private sample() {
    for (const c of this.charts) {
      const x = c.spec.x === 't' ? this.sim.t : this.sim.value(c.spec.x)
      const y = this.sim.value(c.spec.y)
      if (!Number.isFinite(x) || !Number.isFinite(y)) continue
      c.points.push([x, y])
      const win = c.spec.window ?? 10
      if (c.spec.x === 't') while (c.points.length && x - c.points[0][0] > win) c.points.shift()
      if (c.points.length > MAX_POINTS) c.points.shift()
    }
  }

  private checkTask() {
    const t = this.lesson.task
    if (t && !this.done.has(this.lesson.id) && this.records.length >= t.done_when.records_at_least) {
      this.done.add(this.lesson.id)
      this.emit({ type: 'progress', event: 'lesson_done', lessonId: this.lesson.id })
    }
  }

  private pushTick(_force: boolean) {
    const fmt = (r: LessonSpec['readouts'][number]) => {
      const v = this.sim.value(r.expr)
      return { label: r.label, text: Number.isFinite(v) ? `${v.toFixed(r.digits ?? 2)}${r.unit ? ' ' + r.unit : ''}` : '—' }
    }
    this.emit({ type: 'tick', snapshot: {
      t: this.sim.t, playing: this.playing, diverged: this.sim.diverged, halted: this.sim.halted, hasSound: this.scene.hasSound(), soundOn: this.scene.soundOn,
      params: { ...this.sim.params }, readouts: this.lesson.readouts.map(fmt),
      charts: this.charts.map(c => ({ spec: c.spec, points: c.points.slice() })),
      records: this.records.slice(), taskDone: this.done.has(this.lesson.id),
    } })
  }
}

export { validateSpec } from './spec/validate'
export type { LabSpec, LessonSpec, SpecIssue } from './spec/types'
