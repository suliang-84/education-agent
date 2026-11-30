import { EXPR_KEYS, paramEdges, validateSpec } from './spec/validate'
import { Simulation } from './solver/simulation'
import type { LabSpec, Num, PartSpec, SpecIssue } from './spec/types'

export interface SelfCheckResult { ok: boolean; issues: SpecIssue[] }

type AnyPart = Record<string, unknown> & { part: string }

/** 收集一个部件里所有「数值 / 表达式」字段（含 3 维坐标、折线点列、杠杆两侧、分组子部件），带路径 */
function collect(part: AnyPart, path: string, out: { path: string; src: Num }[]) {
  const push = (v: unknown, pth: string) => { if (typeof v === 'number' || typeof v === 'string') out.push({ path: pth, src: v }) }
  for (const k of [...EXPR_KEYS, 'from', 'to'] as string[]) {
    const v = part[k]
    if (v === undefined || k === 'points') continue
    if (Array.isArray(v)) v.forEach((c, i) => push(c, `${path}.${k}[${i}]`))
    else if (!(part.part === 'curve' && (k === 'from' || k === 'to'))) push(v, `${path}.${k}`)
  }
  if (part.part === 'vessel' && part.liquidBy && typeof (part.liquidBy as { expr?: unknown }).expr === 'string') push((part.liquidBy as { expr: string }).expr, `${path}.liquidBy.expr`)
  if (Array.isArray(part.points)) (part.points as unknown[][]).forEach((pt, j) => pt.forEach((c, i) => push(c, `${path}.points[${j}][${i}]`)))
  for (const side of ['left', 'right']) {
    const o = part[side] as { dist?: Num; mass?: Num } | undefined
    if (o && typeof o === 'object') { push(o.dist, `${path}.${side}.dist`); push(o.mass, `${path}.${side}.mass`) }
  }
  if (part.colorBy && typeof (part.colorBy as { expr?: unknown }).expr === 'string') push((part.colorBy as { expr: string }).expr, `${path}.colorBy.expr`)
  if (part.part === 'group') (part.children as AnyPart[]).forEach((c, j) => collect(c, `${path}.children[${j}]`, out))
}
function walkParts(parts: PartSpec[], path: string, fn: (p: AnyPart, path: string) => void) {
  parts.forEach((p, j) => {
    const a = p as unknown as AnyPart
    fn(a, `${path}[${j}]`)
    if (a.part === 'group') walkParts(a.children as PartSpec[], `${path}[${j}].children`, fn)
  })
}

/** 框架自检（不需要 DOM）：规格校验 + 每课时离线跑 seconds 秒，查发散与读数 / 场景表达式 NaN。画面空白检查由 LabEngine.hasContent() 负责。 */
export function selfCheck(spec: LabSpec, seconds = 5): SelfCheckResult {
  const issues = validateSpec(spec)
  if (issues.length) return { ok: false, issues }
  spec.lessons.forEach((l, i) => {
    const sim = new Simulation(l)
    for (let k = 0; k < seconds / 0.016 && !sim.diverged; k++) sim.advance(0.016)
    const p = `lessons[${i}]`
    if (sim.diverged) issues.push({ path: p, message: '模拟发散（数值超出范围）' })
    l.readouts.forEach((r, j) => { if (!Number.isFinite(sim.value(r.expr))) issues.push({ path: `${p}.readouts[${j}]`, message: '读数为 NaN 或无穷' }) })
    l.events?.forEach((e, j) => { if (!Number.isFinite(sim.value(e.when))) issues.push({ path: `${p}.events[${j}].when`, message: '事件条件为 NaN 或无穷' }) })

    // 场景里的所有表达式（含分组内）：模拟若干秒后必须是有限数
    walkParts(l.scene, `${p}.scene`, (part, path) => {
      const found: { path: string; src: Num }[] = []
      collect(part, path, found)
      for (const f of found) if (!Number.isFinite(sim.value(f.src))) issues.push({ path: f.path.startsWith(path) ? path : f.path, message: `表达式 ${f.src} 结果非有限数` })
      if (part.part === 'curve') {
        const fn = sim.curve(part.fn as string); const a = part.from as number, b = part.to as number; let ok = 0
        for (let n = 0; n <= 100; n++) if (Number.isFinite(fn(a + ((b - a) * n) / 100))) ok++
        if (ok < 50) issues.push({ path, message: '曲线在区间内大部分点无定义' })
      }
      if (part.part === 'vectorfield') {
        const f = [sim.bind(part.fx as string, ['px', 'py']), sim.bind(part.fy as string, ['px', 'py'])]
        let bad = 0; for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) if (!f.every(g => Number.isFinite(g(a, b)))) bad++
        if (bad) issues.push({ path, message: '矢量场的表达式在部分位置结果非有限数' })
      }
      if (part.part === 'path') {
        const fns = (part.fn as string[]).map(e => sim.pathVar(e)); const a = part.from as number, b = part.to as number; let ok = 0
        for (let n = 0; n <= 100; n++) if (fns.every(f => Number.isFinite(f(a + ((b - a) * n) / 100)))) ok++
        if (ok < 50) issues.push({ path, message: '参数曲线在区间内大部分点无定义' })
      }
    })

    // 参数边界：slider 的两端、switch 的 0 / 1、select 的每个选项，各跑一遍
    for (const q of l.params) for (const edge of paramEdges(q)) {
      const s2 = new Simulation(l); s2.setParam(q.key, edge)
      for (let k = 0; k < 100 && !s2.diverged; k++) s2.advance(0.016)
      if (s2.diverged) issues.push({ path: `${p}.params.${q.key}`, message: `参数取 ${edge} 时模拟发散` })
    }
  })
  return { ok: issues.length === 0, issues }
}
