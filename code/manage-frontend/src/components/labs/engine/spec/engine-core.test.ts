import { LIMITS } from './types'
import { describe, expect, it } from 'vitest'
import { compile } from '../solver/expr'
import { Simulation } from '../solver/simulation'
import { validateSpec } from './validate'
import { selfCheck } from '../selfcheck'
import { judgeQuest } from '../quest'
import type { LabSpec, LessonSpec } from './types'
import { springSpec as SPRING_SPEC } from './spring.fixture'
import { leverSpec } from './lever.fixture'
import { titrationSpec, precipitationSpec } from './kits.fixture'
import { projectileSpec, bounceSpec, inclineSpec } from './mechanics.fixture'

const lesson = (over: Partial<LessonSpec> = {}): LessonSpec => ({ id: 'l1', title: 't', explain: 'e', steps: [], params: [], state: {}, equations: [], scene: [], readouts: [], ...over })
const spec = (l: LessonSpec): LabSpec => ({ schema_version: '1.0', meta: { code: 'x-test', name: 't', subject: 'physics' }, lessons: [l] })
const run = (s: Simulation, sec: number) => { for (let i = 0; i < sec / 0.016; i++) s.advance(0.016) }

describe('表达式：条件与取模', () => {
  const ev = (src: string, env: Record<string, number> = {}) => compile(src, new Set(Object.keys(env))).eval(env)
  it('if / step / atan2 / mod', () => {
    expect(ev('if(x, 10, 20)', { x: 1 })).toBe(10)
    expect(ev('if(x, 10, 20)', { x: 0 })).toBe(20)
    expect(ev('if(x, 10, 20)', { x: -3 })).toBe(20)
    expect(ev('step(x)', { x: 0.1 })).toBe(1)
    expect(ev('step(x)', { x: -0.1 })).toBe(0)
    expect(ev('atan2(1, 1)')).toBeCloseTo(Math.PI / 4)
    expect(ev('mod(-1, 3)')).toBe(2)
  })
})

describe('事件（离散变化）', () => {
  // 弹性小球：从 h 高处落下，落地时速度反向并乘以恢复系数 e
  const ball = lesson({
    params: [{ key: 'e', label: '恢复系数', min: 0.2, max: 0.95, default: 0.8 }],
    state: { y: 2, v: 0 }, equations: [{ d: 'y', expr: 'v' }, { d: 'v', expr: '-9.8' }],
    events: [{ when: '-y', set: { y: 0, v: '-e * v' } }],
  })
  it('落地时反弹：速度反向，高度不穿到地面以下', () => {
    const s = new Simulation(ball); let minY = Infinity, bounces = 0, prevV = 0
    for (let i = 0; i < 400; i++) { s.advance(0.016); minY = Math.min(minY, s.state.y); if (prevV < 0 && s.state.v > 0) bounces++; prevV = s.state.v }
    expect(minY).toBeGreaterThanOrEqual(-1e-9)
    expect(bounces).toBeGreaterThanOrEqual(2)
  })
  it('恢复系数越小，反弹越矮', () => {
    const peak = (e: number) => { const s = new Simulation(ball); s.setParam('e', e); let seenBounce = false, prev = 0, top = 0
      for (let i = 0; i < 300; i++) { s.advance(0.016); if (prev < 0 && s.state.v > 0) seenBounce = true; if (seenBounce) top = Math.max(top, s.state.y); prev = s.state.v }
      return top }
    expect(peak(0.9)).toBeGreaterThan(peak(0.4))
  })
  it('halt：到达终点后实验结束，不再积分，重置后恢复', () => {
    const l = lesson({ state: { x: 0 }, equations: [{ d: 'x', expr: '1' }], events: [{ when: 'x - 1', halt: true }] })
    const s = new Simulation(l); run(s, 3)
    expect(s.halted).toBe(true); const x = s.state.x; run(s, 1); expect(s.state.x).toBe(x)
    expect(x).toBeGreaterThan(0.99); expect(x).toBeLessThan(1.05)
    s.reset(); expect(s.halted).toBe(false); expect(s.state.x).toBe(0)
  })
  it('初始就为真的条件不触发；只在由假变真的一刻触发一次', () => {
    const l = lesson({ state: { n: 0, x: 5 }, equations: [{ d: 'x', expr: '0' }], events: [{ when: 'x', set: { n: 'n + 1' } }] })
    const s = new Simulation(l); run(s, 1); expect(s.state.n).toBe(0)
  })
  it('事件的新值按触发前的状态一起求出（交换两个变量）', () => {
    const l = lesson({ state: { a: 1, b: 2, g: -1 }, equations: [{ d: 'g', expr: '1' }], events: [{ when: 'g', set: { a: 'b', b: 'a' } }] })
    const s = new Simulation(l); run(s, 2); expect([s.state.a, s.state.b]).toEqual([2, 1])
  })
})

