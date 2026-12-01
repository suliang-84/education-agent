import { validateSpec } from './spec/validate'
import type { ChartSpec, LabSpec, LessonSpec, SpecIssue } from './spec/types'
import { Simulation } from './solver/simulation'
import { LabScene } from './scene/render'
import { judgeQuest } from './quest'

export interface ReadoutValue { label: string; text: string }
export interface ChartData { spec: ChartSpec; points: [number, number][] }
export interface RecordRow { t: number; values: Record<string, number>; /** 这条记录对应第几题、判定结果（只在有探究题的课时） */ quest?: { no: number; ok: boolean } }
export interface QuestView { ask: string; state: 'done' | 'active' | 'locked'; summary?: string; level: 'basic' | 'advanced' | 'challenge'; /** 备料说明 */ note?: string }
export interface QuestFeedback { no: number; ok: boolean; text: string; summary?: string; /** 答错时的原理提示（没单独写时用实验介绍里的原理） */ hint?: string }

export interface LabSnapshot {
  t: number
  playing: boolean
  diverged: boolean
  /** 事件要求实验到此结束（如到达终点）：等待重置 */
  halted: boolean
  /** 当前课时有声音部件 / 声音是否开着 */
  hasSound: boolean
  /** 场景里有可拖动 / 可点击的器具 */
  interactive: boolean
  soundOn: boolean
  params: Record<string, number>
  readouts: ReadoutValue[]
  charts: ChartData[]
  records: RecordRow[]
  taskDone: boolean
  /** 三道探究题（新版任务）：每题的状态、最近一次判定的反馈；没有探究题的课时为空 */
  quests: QuestView[]
  feedback: QuestFeedback | null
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
  private questNo = 0                       // 当前题（从 0 开始）；全部通过 = 题目数
  private feedback: QuestFeedback | null = null
  private listeners = new Set<(e: LabEvent) => void>()

  constructor(host: HTMLElement, private spec: LabSpec, dark = false) {
    this.scene = new LabScene(host, dark)
    const issues = validateSpec(spec)
    if (issues.length) { queueMicrotask(() => this.emit({ type: 'spec-error', issues })); return }
    this.openLesson(0)
    this.scene.onFrame = dt => this.frame(dt)
    this.scene.onParam = (k, v) => this.setParam(k, v)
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
    this.questNo = 0; this.feedback = null
    this.charts = (this.lesson.charts ?? []).map(spec => ({ spec, points: [] }))
    this.lastSample = 0
    this.scene.load(this.lesson, this.sim)
    this.playing = true
    this.pushTick(true)
  }

  /** 把所有参数恢复默认值（不重置模拟之外的状态），演示 / 备料前先回到起点 */
  resetParams() {
    for (const p of this.lesson.params) this.sim.setParam(p.key, p.default)
    this.sim.reset(); this.clearCharts()
  }

  /** 把一组参数平滑调到目标值（滑块在 ms 内渐变，开关 / 下拉立即切换），场景里的器具随之移动；返回渐变结束的 Promise */
  tweenParams(set: Record<string, number> | undefined, ms = 900): Promise<void> {
    const gen = ++this.tweenGen
    const items = Object.entries(set ?? {}).map(([k, to]) => ({ k, to, from: this.sim.params[k], prm: this.lesson.params.find(p => p.key === k) })).filter(x => x.prm)
    for (const x of items) if (x.prm!.type === 'switch' || x.prm!.type === 'select') this.setParam(x.k, x.to)
    const smooth = items.filter(x => x.prm!.type !== 'switch' && x.prm!.type !== 'select')
    if (!smooth.length) return Promise.resolve()
    return new Promise(res => {
      const start = performance.now()
      const step = (now: number) => {
        if (gen !== this.tweenGen) return res()             // 被新的渐变打断
        const k = Math.min(1, (now - start) / ms), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2
        for (const x of smooth) this.setParam(x.k, x.from + (x.to - x.from) * e)
        if (k < 1) requestAnimationFrame(step); else res()
      }
      requestAnimationFrame(step)
    })
  }
  private tweenGen = 0

