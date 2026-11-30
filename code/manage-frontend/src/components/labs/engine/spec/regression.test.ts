import { describe, expect, it } from 'vitest'
import { LAB_SPECS } from '../../registry'
import { selfCheck } from '../selfcheck'
import { Simulation } from '../solver/simulation'
import { leverSpec } from './lever.fixture'
import { functionSpec } from './function.fixture'

describe('回归样例：全部内置实验自检通过', () => {
  for (const s of LAB_SPECS) it(s.meta.name, () => expect(selfCheck(s)).toEqual({ ok: true, issues: [] }))
})

describe('杠杆', () => {
  const run = (o: Record<string, number>, sec = 5) => {
    const sim = new Simulation(leverSpec.lessons[0])
    for (const [k, v] of Object.entries(o)) sim.setParam(k, v)
    for (let i = 0; i < sec / 0.016; i++) sim.advance(0.016)
    return sim
  }
  it('m1·d1 = m2·d2 时保持水平', () => {
    expect(Math.abs(run({ m1: 1.5, d1: 1, m2: 1, d2: 1.5 }).state.th)).toBeLessThan(1e-6)
  })
  it('右侧力矩大 → 右端下沉并停在限位（+0.3 rad）', () => {
    expect(run({ m2: 2 }).state.th).toBeGreaterThan(0.28)
    expect(run({ m2: 2 }).state.th).toBeLessThan(0.32)
  })
  it('左侧力矩大 → 左端下沉', () => {
    expect(run({ m1: 3, d1: 1.8 }).state.th).toBeLessThan(-0.28)
  })
})

describe('函数图像', () => {
  it('曲线按参数求值：顶点 (h,k) 处最小', () => {
    const sim = new Simulation(functionSpec.lessons[0])
    sim.setParam('h', 2); sim.setParam('k', -1)
    const f = sim.curve('(x - h)^2 + k')
    expect(f(2)).toBeCloseTo(-1)
    expect(f(3)).toBeCloseTo(0)
  })
  it('含 curve 的课时声明名为 x 的状态会被拒绝', async () => {
    const { validateSpec } = await import('./validate')
    const bad = structuredClone(functionSpec)
    bad.lessons[0].state = { x: 0 }
    expect(validateSpec(bad).some(i => i.message.includes('自变量'))).toBe(true)
  })
})

import { reflectionSpec } from './reflection.fixture'
import { validateSpec } from './validate'
describe('光的反射（line 部件）', () => {
  it('反射角由几何端点算出，恒等于入射角', () => {
    for (const i of [0, 15, 40, 80]) {
      const sim = new Simulation(reflectionSpec.lessons[0]); sim.setParam('i', i)
      expect(sim.value('ra')).toBeCloseTo(i, 9)
      expect(sim.value('ra - i')).toBeCloseTo(0, 9)
    }
  })
  it('line 部件的写法被校验：粗细范围、布尔值、端点维度与表达式', () => {
    const mk = (part: Record<string, unknown>) => { const s = structuredClone(reflectionSpec); s.lessons[0].scene.push(part as never); return validateSpec(s) }
    expect(mk({ part: 'line', from: [0, 0, 0], to: [1, 1, 0], width: 0.05, arrow: true, dashed: true })).toEqual([])
    expect(mk({ part: 'line', from: [0, 0, 0], to: [1, 1, 0], width: 0.5 }).some(i => i.path.endsWith('.width'))).toBe(true)
    expect(mk({ part: 'line', from: [0, 0, 0], to: [1, 1, 0], arrow: 'yes' }).some(i => i.path.endsWith('.arrow'))).toBe(true)
    expect(mk({ part: 'line', from: [0, 0], to: [1, 1, 0] }).some(i => i.message.includes('3 维'))).toBe(true)
    expect(mk({ part: 'line', from: [0, 0, 0], to: ['zz', 1, 0] }).length).toBeGreaterThan(0)
  })
})