describe('开关与下拉参数', () => {
  const l = lesson({
    params: [{ key: 'mu', label: '摩擦', type: 'switch', default: 0 }, { key: 'k', label: '档位', type: 'select', default: 2, options: [{ label: '低', value: 1 }, { label: '中', value: 2 }, { label: '高', value: 5 }] }],
    state: { v: 0 }, equations: [{ d: 'v', expr: 'k - if(mu, 1, 0)' }],
  })
  it('开关只取 0 / 1，下拉吸附到最近的选项', () => {
    const s = new Simulation(l)
    s.setParam('mu', 7); expect(s.params.mu).toBe(1)
    s.setParam('mu', -3); expect(s.params.mu).toBe(0)
    s.setParam('k', 3.6); expect(s.params.k).toBe(5)
  })
  it('校验：switch 的 default、select 的选项', () => {
    expect(validateSpec(spec(l))).toEqual([])
    const bad = structuredClone(l); bad.params[0].default = 0.5; expect(validateSpec(spec(bad)).some(i => i.message.includes('switch'))).toBe(true)
    const bad2 = structuredClone(l); bad2.params[1].default = 3; expect(validateSpec(spec(bad2)).some(i => i.path.endsWith('.default'))).toBe(true)
    const bad3 = structuredClone(l); bad3.params[1].options = [{ label: 'a', value: 1 }]; expect(validateSpec(spec(bad3)).some(i => i.path.endsWith('.options'))).toBe(true)
  })
  it('自检会把开关的 0 / 1 和下拉的每个选项都跑一遍', () => {
    const bad = structuredClone(l); bad.state = { v: 1 }; bad.equations = [{ d: 'v', expr: 'if(k - 4, 100, 0) * v' }]      // 只有选到「高」档（k = 5）才发散，默认档正常
    expect(selfCheck(spec(structuredClone(l))).ok).toBe(true)
    const r = selfCheck(spec(bad)); expect(r.ok).toBe(false); expect(r.issues[0].path).toContain('params.k')
  })
})

describe('事件与分组的校验', () => {
  it('事件只能改已声明的状态变量；至少要有 set 或 halt；个数有上限', () => {
    const l = lesson({ state: { y: 1 }, equations: [{ d: 'y', expr: '-1' }] })
    expect(validateSpec(spec({ ...l, events: [{ when: '-y', set: { zz: 0 } }] })).some(i => i.message.includes('只能修改'))).toBe(true)
    expect(validateSpec(spec({ ...l, events: [{ when: '-y' }] })).some(i => i.message.includes('set 或 halt'))).toBe(true)
    expect(validateSpec(spec({ ...l, events: Array.from({ length: 9 }, () => ({ when: '-y', halt: true })) })).some(i => i.path.endsWith('.events'))).toBe(true)
  })
  it('分组：递归校验子部件、统计总数、限制嵌套深度', () => {
    const g = (children: unknown[]) => ({ part: 'group', pos: [0, 0, 0], rot: [0, 0, 'zz'], children })
    expect(validateSpec(spec(lesson({ scene: [g([{ part: 'ball', pos: [0, 0, 0] }]) as never] }))).some(i => i.path.includes('rot'))).toBe(true)
    const deep = { part: 'group', children: [{ part: 'group', children: [{ part: 'group', children: [{ part: 'group', children: [{ part: 'ball', pos: [0, 0, 0] }] }] }] }] }
    expect(validateSpec(spec(lesson({ scene: [deep as never] }))).some(i => i.message.includes('嵌套'))).toBe(true)
    const many = { part: 'group', children: Array.from({ length: LIMITS.MAX_PARTS + 1 }, () => ({ part: 'ball', pos: [0, 0, 0] })) }
    expect(validateSpec(spec(lesson({ scene: [many as never] }))).some(i => i.message.includes('部件过多'))).toBe(true)
  })
  it('公共外观字段：visible / opacity 是表达式，colorBy 需要颜色与范围', () => {
    const ok = lesson({ params: [{ key: 'T', label: 'T', min: 0, max: 100, default: 20 }], scene: [{ part: 'ball', pos: [0, 0, 0], visible: 'T', opacity: 0.5, scale: 'T / 50', rot: [0, 0, 'T'], colorBy: { expr: 'T', from: '#0000ff', to: '#ff0000', min: 0, max: 100 } } as never] })
    expect(validateSpec(spec(ok))).toEqual([])
    const bad = structuredClone(ok); (bad.scene[0] as { colorBy: { min: number } }).colorBy.min = 200
    expect(validateSpec(spec(bad)).some(i => i.path.endsWith('.colorBy'))).toBe(true)
  })
})

