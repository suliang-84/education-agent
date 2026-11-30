import { describe, expect, it } from 'vitest'
import { validateSpec } from './validate'
import { springSpec } from './spring.fixture'
import { Simulation } from '../solver/simulation'

describe('validateSpec', () => {
  it('弹簧振子规格通过校验', () => {
    expect(validateSpec(springSpec)).toEqual([])
  })
  it('拒绝未声明名字、非法主版本、危险名字', () => {
    const bad = structuredClone(springSpec)
    bad.schema_version = '2.0'
    bad.lessons[0].equations[1].expr = '-zz * x'
    bad.lessons[0].params[0].key = 'constructor'
    const msgs = validateSpec(bad).map(i => i.path)
    expect(msgs).toContain('schema_version')
    expect(msgs).toContain('lessons[0].equations[1].expr')
    expect(msgs).toContain('lessons[0].params[0].key')
  })
  it('拒绝 eval 式表达式', () => {
    const bad = structuredClone(springSpec)
    bad.lessons[0].readouts[0].expr = 'constructor.constructor("x")()'
    expect(validateSpec(bad).length).toBeGreaterThan(0)
  })
})

describe('Simulation', () => {
  it('RK4 测得周期与理论周期误差 < 1%', () => {
    const sim = new Simulation(springSpec.lessons[0])
    for (let i = 0; i < 600; i++) sim.advance(0.016)
    const T = 2 * Math.PI * Math.sqrt(0.5 / 20)
    expect(sim.measured.Tm).toBeDefined()
    expect(Math.abs(sim.measured.Tm - T) / T).toBeLessThan(0.01)
    expect(sim.diverged).toBe(false)
  })
  it('能量守恒：10 秒内总能量漂移 < 0.1%', () => {
    const sim = new Simulation(springSpec.lessons[0])
    const E = () => 0.5 * 20 * sim.state.x ** 2 + 0.5 * 0.5 * sim.state.v ** 2
    const E0 = E()
    for (let i = 0; i < 625; i++) sim.advance(0.016)
    expect(Math.abs(E() - E0) / E0).toBeLessThan(1e-3)
  })
  it('改初始位移会重置，改质量不重置', () => {
    const sim = new Simulation(springSpec.lessons[0])
    for (let i = 0; i < 50; i++) sim.advance(0.016)
    sim.setParam('m', 1)
    expect(sim.t).toBeGreaterThan(0)
    sim.setParam('A', 0.6)
    expect(sim.t).toBe(0)
    expect(sim.state.x).toBeCloseTo(0.6)
  })
  it('发散时标记 diverged 而不是死循环', () => {
    const l = structuredClone(springSpec.lessons[0])
    l.equations[1].expr = 'x * x * 1000000'
    const sim = new Simulation(l)
    for (let i = 0; i < 100 && !sim.diverged; i++) sim.advance(0.05)
    expect(sim.diverged).toBe(true)
  })
})

import { selfCheck } from '../selfcheck'
describe('selfCheck', () => {
  it('弹簧振子自检通过（含参数边界）', () => {
    expect(selfCheck(springSpec)).toEqual({ ok: true, issues: [] })
  })
  it('除零规格被拦下', () => {
    const bad = structuredClone(springSpec)
    bad.lessons[0].readouts[0].expr = '1 / 0'
    expect(selfCheck(bad).ok).toBe(false)
  })
})
