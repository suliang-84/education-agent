import { validateSpec } from './spec/validate'
import { Simulation } from './solver/simulation'
import type { LabSpec, SpecIssue } from './spec/types'

export interface SelfCheckResult { ok: boolean; issues: SpecIssue[] }

/** 框架自检（不需要 DOM）：规格校验 + 每课时离线跑 seconds 秒，查发散与读数 / 图表 NaN。画面空白检查由 LabEngine.hasContent() 负责。 */
export function selfCheck(spec: LabSpec, seconds = 5): SelfCheckResult {
  const issues = validateSpec(spec)
  if (issues.length) return { ok: false, issues }
  spec.lessons.forEach((l, i) => {
    const sim = new Simulation(l)
    for (let k = 0; k < seconds / 0.016 && !sim.diverged; k++) sim.advance(0.016)
    const p = `lessons[${i}]`
    if (sim.diverged) issues.push({ path: p, message: '模拟发散（数值超出范围）' })
    l.readouts.forEach((r, j) => { if (!Number.isFinite(sim.value(r.expr))) issues.push({ path: `${p}.readouts[${j}]`, message: '读数为 NaN 或无穷' }) })
    l.scene.forEach((s, j) => {
      if (s.part === 'lever') {
        for (const [k, e] of [['angle', s.angle], ['left.dist', s.left.dist], ['left.mass', s.left.mass], ['right.dist', s.right.dist], ['right.mass', s.right.mass]] as const)
          if (!Number.isFinite(sim.value(e))) issues.push({ path: `${p}.scene[${j}].${k}`, message: '结果非有限数' })
        return
      }
      for (const v of Object.values(s)) if (Array.isArray(v)) v.forEach(c => {
        if (typeof c === 'string' && !Number.isFinite(sim.value(c))) issues.push({ path: `${p}.scene[${j}]`, message: `表达式 ${c} 结果非有限数` })
      })
    })
    l.scene.forEach((s, j) => {
      if (s.part !== 'curve') return
      const f = sim.curve(s.fn); let ok = 0
      for (let n = 0; n <= 100; n++) if (Number.isFinite(f(s.from + ((s.to - s.from) * n) / 100))) ok++
      if (ok < 50) issues.push({ path: `${p}.scene[${j}]`, message: '曲线在区间内大部分点无定义' })
    })
    // 参数边界：最大 / 最小值各跑一遍
    for (const q of l.params) for (const edge of [q.min, q.max]) {
      const s2 = new Simulation(l); s2.setParam(q.key, edge)
      for (let k = 0; k < 100 && !s2.diverged; k++) s2.advance(0.016)
      if (s2.diverged) issues.push({ path: `${p}.params.${q.key}`, message: `参数取 ${edge} 时模拟发散` })
    }
  })
  return { ok: issues.length === 0, issues }
}