import { bounceSpec, inclineSpec, projectileSpec } from './mechanics.fixture'
describe('力学示例（用到事件 / 开关 / 分组 / 拖尾）', () => {
  const sim = (s: LabSpec, over: Record<string, number> = {}) => { const m = new Simulation(s.lessons[0]); for (const [k, v] of Object.entries(over)) m.setParam(k, v); return m }
  it('弹跳小球：最终静止并结束，反弹次数合理，第一次反弹高度 ≈ e²h', () => {
    const m = sim(bounceSpec, { e: 0.75 }); let top = 0, prev = 0, seen = false
    for (let i = 0; i < 2000 && !m.halted; i++) { m.advance(0.016); if (prev < 0 && m.state.v > 0) seen = true; if (seen && m.state.n === 1) top = Math.max(top, m.state.y); prev = m.state.v }
    expect(m.halted).toBe(true); expect(m.state.n).toBeGreaterThan(3)
    expect(top).toBeCloseTo(0.75 * 0.75 * 3, 1)
  })
  it('斜面：无摩擦 a = g·sinθ；开摩擦后更小；滑到底端结束', () => {
    const free = sim(inclineSpec, { th: 30, fr: 0 }), rough = sim(inclineSpec, { th: 30, fr: 1, mu: 0.2 })
    expect(free.derived.a).toBeCloseTo(9.8 * Math.sin(Math.PI / 6), 6)
    expect(rough.derived.a).toBeCloseTo(9.8 * (0.5 - 0.2 * Math.cos(Math.PI / 6)), 6)
    run(free, 6); expect(free.halted).toBe(true); expect(free.state.s).toBeGreaterThan(3.5)
    const flat = sim(inclineSpec, { th: 10, fr: 1, mu: 0.5 }); expect(flat.derived.a).toBe(0)       // 摩擦大于下滑分力：不动，不会倒着滑
    run(flat, 3); expect(flat.state.v).toBe(0)
  })
  it('抛体：落地时的水平位移 ≈ 理论射程，45° 射程最远', () => {
    const range = (ang: number) => { const m = sim(projectileSpec, { v0: 9, ang }); for (let i = 0; i < 1000 && !m.halted; i++) m.advance(0.016); return m.state.x }
    expect(range(45)).toBeCloseTo((9 * 9) / 9.8, 1)
    expect(range(45)).toBeGreaterThan(range(30)); expect(range(30)).toBeCloseTo(range(60), 1)
  })
})

