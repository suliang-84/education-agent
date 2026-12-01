import { compile, type CompiledExpr, type Env } from './expr'
import { lessonNames, paramRange } from '../spec/validate'
import type { LessonSpec, Num } from '../spec/types'

const MAX_STEPS_PER_FRAME = 2000

/** 课时仿真：RK4 固定步长 + 派生量 + 周期测量。纯计算，不依赖 DOM / three。 */
export class Simulation {
  t = 0
  params: Record<string, number> = {}
  state: Record<string, number> = {}
  derived: Record<string, number> = {}
  measured: Record<string, number> = {}
  diverged = false
  /** 事件要求「实验到此结束」：停止积分，等待重置 */
  halted = false

  private dt: number
  private keys: string[]
  private eqs: Map<string, CompiledExpr>
  private derivedExprs: { name: string; c: CompiledExpr }[]
  private events: { when: CompiledExpr; set: [string, CompiledExpr][]; halt: boolean; was: boolean }[]
  private stateInit: Record<string, CompiledExpr | number>
  private cache = new Map<string, CompiledExpr>()
  private acc = 0
  private lastCross: Record<string, number | undefined> = {}
  private prevVal: Record<string, number> = {}

  constructor(public readonly lesson: LessonSpec) {
    this.dt = lesson.dt ?? 0.002
    const allowed = lessonNames(lesson)
    this.keys = Object.keys(lesson.state)
    this.eqs = new Map(lesson.equations.map(e => [e.d, compile(e.expr, allowed)]))
    this.derivedExprs = (lesson.derived ?? []).map(d => ({ name: d.name, c: compile(d.expr, allowed) }))
    const pOnly = new Set(lesson.params.map(p => p.key))
    this.events = (lesson.events ?? []).map(e => ({ when: compile(e.when, allowed), set: Object.entries(e.set ?? {}).map(([k, v]) => [k, compile(String(v), allowed)] as [string, CompiledExpr]), halt: !!e.halt, was: false }))
    this.stateInit = Object.fromEntries(
      Object.entries(lesson.state).map(([k, v]) => [k, typeof v === 'number' ? v : compile(v, pOnly)]))
    for (const p of lesson.params) this.params[p.key] = p.default
    this.reset()
  }

  /** 编译并缓存场景 / 读数里的表达式 */
  expr(src: Num): CompiledExpr {
    let c = this.cache.get(String(src))
    if (!c) { c = compile(String(src), lessonNames(this.lesson)); this.cache.set(String(src), c) }
    return c
  }

  value(src: Num): number {
    return typeof src === 'number' ? src : this.expr(src).eval(this.env())
  }

  /** 曲线函数：自变量 x，另可引用参数 / 状态 / 派生量 / t。返回按 x 求值的函数（每次调用前先取一次环境） */
  curve(src: string): (x: number) => number {
    const key = 'fn:' + src
    let c = this.cache.get(key)
    if (!c) { c = compile(src, new Set([...lessonNames(this.lesson), 'x'])); this.cache.set(key, c) }
    const env = this.env()
    const cc = c
    return x => { env.x = x; return cc.eval(env) }
  }

  /** 把表达式绑定到若干自变量（矢量场的 px / py 等）：返回一个按顺序传入自变量值的函数 */
  bind(src: string, vars: string[]): (...v: number[]) => number {
    const key = 'bind:' + vars.join(',') + ':' + src
    let c = this.cache.get(key)
    if (!c) { c = compile(src, new Set([...lessonNames(this.lesson), ...vars])); this.cache.set(key, c) }
    const env = this.env(); const cc = c
    return (...v) => { vars.forEach((n, i) => { env[n] = v[i] }); return cc.eval(env) }
  }

  /** 参数曲线（path）的某一个分量：自变量叫 s */
  pathVar(src: string): (s: number) => number {
    const key = 'fn3:' + src
    let c = this.cache.get(key)
    if (!c) { c = compile(src, new Set([...lessonNames(this.lesson), 's'])); this.cache.set(key, c) }
    const env = this.env(); const cc = c
    return v => { env.s = v; return cc.eval(env) }
  }

  /** 假设某些参数取别的值时表达式的值（拖动器具时反推参数用；派生量会按新参数重算，不改动当前状态） */
  valueWith(src: Num, over: Record<string, number>): number {
    if (typeof src === 'number') return src
    const env: Env = { ...this.env(), ...over }
    for (const d of this.derivedExprs) env[d.name] = d.c.eval(env)
    return this.expr(src).eval(env)
  }

  env(): Env { return { ...this.params, ...this.state, ...this.derived, ...this.measured, t: this.t } }

  /** 参数最近一次被改动的时间（毫秒时间戳）：用来让「液流」只在学生正在操作时出现 */
  private touched: Record<string, number> = {}
  recentlyChanged(key: string, ms: number): boolean { return key in this.touched && Date.now() - this.touched[key] < ms }

