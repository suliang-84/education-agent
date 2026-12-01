import { EXPR_KEYS, paramEdges, paramRange, validateSpec } from './spec/validate'
import { compile } from './solver/expr'
import { lessonNames } from './spec/validate'
import { Simulation } from './solver/simulation'
import { judgeQuest } from './quest'
import type { LabSpec, LessonSpec, Num, ParamSpec, PartSpec, SpecIssue } from './spec/types'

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
  const sed = part.sediment as { amount?: unknown } | undefined
  if (sed) push(sed.amount, `${path}.sediment.amount`)
  const tb = part.turbid as { expr?: unknown } | undefined
  if (tb) push(tb.expr, `${path}.turbid.expr`)
  const tp = part.tap as { when?: unknown } | undefined
  if (tp?.when !== undefined) push(tp.when, `${path}.tap.when`)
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

/** 一个参数在网格上取哪些值：滑块按 step 取（最多 121 个，超出均匀抽样），没有 step 取 9 个；开关取 0 / 1；下拉取每个选项 */
function gridValues(q: ParamSpec): number[] {
  if (q.type === 'switch') return [0, 1]
  if (q.type === 'select') return (q.options ?? []).map(o => o.value)
  const lo = q.min ?? 0, hi = q.max ?? 0
  if (q.step && q.step > 0) {
    const n = Math.floor((hi - lo) / q.step + 1e-9) + 1, all = Array.from({ length: n }, (_, i) => lo + i * q.step!)
    return all.length <= 121 ? all : Array.from({ length: 121 }, (_, i) => all[Math.round((i * (all.length - 1)) / 120)])   // 尽量取滑块的真实位置，抽样会漏掉恰好的点
  }
  return Array.from({ length: 9 }, (_, i) => lo + ((hi - lo) * i) / 8)
}

/** 探究题检查：判定条件和反馈表达式必须是有限数；并在参数网格上验证「每道题能做出来、又不是随便什么状态都通过」。
 *  参数组合太多、无法穷举时，只做「不会处处都通过」的检查，不下「做不出来」的结论。 */
function checkQuests(l: LessonSpec, p: string, issues: SpecIssue[]) {
  const qs = l.quests; if (!qs?.length) return
  const base = new Simulation(l)
  qs.forEach((q, i) => {
    if (!Number.isFinite(base.value(q.check))) issues.push({ path: `${p}.quests[${i}].check`, message: '判定条件为 NaN 或无穷' })
    if (q.measure && !Number.isFinite(base.value(q.measure.expr))) issues.push({ path: `${p}.quests[${i}].measure`, message: '反馈表达式为 NaN 或无穷' })
    if (q.measure?.target !== undefined && !Number.isFinite(base.value(q.measure.target))) issues.push({ path: `${p}.quests[${i}].measure.target`, message: '目标值为 NaN 或无穷' })
  })
  // 备料之后，这道题不能「一开始就已经做对了」，否则学生什么都不用做
  qs.forEach((q, i) => {
    if (!q.setup?.set) return
    const sim = new Simulation(l)
    for (const [k, v] of Object.entries(q.setup.set)) sim.setParam(k, v)
    sim.reset()
    if (judgeQuest(q, sim).ok) issues.push({ path: `${p}.quests[${i}].setup`, message: '备料后这道题已经满足了判定条件（学生不用动手就能通过），请把初始状态调得离答案远一些' })
  })
  // 静态题：判定条件只用到参数和「只由参数算出的派生量」，调参数就能满足，可以在参数网格上直接判定；
  // 动态题：用到状态 / 时间 / 测量值，学生要等运动到某个时刻，或先后调整参数，固定参数的模拟看不出能不能做到
  const paramOnly = new Set(l.params.map(q => q.key))
  for (const d of l.derived ?? []) { try { if (compile(d.expr, lessonNames(l)).names.every(n => paramOnly.has(n))) paramOnly.add(d.name) } catch { /* 表达式问题已在校验里报告 */ } }
  const isStatic = (src: string) => { try { return compile(src, lessonNames(l)).names.every(n => paramOnly.has(n)) } catch { return false } }
  const staticQ = qs.map(q => isStatic(q.check))
  const dynamic = l.equations.length > 0 && staticQ.some(v => !v)
  const grids = l.params.map(gridValues), total = grids.reduce((n, g) => n * Math.max(1, g.length), 1)
  const limit = dynamic ? 40 : 3000
  const exhaustive = total <= limit
  // 要试的参数组合：能穷举就全部；否则按固定步长从全部组合里均匀抽 limit 个
  const picks: number[][] = []
  const stride = exhaustive ? 1 : Math.max(1, Math.floor(total / limit))
  for (let n = 0; n < total && picks.length < limit; n += stride) {
    let r = n; picks.push(grids.map(g => { const v = g[r % g.length]; r = Math.floor(r / g.length); return v }))
  }
  const pass = qs.map(() => 0); let samples = 0
  const sim = new Simulation(l)
  for (const combo of picks) {
    sim.reset(); l.params.forEach((q, k) => { sim.params[q.key] = combo[k] }); sim.reset()
    const look = () => { samples++; qs.forEach((q, i) => { if (sim.value(q.check) > 0) pass[i]++ }) }
    look()
    if (dynamic) for (let k = 0; k < 10 && !sim.halted && !sim.diverged; k++) { for (let m = 0; m < 10; m++) sim.advance(0.016); look() }   // 每个组合跑约 1.6 秒，每 0.16 秒查一次
  }
  qs.forEach((_q, i) => {
    const path = `${p}.quests[${i}]`
    if (samples >= 3 && pass[i] === samples) issues.push({ path, message: '这道题太容易：任何参数状态都能通过，没有判定意义' })
    else if (exhaustive && staticQ[i] && pass[i] === 0) issues.push({ path, message: `这道题做不出来：在所有参数取值（共 ${picks.length} 种组合）下都不满足判定条件，请检查 check 表达式或目标值` })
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
      if (part.drag) {
        for (const d of ([] as { param: string; axis: string; at?: Num }[]).concat(part.drag as never)) {
          const prm = l.params.find(q => q.key === d.param)
          const at = d.at ?? (part.pos as Num[] | undefined)?.['xyz'.indexOf(d.axis)]
          if (!prm || at === undefined) continue
          const [lo, hi] = paramRange(prm)
          const a = sim.valueWith(at, { [d.param]: lo }), b = sim.valueWith(at, { [d.param]: hi })
          if (!Number.isFinite(a) || !Number.isFinite(b) || Math.abs(a - b) < 1e-6) issues.push({ path: `${path}.drag`, message: `拖动没有效果：${d.axis} 方向的位置不随参数「${d.param}」变化（请把 at 写成该参数的函数）` })
        }
      }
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

    checkQuests(l, p, issues)

    // 参数边界：slider 的两端、switch 的 0 / 1、select 的每个选项，各跑一遍
    for (const q of l.params) for (const edge of paramEdges(q)) {
      const s2 = new Simulation(l); s2.setParam(q.key, edge)
      for (let k = 0; k < 100 && !s2.diverged; k++) s2.advance(0.016)
      if (s2.diverged) issues.push({ path: `${p}.params.${q.key}`, message: `参数取 ${edge} 时模拟发散` })
    }
  })
  return { ok: issues.length === 0, issues }
}