import { circuitSpec, heatingSpec, titrationSpec } from './kits.fixture'
describe('套件示例（电路 / 滴定 / 加热）', () => {
  const sim = (s: LabSpec, over: Record<string, number> = {}) => { const m = new Simulation(s.lessons[0]); for (const [k, v] of Object.entries(over)) m.setParam(k, v); return m }
  it('串联电路：开关断开电流为 0；闭合后 I = U/(R+10)，两部分电压之和 = 电源电压', () => {
    expect(sim(circuitSpec, { sw: 0 }).derived.I).toBe(0)
    const m = sim(circuitSpec, { sw: 1, U: 9, R: 20 })
    expect(m.derived.I).toBeCloseTo(0.3, 9)
    expect(m.derived.UR + m.derived.UL).toBeCloseTo(9, 9)
    expect(m.derived.P).toBeCloseTo(0.9, 9)
  })
  it('滴定：起点 pH = 1，终点 pH = 7，过量后碱性，终点附近最陡', () => {
    const ph = (V: number) => sim(titrationSpec, { V }).derived.pH
    expect(ph(0)).toBeCloseTo(1, 2); expect(ph(20)).toBeCloseTo(7, 5); expect(ph(25)).toBeCloseTo(14 + Math.log10((5 * 0.1) / 45), 4)
    expect(ph(19.9)).toBeLessThan(5.5); expect(ph(20.1)).toBeGreaterThan(8.5)
    expect(ph(30) > ph(21) && ph(21) > ph(20) && ph(19) > ph(10) && ph(10) > ph(0)).toBe(true)
  })
  it('加热水：升温后在 100 ℃ 停住，火焰越大升得越快', () => {
    const at = (fl: number, sec: number) => { const m = sim(heatingSpec, { fl }); run(m, sec); return m }
    expect(at(0.6, 200).state.T).toBeGreaterThan(99.5); expect(at(0.6, 200).state.T).toBeLessThanOrEqual(100.01)
    expect(at(1, 20).state.T).toBeGreaterThan(at(0.4, 20).state.T)
    expect(at(0.6, 200).derived.boil).toBe(1); expect(at(0.6, 1).derived.boil).toBe(0)
  })
  it('套件部件的写法被校验', () => {
    const mk = (part: Record<string, unknown>) => { const s = structuredClone(circuitSpec); s.lessons[0].scene.push(part as never); return validateSpec(s) }
    expect(mk({ part: 'vessel', kind: 'teapot', pos: [0, 0, 0], level: 0.5 }).some(i => i.path.endsWith('.kind'))).toBe(true)
    expect(mk({ part: 'meter', pos: [0, 0, 0], value: 'I', min: 5, max: 1, label: 'A' }).some(i => i.message.includes('min < max'))).toBe(true)
    expect(mk({ part: 'vessel', kind: 'beaker', pos: [0, 0, 0], level: 'zz' }).length).toBeGreaterThan(0)
    expect(mk({ part: 'flow', points: [[0, 0, 0]], speed: 1 }).some(i => i.path.endsWith('.points'))).toBe(true)
  })
})

import { efieldSpec, gasSpec, soundSpec } from './field.fixture'
import { LAB_SPECS } from '../../registry'
describe('粒子与场 / 声音示例', () => {
  const sim = (s: LabSpec, over: Record<string, number> = {}) => { const m = new Simulation(s.lessons[0]); for (const [k, v] of Object.entries(over)) m.setParam(k, v); return m }
  it('分子热运动：平均速率与 √T 成正比', () => {
    expect(sim(gasSpec, { T: 400 }).derived.vm / sim(gasSpec, { T: 100 }).derived.vm).toBeCloseTo(2, 9)
  })
  it('电场：单个正电荷的场沿径向向外；加负电荷后两电荷中点场向右、且不含 NaN', () => {
    const f = (dip: number, px: number, py: number) => { const m = sim(efieldSpec, { dip, q: 1 }); const e = (efieldSpec.lessons[0].scene[0] as { fx: string; fy: string }); return [m.bind(e.fx, ['px', 'py'])(px, py), m.bind(e.fy, ['px', 'py'])(px, py)] }
    const [ex, ey] = f(0, 0, 2); expect(ex).toBeGreaterThan(0); expect(ey).toBeGreaterThan(0)       // 在正电荷（-1.5, 0）右上方：向右上
    const [mx, my] = f(1, 0, 0); expect(mx).toBeGreaterThan(0); expect(Math.abs(my)).toBeLessThan(1e-9)
    expect(f(1, -1.5, 0).every(Number.isFinite)).toBe(true)                                          // 正好在电荷上也有限（软化项）
  })
  it('声音与波形：振幅决定波形高度，频率决定周期；vectorfield / tone 的写法被校验', () => {
    const m = sim(soundSpec, { f: 500, A: 1 }); const c = m.curve('2.2 * A * sin(2 * PI * f * x / 1000)')
    expect(c(0.5)).toBeCloseTo(2.2, 6); expect(c(0)).toBeCloseTo(0, 9); expect(c(1)).toBeCloseTo(0, 6)      // 周期 2 ms，0.5 ms 处是波峰
    const mk = (s: LabSpec, part: Record<string, unknown>) => { const t = structuredClone(s); t.lessons[0].scene.push(part as never); return validateSpec(t) }
    expect(mk(soundSpec, { part: 'tone', frequency: 'f', volume: 'A', wave: 'noise' }).some(i => i.path.endsWith('.wave'))).toBe(true)
    expect(mk(efieldSpec, { part: 'vectorfield', pos: [0, 0, 0], size: [4, 4], nx: 20, ny: 20, fx: '1', fy: '1' }).some(i => i.message.includes('nx × ny'))).toBe(true)
    expect(mk(gasSpec, { part: 'particles', pos: [0, 0, 0], size: [1, 1, 1], count: 999, speed: 1 }).some(i => i.path.endsWith('.count'))).toBe(true)
    const withPx = structuredClone(efieldSpec); withPx.lessons[0].params.push({ key: 'px', label: 'px', min: 0, max: 1, default: 0 }); expect(validateSpec(withPx).some(i => i.message.includes('px'))).toBe(true)
  })
})