  setParam(key: string, v: number) {
    const p = this.lesson.params.find(q => q.key === key)
    if (!p) return
    if (p.type === 'select') {
      // 下拉：吸附到最近的选项值
      const opts = (p.options ?? []).map(o => o.value)
      v = opts.reduce((best, o) => (Math.abs(o - v) < Math.abs(best - v) ? o : best), opts[0] ?? v)
    } else if (p.type === 'switch') v = v > 0 ? 1 : 0
    else { const [lo, hi] = paramRange(p); v = Math.min(hi, Math.max(lo, v)) }
    if (this.params[key] !== v) this.touched[key] = Date.now()
    this.params[key] = v
    if (p.resets) this.reset()
    else this.refreshDerived()
  }

  reset() {
    this.t = 0; this.acc = 0; this.diverged = false; this.halted = false
    this.measured = {}; this.lastCross = {}; this.prevVal = {}
    for (const k of this.keys) {
      const s = this.stateInit[k]
      this.state[k] = typeof s === 'number' ? s : s.eval(this.params)
    }
    this.refreshDerived()
    for (const m of this.lesson.measures ?? []) this.prevVal[m.of] = this.lookup(m.of)
    for (const e of this.events) e.was = e.when.eval(this.env()) > 0       // 初始就为真的不算「刚刚发生」
  }

  /** 推进 wallDt 秒（乘倍速后）。 */
  advance(wallDt: number) {
    if (this.diverged || this.halted) return
    this.acc += Math.min(wallDt, 0.1)
    let n = 0
    while (this.acc >= this.dt && n < MAX_STEPS_PER_FRAME) {
      this.step(); this.acc -= this.dt; n++
      if (this.diverged || this.halted) return
    }
    if (n === MAX_STEPS_PER_FRAME) this.acc = 0
  }

  private lookup(name: string): number {
    return name in this.state ? this.state[name] : (this.derived[name] ?? 0)
  }

  private refreshDerived() {
    const env: Env = { ...this.params, ...this.state, ...this.measured, t: this.t }
    for (const d of this.derivedExprs) { this.derived[d.name] = d.c.eval(env); env[d.name] = this.derived[d.name] }
  }

  private deriv(s: Record<string, number>, t: number): Record<string, number> {
    const env: Env = { ...this.params, ...s, t }
    for (const d of this.derivedExprs) env[d.name] = d.c.eval(env)
    const out: Record<string, number> = {}
    for (const k of this.keys) out[k] = this.eqs.get(k)?.eval(env) ?? 0
    return out
  }

  private step() {
    const h = this.dt, s0 = this.state, ks = this.keys
    const add = (s: Record<string, number>, d: Record<string, number>, f: number) =>
      Object.fromEntries(ks.map(k => [k, s[k] + d[k] * f]))
    const k1 = this.deriv(s0, this.t)
    const k2 = this.deriv(add(s0, k1, h / 2), this.t + h / 2)
    const k3 = this.deriv(add(s0, k2, h / 2), this.t + h / 2)
    const k4 = this.deriv(add(s0, k3, h), this.t + h)
    for (const k of ks) {
      const v = s0[k] + (h / 6) * (k1[k] + 2 * k2[k] + 2 * k3[k] + k4[k])
      if (!Number.isFinite(v) || Math.abs(v) > 1e6) { this.diverged = true; return }
      s0[k] = v
    }
    this.t += h
    this.refreshDerived()
    this.fireEvents()
    this.measure()
  }

  /** 事件：条件由 ≤ 0 变为 > 0 的那一步触发（上升沿）；新值按触发前的状态一起求出，再统一写入 */
  private fireEvents() {
    for (const e of this.events) {
      const now = e.when.eval(this.env()) > 0
      if (now && !e.was) {
        const env = this.env()
        const next = e.set.map(([k, c]) => [k, c.eval(env)] as [string, number])
        for (const [k, v] of next) this.state[k] = Number.isFinite(v) ? v : this.state[k]
        if (e.halt) this.halted = true
        this.refreshDerived()
        e.was = e.when.eval(this.env()) > 0
      } else e.was = now
    }
  }

  /** 周期 = 相邻两次「上升过零」的间隔（线性插值） */
  private measure() {
    for (const m of this.lesson.measures ?? []) {
      const cur = this.lookup(m.of), prev = this.prevVal[m.of]
      if (prev < 0 && cur >= 0) {
        const tc = this.t - this.dt * (cur / (cur - prev))
        const last = this.lastCross[m.of]
        if (last !== undefined) this.measured[m.name] = tc - last
        this.lastCross[m.of] = tc
      }
      this.prevVal[m.of] = cur
    }
  }
}
