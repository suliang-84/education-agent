import { compile, type CompiledExpr, type Env } from './expr'
import { lessonNames } from '../spec/validate'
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

  private dt: number
  private keys: string[]
  private eqs: Map<string, CompiledExpr>
  private derivedExprs: { name: string; c: CompiledExpr }[]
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

  env(): Env { return { ...this.params, ...this.state, ...this.derived, ...this.measured, t: this.t } }

  setParam(key: string, v: number) {
    const p = this.lesson.params.find(q => q.key === key)
    if (!p) return
    this.params[key] = Math.min(p.max, Math.max(p.min, v))
    if (p.resets) this.reset()
    else this.refreshDerived()
  }

  reset() {
    this.t = 0; this.acc = 0; this.diverged = false
    this.measured = {}; this.lastCross = {}; this.prevVal = {}
    for (const k of this.keys) {
      const s = this.stateInit[k]
      this.state[k] = typeof s === 'number' ? s : s.eval(this.params)
    }
    this.refreshDerived()
    for (const m of this.lesson.measures ?? []) this.prevVal[m.of] = this.lookup(m.of)
  }

  /** 推进 wallDt 秒（乘倍速后）。 */
  advance(wallDt: number) {
    if (this.diverged) return
    this.acc += Math.min(wallDt, 0.1)
    let n = 0
    while (this.acc >= this.dt && n < MAX_STEPS_PER_FRAME) {
      this.step(); this.acc -= this.dt; n++
      if (this.diverged) return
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
    this.measure()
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