describe('字段名不能和通用外观字段撞名', () => {
  it('部件专有字段不得叫 rot / scale / visible / opacity / colorBy（它们由所有部件共用）', () => {
    // 回归：矢量场的箭头长度系数曾经叫 scale，被当成整体缩放，网格被放大 / 缩小
    const efield = efieldSpec.lessons[0].scene[0] as unknown as Record<string, unknown>
    expect(efield.scale).toBeUndefined(); expect(efield.gain).toBeGreaterThan(0)
    for (const s of LAB_SPECS) for (const l of s.lessons) for (const part of l.scene) {
      const p = part as unknown as Record<string, unknown>
      if (p.scale !== undefined) expect(['number', 'string']).toContain(typeof p.scale)   // 通用缩放：数字或表达式，不是别的含义
    }
  })
})

import { judgeQuest } from '../quest'
import { reflectionSpec as reflectionQuestSpec } from './reflection.fixture'
import { circuitSpec as circuitQuestSpec } from './kits.fixture'
describe('探究题（三题版）', () => {
  const sim = (s: LabSpec, over: Record<string, number> = {}) => { const m = new Simulation(s.lessons[0]); for (const [k, v] of Object.entries(over)) m.setParam(k, v); return m }
  it('光的反射：每题只有调到对应状态才通过，差距会说明方向和大小', () => {
    const qs = reflectionQuestSpec.lessons[0].quests!
    expect(qs).toHaveLength(3)
    expect(judgeQuest(qs[0], sim(reflectionQuestSpec, { i: 30 })).ok).toBe(true)
    expect(judgeQuest(qs[0], sim(reflectionQuestSpec, { i: 35 })).ok).toBe(false)
    expect(judgeQuest(qs[1], sim(reflectionQuestSpec, { i: 50 })).ok).toBe(true)
    expect(judgeQuest(qs[2], sim(reflectionQuestSpec, { i: 60 })).ok).toBe(true)
    expect(judgeQuest(qs[2], sim(reflectionQuestSpec, { i: 50 })).ok).toBe(false)
    const miss = judgeQuest(qs[0], sim(reflectionQuestSpec, { i: 40 }))
    expect(miss.text).toContain('入射角是 40°'); expect(miss.text).toContain('目标约 30°'); expect(miss.text).toContain('大了 10°')
    expect(judgeQuest(qs[0], sim(reflectionQuestSpec, { i: 20 })).text).toContain('小了 10°')
    expect(judgeQuest(qs[0], sim(reflectionQuestSpec, { i: 30 })).summary).toContain('反射角也是 30°')      // 答对才给小结
    expect(miss.summary).toBeUndefined()
  })
  it('串联电路：开关断开不算通过；第三题要同时满足三个条件', () => {
    const qs = circuitQuestSpec.lessons[0].quests!
    expect(judgeQuest(qs[0], sim(circuitQuestSpec, { sw: 1, U: 6, R: 10 })).ok).toBe(true)         // I = 6/20 = 0.3
    expect(judgeQuest(qs[0], sim(circuitQuestSpec, { sw: 0, U: 6, R: 10 })).ok).toBe(false)        // 开关断开，电流 0
    expect(judgeQuest(qs[1], sim(circuitQuestSpec, { sw: 1, U: 6, R: 10 })).ok).toBe(true)         // UL = 6·10/20 = 3
    expect(judgeQuest(qs[2], sim(circuitQuestSpec, { sw: 1, U: 12, R: 2 })).ok).toBe(true)
    for (const bad of [{ U: 12, R: 10 }, { U: 6, R: 2 }, { sw: 0, U: 12, R: 2 }]) expect(judgeQuest(qs[2], sim(circuitQuestSpec, { sw: 1, ...bad })).ok).toBe(false)
  })
  it('校验：必须正好三题；不能和 task 并存；判定表达式要合法；自检会拦下「做不出来」和「太容易」', () => {
    const base = (): LabSpec => structuredClone(reflectionQuestSpec)
    const two = base(); two.lessons[0].quests!.pop(); expect(validateSpec(two).some(i => i.message.includes('正好 3 道'))).toBe(true)
    const both = base(); both.lessons[0].task = { goal: 'g', summary: 's', done_when: { records_at_least: 3 } }; expect(validateSpec(both).some(i => i.message.includes('二选一'))).toBe(true)
    const bad = base(); bad.lessons[0].quests![0].check = 'zz - 1'; expect(validateSpec(bad).some(i => i.path.endsWith('quests[0].check'))).toBe(true)
    const noAsk = base(); noAsk.lessons[0].quests![1].ask = ' '; expect(validateSpec(noAsk).some(i => i.path.endsWith('.ask'))).toBe(true)
    const impossible = base(); impossible.lessons[0].quests![0].check = '-1'            // 永远不通过
    const r1 = selfCheck(impossible); expect(r1.ok).toBe(false); expect(r1.issues.some(i => i.message.includes('做不出来'))).toBe(true)
    const trivial = base(); trivial.lessons[0].quests![0].check = '1'                    // 永远通过
    const r2 = selfCheck(trivial); expect(r2.ok).toBe(false); expect(r2.issues.some(i => i.message.includes('太容易'))).toBe(true)
    const narrow = base(); narrow.lessons[0].quests![0].check = '0.1 - abs(i - 33)'      // 滑块步长 5，永远凑不出 33
    expect(selfCheck(narrow).issues.some(i => i.message.includes('做不出来'))).toBe(true)
  })
  it('三题版示例本身通过自检（每题都做得出来）', () => {
    expect(selfCheck(reflectionQuestSpec)).toEqual({ ok: true, issues: [] })
    expect(selfCheck(circuitQuestSpec)).toEqual({ ok: true, issues: [] })
  })
})