  /** 演示的一步：镜头、模拟的播放状态、参数渐变（讲解由界面负责朗读） */
  applyDemoStep(s: { set?: Record<string, number>; camera?: { position: [number, number, number]; target?: [number, number, number] }; play?: boolean }): Promise<void> {
    if (s.camera) this.scene.flyTo(s.camera.position, s.camera.target)
    if (s.play !== undefined) s.play ? this.play() : this.pause()
    return this.tweenParams(s.set)
  }

  /** 开始做当前这一题：场景先复位，再按这题的备料把器材 / 初始状态摆好，学生接着动手 */
  prepareQuest(): Promise<void> {
    const q = this.lesson.quests?.[this.questNo]
    this.feedback = null
    this.resetParams()
    this.pushTick(true)
    return this.tweenParams(q?.setup?.set)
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

  /** 记录数据：把当前所有读数 + 参数追加到表格；有探究题时，同时用当前这一题的判定条件检查这条记录 */
  record() {
    const row: RecordRow = { t: this.sim.t, values: {} }
    for (const r of this.lesson.readouts) row.values[r.label] = this.sim.value(r.expr)
    for (const p of this.lesson.params) row.values[p.label] = this.sim.params[p.key]
    const qs = this.lesson.quests
    if (qs && this.questNo < qs.length) {
      const r = judgeQuest(qs[this.questNo], this.sim), ok = r.ok
      row.quest = { no: this.questNo + 1, ok }
      this.feedback = { no: this.questNo + 1, ok, text: r.text, summary: r.summary, hint: ok ? undefined : (r.hint ?? this.lesson.intro?.principle) }
      if (ok) {
        this.questNo++
        if (this.questNo === qs.length) { this.done.add(this.lesson.id); this.emit({ type: 'progress', event: 'lesson_done', lessonId: this.lesson.id }) }
      }
    }
    this.records.push(row)
    this.checkTask()
    this.pushTick(true)
  }

  clearRecords() { this.records = []; this.pushTick(true) }

  toCsv(): string {
    if (!this.records.length) return ''
    const heads = Object.keys(this.records[0].values)
    const esc = (s: string) => /^[=+\-@]/.test(s) ? `'${s}` : s // 防 CSV 公式注入
    const withQuest = this.records.some(r => r.quest)
    return [['t', ...(withQuest ? ['题目', '判定'] : []), ...heads].map(esc).join(','),
      ...this.records.map(r => [r.t, ...(withQuest ? [r.quest?.no ?? '', r.quest ? (r.quest.ok ? '通过' : '未通过') : ''] : []), ...heads.map(h => r.values[h])].join(','))].join('\n')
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
      const num = Number.isFinite(v) ? v.toFixed(r.digits ?? 2).replace(/^-(0(\.0*)?)$/, '$1') : null          // 不显示 -0.0
      return { label: r.label, text: num !== null ? `${num}${r.unit ? ' ' + r.unit : ''}` : '—' }
    }
    this.emit({ type: 'tick', snapshot: {
      t: this.sim.t, playing: this.playing, diverged: this.sim.diverged, halted: this.sim.halted, hasSound: this.scene.hasSound(), interactive: this.scene.hasInteractive(), soundOn: this.scene.soundOn,
      params: { ...this.sim.params }, readouts: this.lesson.readouts.map(fmt),
      charts: this.charts.map(c => ({ spec: c.spec, points: c.points.slice() })),
      records: this.records.slice(), taskDone: this.done.has(this.lesson.id),
      quests: (this.lesson.quests ?? []).map((q, i) => ({ level: q.level ?? (['basic', 'advanced', 'challenge'] as const)[i], note: q.setup?.note, ask: q.ask, state: i < this.questNo ? 'done' : i === this.questNo ? 'active' : 'locked', summary: i < this.questNo ? q.summary : undefined })),
      feedback: this.feedback,
    } })
  }
}

export { validateSpec } from './spec/validate'
export type { LabSpec, LessonSpec, SpecIssue } from './spec/types'