describe('拖动 / 点击声明', () => {
  const base = () => structuredClone(SPRING_SPEC) as any // eslint-disable-line @typescript-eslint/no-explicit-any
  it('valueWith 按假设的参数重算，不改当前状态', () => {
    const sim = new Simulation(base().lessons[0])
    const before = sim.params.A
    expect(sim.valueWith('A * 2', { A: 0.3 })).toBeCloseTo(0.6)
    expect(sim.params.A).toBe(before)
  })
  it('拖动绑定不存在的参数 / 非滑块参数 / 位置不随参数变化都会被拒绝', () => {
    const s = base(); s.lessons[0].scene.find((p: any) => p.part === 'ball').drag = { param: 'nope', axis: 'x', at: 'A' }
    expect(validateSpec(s).some(i => i.message.includes('不是本课时的参数'))).toBe(true)
    const t = base(); t.lessons[0].scene.find((p: any) => p.part === 'ball').drag = { param: 'A', axis: 'x', at: '1' }
    expect(selfCheck(t).issues.some(i => i.message.includes('拖动没有效果'))).toBe(true)
    const u = base(); u.lessons[0].scene.find((p: any) => p.part === 'ball').tap = { param: 'A', step: -1 }
    expect(validateSpec(u).some(i => i.message.includes('step 须是正数'))).toBe(true)
    u.lessons[0].scene.find((p: any) => p.part === 'ball').tap = { param: 'nope' }
    expect(validateSpec(u).some(i => i.message.includes('不是本课时的参数'))).toBe(true)
  })
  it('杠杆钩码拖动：绑定的参数必须出现在力臂表达式里', () => {
    const s = structuredClone(leverSpec) as any // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(validateSpec(s)).toEqual([])
    s.lessons[0].scene[1].left.drag = 'm1'
    expect(validateSpec(s).some(i => i.message.includes('含参数'))).toBe(true)
    s.lessons[0].scene[1].left.drag = 'zz'
    expect(validateSpec(s).some(i => i.message.includes('不是本课时的参数'))).toBe(true)
  })
  it('material 只能用在实体部件上，且必须是预设之一', () => {
    const s = structuredClone(SPRING_SPEC) as any // eslint-disable-line @typescript-eslint/no-explicit-any
    const ball = s.lessons[0].scene.find((p: any) => p.part === 'ball')
    ball.material = 'glass'
    expect(validateSpec(s)).toEqual([])
    ball.material = 'gold'
    expect(validateSpec(s).some(i => i.message.includes('material 只能是'))).toBe(true)
    ball.material = 'metal'; s.lessons[0].scene.find((p: any) => p.part === 'spring').material = 'metal'
    expect(validateSpec(s).some(i => i.message.includes('不支持 material'))).toBe(true)
  })
  it('新材质（大理石 / 水泥 / 瓷砖 / 草地 / 沙 / 纸）可用；bevel 只给 box，范围 0～0.5', () => {
    const s = structuredClone(SPRING_SPEC) as any // eslint-disable-line @typescript-eslint/no-explicit-any
    const ball = s.lessons[0].scene.find((p: any) => p.part === 'ball')
    for (const m of ['marble', 'concrete', 'tile', 'grass', 'sand', 'paper']) { ball.material = m; expect(validateSpec(s)).toEqual([]) }
    ball.material = 'plastic'
    ball.bevel = 0.1
    expect(validateSpec(s).some(i => i.message.includes('bevel（圆角）只有 box'))).toBe(true)
    delete ball.bevel
    s.lessons[0].scene.push({ part: 'box', pos: [0, 0, 0], size: [1, 1, 1], bevel: 0.08, material: 'tile' })
    expect(validateSpec(s)).toEqual([])
    s.lessons[0].scene.at(-1).bevel = 0.9
    expect(validateSpec(s).some(i => i.message.includes('0～0.5'))).toBe(true)
  })
  it('滴定 pH 与教材数值一致（20 mL 0.1 mol/L HCl + 0.1 mol/L NaOH）', () => {
    const l = titrationSpec.lessons[0]
    const at = (V: number) => { const sim = new Simulation(l); sim.setParam('V', V); return sim.derived.pH }
    expect(at(0)).toBeCloseTo(1, 2)
    expect(at(10)).toBeCloseTo(1.477, 2)
    expect(at(19.98)).toBeCloseTo(4.3, 1)
    expect(at(20)).toBeCloseTo(7, 3)
    expect(at(20.02)).toBeCloseTo(9.7, 1)
    expect(at(30)).toBeCloseTo(12.301, 2)
  })
  it('指示剂：酚酞 8.2 以下无色、10 以上红，其余指示剂规格校验', () => {
    const s = structuredClone(titrationSpec) as any // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(validateSpec(s)).toEqual([])
    const fl = s.lessons[0].scene.find((p: any) => p.kind === 'flask')
    fl.liquidBy = { expr: 'pH', indicator: 'phenolphthalein2' }
    expect(validateSpec(s).some(i => i.message.includes('indicator 只能是'))).toBe(true)
    fl.liquidBy = { expr: 'pH', stops: [[1, '#ff0000'], [1, '#00ff00']] }
    expect(validateSpec(s).some(i => i.message.includes('严格递增'))).toBe(true)
    fl.liquidBy = { expr: 'pH', stops: [[1, '#ff0000'], [7, '#00ff00']] }; fl.liquid = 'cuso4'
    expect(validateSpec(s)).toEqual([])
    fl.liquid = 'gold'
    expect(validateSpec(s).some(i => i.message.includes('常见溶液名'))).toBe(true)
  })
  it('力学实验的数值结果与理论值吻合（射程 / 反弹高度 / 斜面末速度）', () => {
    const run = (l: LessonSpec, p: Record<string, number>, until?: (s: Simulation) => boolean) => {
      const s = new Simulation(l); for (const k in p) s.setParam(k, p[k]); s.reset()
      for (let i = 0; i < 700 && !s.halted && !(until && until(s)); i++) s.advance(0.016)
      return s
    }
    for (const [v0, ang] of [[9, 45], [12, 30], [4, 75], [12, 15]]) {
      const s = run(projectileSpec.lessons[0], { v0, ang })
      expect(Math.abs(s.state.x - (v0 * v0 * Math.sin((2 * ang * Math.PI) / 180)) / 9.8)).toBeLessThan(0.002)
    }
    for (const [e, h] of [[0.75, 3], [0.5, 4], [0.95, 1]]) {
      let peak = 0
      run(bounceSpec.lessons[0], { e, h }, s => { if (s.state.n >= 1) peak = Math.max(peak, s.state.y); return s.state.n >= 2 })
      expect(Math.abs(peak - e * e * h)).toBeLessThan(0.001 * h)
    }
    const inc = run(inclineSpec.lessons[0], { th: 30, fr: 0 })
    expect(inc.state.s).toBeCloseTo(3.6, 6)
    expect(inc.state.v).toBeCloseTo(Math.sqrt(2 * 4.9 * 3.6), 2)
  })
  it('硫酸铜 + 氢氧化钠：按化学计量数反应，恰好在 10 mL 完全沉淀', () => {
    const l = precipitationSpec.lessons[0]
    const at = (V: number) => { const sim = new Simulation(l); sim.setParam('V', V); return sim.derived }
    expect(at(5).cu).toBeCloseTo(50, 6)
    expect(at(10).cu).toBeCloseTo(0, 6)
    expect(at(10).m).toBeCloseTo(97.56, 2)
    expect(at(15).m).toBeCloseTo(97.56, 2)          // 过量后沉淀量不再增加
    const s = structuredClone(precipitationSpec) as any // eslint-disable-line @typescript-eslint/no-explicit-any
    s.lessons[0].scene.find((p: any) => p.part === 'stream').of = 'zz'
    expect(validateSpec(s).some(i => i.message.includes('不是本课时的参数'))).toBe(true)
    delete s.lessons[0].scene.find((p: any) => p.part === 'stream').flow; delete s.lessons[0].scene.find((p: any) => p.part === 'stream').of
    expect(validateSpec(s).some(i => i.message.includes('of（参数名）或 flow'))).toBe(true)
  })
  it('实验介绍 / 演示脚本 / 题目难度与备料的规格校验', () => {
    const s = structuredClone(SPRING_SPEC) as any // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(selfCheck(s).issues).toEqual([])
    const l = s.lessons[0]
    l.demo[1].set = { zz: 1 }
    expect(validateSpec(s).some(i => i.message.includes('不是本课时的参数'))).toBe(true)
    l.demo[1].set = { m: 99 }
    expect(validateSpec(s).some(i => i.message.includes('超出范围'))).toBe(true)
    l.demo[1].set = undefined; l.demo[0].say = '字'.repeat(200)
    expect(validateSpec(s).some(i => i.message.includes('讲解词过长'))).toBe(true)
    l.demo[0].say = '正常'; l.quests[1].level = 'basic'
    expect(validateSpec(s).some(i => i.message.includes('level 必须是 advanced'))).toBe(true)
    l.quests[1].level = 'advanced'; l.quests[0].setup = { set: { m: 0.5, k: 20 } }    // 备料后题目已经做对了
    expect(selfCheck(s).issues.some(i => i.message.includes('备料后这道题已经满足'))).toBe(true)
    l.intro = { purpose: '' }
    expect(validateSpec(s).some(i => i.message.includes('实验目的必填'))).toBe(true)
  })
  it('答错时反馈里带原理提示，答对时不带', () => {
    const l = SPRING_SPEC.lessons[0]
    const sim = new Simulation(l)
    sim.setParam('m', 1.2); sim.setParam('k', 35)
    const bad = judgeQuest(l.quests![0], sim)
    expect(bad.ok).toBe(false)
    expect(bad.text).toContain('目标约')
    expect(bad.hint).toContain('T = 2π√(m/k)')
    sim.setParam('m', 0.5); sim.setParam('k', 20)
    expect(judgeQuest(l.quests![0], sim).ok).toBe(true)
  })
})
