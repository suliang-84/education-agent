import { INDICATORS, SOLUTIONS, isHex, solutionColor } from './indicators'
import { compile, ExprError, NAME_RE, RESERVED_NAMES } from '../solver/expr'
import { LIMITS, SUPPORTED_SCHEMA_MAJOR, type LabSpec, type LessonSpec, type Num, type ParamSpec, type SpecIssue } from './types'

const SUBJECTS = ['math', 'physics', 'chemistry']
const PARTS = ['ball', 'box', 'cylinder', 'cone', 'torus', 'plane', 'grid', 'axes', 'curve', 'path', 'arc', 'line', 'polyline', 'group', 'lever', 'spring', 'arrow', 'label',
  'battery', 'resistor', 'bulb', 'switch', 'meter', 'flow', 'vessel', 'lamp', 'bubbles', 'stand', 'particles', 'vectorfield', 'tone', 'dropper', 'stream']
const VESSELS = ['beaker', 'tube', 'flask', 'cylinder', 'burette', 'bottle']
const COLOR_RE = /^#[0-9a-fA-F]{6}$/

/** 课时内可用的名字：参数、状态变量、派生量、测量值（t 为内置） */
export function lessonNames(l: LessonSpec): Set<string> {
  const s = new Set<string>(['t'])
  l.params?.forEach(p => s.add(p.key))
  Object.keys(l.state ?? {}).forEach(k => s.add(k))
  l.derived?.forEach(d => s.add(d.name))
  l.measures?.forEach(m => s.add(m.name))
  return s
}

/** 参数的有效取值范围：slider 用 min / max，switch 是 0～1，select 取选项的最小 / 最大值 */
export function paramRange(p: ParamSpec): [number, number] {
  if (p.type === 'switch') return [0, 1]
  if (p.type === 'select') { const v = (p.options ?? []).map(o => o.value); return v.length ? [Math.min(...v), Math.max(...v)] : [0, 0] }
  return [p.min ?? 0, p.max ?? 0]
}
/** 自检要覆盖的参数边界值：slider 的两端，switch 的 0 / 1，select 的每个选项 */
export function paramEdges(p: ParamSpec): number[] {
  if (p.type === 'switch') return [0, 1]
  if (p.type === 'select') return (p.options ?? []).map(o => o.value)
  return [p.min ?? 0, p.max ?? 0]
}

/** 部件里哪些字段是「数值或表达式」（含数组）：校验和自检都按它遍历 */
export const EXPR_KEYS = ['pos', 'from', 'to', 'vec', 'center', 'rot', 'size', 'points', 'radius', 'height', 'scale', 'visible', 'opacity', 'angle', 'value', 'level', 'brightness', 'closed', 'speed', 'flame', 'rate', 'frequency', 'volume', 'flow'] as const

/** 校验规格，返回问题列表（空数组 = 通过）。只做结构与表达式静态检查，数值发散由自检负责。 */
export function validateSpec(raw: unknown): SpecIssue[] {
  const issues: SpecIssue[] = []
  const add = (path: string, message: string) => issues.push({ path, message })

  if (!raw || typeof raw !== 'object') return [{ path: '', message: '规格必须是对象' }]
  try {
    if (JSON.stringify(raw).length > LIMITS.MAX_SPEC_BYTES) add('', '规格过大')
  } catch { return [{ path: '', message: '规格无法序列化' }] }
  const spec = raw as LabSpec

  const major = Number(String(spec.schema_version ?? '').split('.')[0])
  if (!Number.isInteger(major)) add('schema_version', '缺少 schema_version')
  else if (major !== SUPPORTED_SCHEMA_MAJOR) add('schema_version', `不支持的主版本 ${major}`)

  if (!spec.meta?.code || !spec.meta?.name) add('meta', '缺少 code 或 name')
  if (spec.meta && !SUBJECTS.includes(spec.meta.subject)) add('meta.subject', '学科必须是 math / physics / chemistry')

  if (!Array.isArray(spec.lessons) || spec.lessons.length === 0) { add('lessons', '至少一个课时'); return issues }
  if (spec.lessons.length > LIMITS.MAX_LESSONS) add('lessons', `课时不能超过 ${LIMITS.MAX_LESSONS}`)

  const ids = new Set<string>()
  spec.lessons.forEach((l, i) => validateLesson(l, `lessons[${i}]`, ids, add))
  return issues
}

function validateLesson(l: LessonSpec, p: string, ids: Set<string>, add: (path: string, m: string) => void) {
  if (!l.id || ids.has(l.id)) add(`${p}.id`, '课时 id 缺失或重复')
  ids.add(l.id)
  for (const k of ['title', 'explain'] as const) {
    if (typeof l[k] !== 'string' || !l[k]) add(`${p}.${k}`, '必填文本')
    else if (l[k].length > LIMITS.MAX_TEXT_LEN) add(`${p}.${k}`, '文本过长')
  }
  if ((l.steps?.length ?? 0) > LIMITS.MAX_STEPS) add(`${p}.steps`, '步骤过多')

  const params = l.params ?? []
  if (params.length > LIMITS.MAX_PARAMS) add(`${p}.params`, '参数过多')
  if (Object.keys(l.state ?? {}).length > LIMITS.MAX_STATE) add(`${p}.state`, '状态变量过多')
  if ((l.derived?.length ?? 0) > LIMITS.MAX_DERIVED) add(`${p}.derived`, '派生量过多')
  if ((l.readouts?.length ?? 0) > LIMITS.MAX_READOUTS) add(`${p}.readouts`, '读数过多')
  if ((l.charts?.length ?? 0) > LIMITS.MAX_CHARTS) add(`${p}.charts`, '图表过多')
  if ((l.events?.length ?? 0) > LIMITS.MAX_EVENTS) add(`${p}.events`, `事件不能超过 ${LIMITS.MAX_EVENTS} 个`)
  const total = countParts(l.scene ?? [])
  if (total > LIMITS.MAX_PARTS) add(`${p}.scene`, `部件过多（含分组内共 ${total} 个，上限 ${LIMITS.MAX_PARTS}）`)

  // 名字合法且不重复
  const seen = new Set<string>()
  const declare = (n: string, path: string) => {
    if (!NAME_RE.test(n) || RESERVED_NAMES.has(n)) add(path, `名字非法或为保留字：${n}`)
    else if (seen.has(n)) add(path, `名字重复：${n}`)
    seen.add(n)
  }
  params.forEach((q, i) => {
    const pp = `${p}.params[${i}]`
    declare(q.key, `${pp}.key`)
    const type = q.type ?? 'slider'
    if (!['slider', 'switch', 'select'].includes(type)) return add(`${pp}.type`, 'type 只能是 slider / switch / select')
    if (type === 'slider') {
      if (typeof q.min !== 'number' || typeof q.max !== 'number' || !(q.min < q.max) || q.default < q.min || q.default > q.max) add(pp, 'slider 需要 min < max，且 default 在范围内')
    } else if (type === 'switch') {
      if (q.default !== 0 && q.default !== 1) add(pp, 'switch 的 default 只能是 0 或 1')
    } else {
      const opts = q.options
      if (!Array.isArray(opts) || opts.length < 2 || opts.length > 8 || opts.some(o => typeof o?.label !== 'string' || !Number.isFinite(o?.value))) add(`${pp}.options`, 'select 需要 2～8 个 {label, value} 选项')
      else if (!opts.some(o => o.value === q.default)) add(`${pp}.default`, 'default 必须是某个选项的 value')
    }
  })
  Object.keys(l.state ?? {}).forEach(k => declare(k, `${p}.state.${k}`))
  l.derived?.forEach((d, i) => declare(d.name, `${p}.derived[${i}].name`))
  l.measures?.forEach((m, i) => declare(m.name, `${p}.measures[${i}].name`))

  const allowed = lessonNames(l)
  const check = (src: Num | undefined, path: string, extra?: ReadonlySet<string>) => {
    if (typeof src === 'number') { if (!Number.isFinite(src)) add(path, '数值非法'); return }
    if (typeof src !== 'string') { add(path, '缺少表达式'); return }
    if (src.length > LIMITS.MAX_EXPR_LEN) { add(path, '表达式过长'); return }
    try { compile(src, extra ?? allowed) } catch (e) { add(path, e instanceof ExprError ? e.message : '表达式错误') }
  }

  // 状态初值只能引用参数
  const paramOnly = new Set(params.map(q => q.key))
  for (const [k, v] of Object.entries(l.state ?? {})) check(v, `${p}.state.${k}`, paramOnly)

  const stateKeys = new Set(Object.keys(l.state ?? {}))
  const dTargets = new Set<string>()
  l.equations?.forEach((e, i) => {
    if (!stateKeys.has(e.d)) add(`${p}.equations[${i}].d`, `未声明的状态变量：${e.d}`)
    if (dTargets.has(e.d)) add(`${p}.equations[${i}].d`, `重复的微分方程：${e.d}`)
    dTargets.add(e.d)
    check(e.expr, `${p}.equations[${i}].expr`)
  })
  l.derived?.forEach((d, i) => check(d.expr, `${p}.derived[${i}].expr`))
  l.measures?.forEach((m, i) => { if (!stateKeys.has(m.of) && !allowed.has(m.of)) add(`${p}.measures[${i}].of`, `未声明：${m.of}`) })
  l.events?.forEach((e, i) => {
    const ep = `${p}.events[${i}]`
    check(e.when, `${ep}.when`)
    for (const [k, v] of Object.entries(e.set ?? {})) {
      if (!stateKeys.has(k)) add(`${ep}.set.${k}`, `只能修改已声明的状态变量：${k}`)
      check(v, `${ep}.set.${k}`)
    }
    if (!e.halt && !Object.keys(e.set ?? {}).length) add(ep, '事件至少要有 set 或 halt')
  })
  l.readouts?.forEach((r, i) => check(r.expr, `${p}.readouts[${i}].expr`))
  l.charts?.forEach((c, i) => {
    if (c.x !== 't') check(c.x, `${p}.charts[${i}].x`)
    check(c.y, `${p}.charts[${i}].y`)
  })

  const usesVar = (parts: unknown[], key: 'curve' | 'path'): boolean => parts.some(x => { const q = x as { part?: string; children?: unknown[] }; return q.part === key || (q.part === 'group' && usesVar(q.children ?? [], key)) })
  if (usesVar(l.scene ?? [], 'curve') && allowed.has('x')) add(`${p}.scene`, '含 curve 的课时不能声明名为 x 的参数 / 状态 / 派生量（x 是曲线自变量）')
  const usesPart = (parts: unknown[], name: string): boolean => parts.some(x => { const q = x as { part?: string; children?: unknown[] }; return q.part === name || (q.part === 'group' && usesPart(q.children ?? [], name)) })
  if (usesPart(l.scene ?? [], 'vectorfield') && (allowed.has('px') || allowed.has('py'))) add(`${p}.scene`, '含 vectorfield 的课时不能声明名为 px / py 的名字（它们是格子中心坐标）')
  if (usesVar(l.scene ?? [], 'path') && allowed.has('s')) add(`${p}.scene`, '含 path 的课时不能声明名为 s 的参数 / 状态 / 派生量（s 是参数曲线的自变量）')
  l.scene?.forEach((s, i) => validatePart(s as unknown as Record<string, unknown> & { part: string }, `${p}.scene[${i}]`, allowed, add, 0, l.params))

  /** 校验一组「参数 = 值」：参数必须存在，值在范围内（switch 0/1，select 取选项值） */
  function checkSet(set: unknown, path: string) {
    if (set === undefined) return
    if (typeof set !== 'object' || set === null || Array.isArray(set)) return add(path, '须是 {参数名: 数值}')
    for (const [k, v] of Object.entries(set)) {
      const prm = l.params?.find(q => q.key === k)
      if (!prm) { add(`${path}.${k}`, `「${k}」不是本课时的参数`); continue }
      if (typeof v !== 'number' || !Number.isFinite(v)) { add(`${path}.${k}`, '值须是数字'); continue }
      if (prm.type === 'switch') { if (v !== 0 && v !== 1) add(`${path}.${k}`, '开关只能是 0 或 1') }
      else if (prm.type === 'select') { if (!(prm.options ?? []).some(o => o.value === v)) add(`${path}.${k}`, '不是该下拉的选项值') }
      else { const [lo, hi] = paramRange(prm); if (v < lo - 1e-9 || v > hi + 1e-9) add(`${path}.${k}`, `超出范围 ${lo}～${hi}`) }
    }
  }
  if (l.intro !== undefined) {
    if (typeof l.intro?.purpose !== 'string' || !l.intro.purpose.trim()) add(`${p}.intro.purpose`, '实验目的必填')
    for (const k of ['purpose', 'principle'] as const) if (typeof l.intro?.[k] === 'string' && (l.intro[k] as string).length > LIMITS.MAX_TEXT_LEN) add(`${p}.intro.${k}`, '文字过长')
    if (l.intro?.materials !== undefined && !(Array.isArray(l.intro.materials) && l.intro.materials.length <= LIMITS.MAX_MATERIALS && l.intro.materials.every(m => typeof m === 'string' && m.length > 0 && m.length <= 40))) add(`${p}.intro.materials`, `器材最多 ${LIMITS.MAX_MATERIALS} 项，每项 1～40 字`)
  }
  if (l.demo !== undefined) {
    if (!Array.isArray(l.demo) || l.demo.length < 1 || l.demo.length > LIMITS.MAX_DEMO) add(`${p}.demo`, `演示需要 1～${LIMITS.MAX_DEMO} 步`)
    else l.demo.forEach((d, i) => {
      const dp = `${p}.demo[${i}]`
      if (typeof d?.say !== 'string' || !d.say.trim()) add(`${dp}.say`, '讲解词必填')
      else if (d.say.length > LIMITS.MAX_SAY_LEN) add(`${dp}.say`, `讲解词过长（上限 ${LIMITS.MAX_SAY_LEN} 字，一步只讲一件事）`)
      checkSet(d?.set, `${dp}.set`)
      if (d?.wait !== undefined && !(Number.isFinite(d.wait) && d.wait >= 0 && d.wait <= 10)) add(`${dp}.wait`, 'wait 须在 0～10 秒')
      const c = d?.camera
      if (c !== undefined && !(Array.isArray(c.position) && c.position.length === 3 && c.position.every(Number.isFinite) && (c.target === undefined || (Array.isArray(c.target) && c.target.length === 3 && c.target.every(Number.isFinite))))) add(`${dp}.camera`, 'camera 需要 position: [x,y,z]（可选 target）')
    })
  }

  if (l.quests !== undefined) {
    if (l.task) add(`${p}.quests`, 'quests（三道探究题）和 task（记录满 N 次）只能二选一')
    if (!Array.isArray(l.quests) || l.quests.length !== LIMITS.QUESTS) add(`${p}.quests`, `必须正好 ${LIMITS.QUESTS} 道探究题`)
    else l.quests.forEach((q, i) => {
      const qp = `${p}.quests[${i}]`
      if (typeof q?.ask !== 'string' || !q.ask.trim()) add(`${qp}.ask`, '题目文字必填')
      else if (q.ask.length > LIMITS.MAX_TEXT_LEN) add(`${qp}.ask`, '题目过长')
      if (typeof q?.hint === 'string' && q.hint.length > LIMITS.MAX_TEXT_LEN) add(`${qp}.hint`, '原理提示过长')
      if (typeof q?.summary === 'string' && q.summary.length > LIMITS.MAX_TEXT_LEN) add(`${qp}.summary`, '小结过长')
      check(q?.check, `${qp}.check`)
      if (q?.level !== undefined && q.level !== (['basic', 'advanced', 'challenge'] as const)[i]) add(`${qp}.level`, `第 ${i + 1} 题的 level 必须是 ${(['basic', 'advanced', 'challenge'] as const)[i]}（基础 → 进阶 → 挑战）`)
      if (q?.setup !== undefined) checkSet(q.setup?.set, `${qp}.setup.set`)
      if (typeof q?.setup?.note === 'string' && q.setup.note.length > LIMITS.MAX_TEXT_LEN) add(`${qp}.setup.note`, '备料说明过长')
      if (q?.measure !== undefined) {
        if (typeof q.measure.label !== 'string' || !q.measure.label) add(`${qp}.measure.label`, 'measure 需要 label')
        check(q.measure.expr, `${qp}.measure.expr`)
        if (q.measure.target !== undefined) check(q.measure.target, `${qp}.measure.target`)
      }
    })
  }
  if (l.task) {
    const n = l.task.done_when?.records_at_least
    if (!Number.isInteger(n) || n < 1 || n > LIMITS.MAX_RECORDS_REQUIRED) add(`${p}.task.done_when`, 'records_at_least 须为 1～20 的整数')
    if (!l.task.goal || !l.task.summary) add(`${p}.task`, '任务须带 goal 与 summary')
  }
}

function countParts(parts: unknown[]): number {
  return parts.reduce<number>((n, x) => n + 1 + (((x as { part?: string }).part === 'group' && Array.isArray((x as { children?: unknown[] }).children)) ? countParts((x as { children: unknown[] }).children) : 0), 0)
}

type Add = (path: string, m: string) => void
function validatePart(s: Record<string, unknown> & { part: string }, sp: string, allowed: Set<string>, add: Add, depth: number, lessonParams?: ParamSpec[]) {
  if (!PARTS.includes(s.part)) { add(sp, `未知部件：${s.part}`); return }
  const check = (src: unknown, path: string, extra?: ReadonlySet<string>) => {
    if (typeof src === 'number') { if (!Number.isFinite(src)) add(path, '数值非法'); return }
    if (typeof src !== 'string') { add(path, '缺少表达式'); return }
    if (src.length > LIMITS.MAX_EXPR_LEN) { add(path, '表达式过长'); return }
    try { compile(src, extra ?? allowed) } catch (e) { add(path, e instanceof ExprError ? e.message : '表达式错误') }
  }
  // 通用：所有「数值 / 表达式」字段（含 3 维坐标数组、折线点列）
  const vec3 = (v: unknown, path: string) => {
    if (!Array.isArray(v) || v.length !== 3) return add(path, '必须是 3 维')
    v.forEach((c, j) => check(c, `${path}[${j}]`))
  }
  const vecKeys = ['pos', 'vec', 'center', 'rot', ...(['line', 'spring', 'arrow', 'switch', 'stream'].includes(s.part) ? ['from', 'to'] : []), ...(s.part === 'box' ? ['size'] : [])]
  for (const k of vecKeys) if (s[k] !== undefined) vec3(s[k], `${sp}.${k}`)
  const scalarKeys = ['radius', 'height', 'scale', 'visible', 'opacity', 'angle', 'value', 'level', 'brightness', 'closed', 'speed', 'flame', 'rate', 'frequency', 'volume', 'flow', ...(s.part === 'arc' ? ['from', 'to'] : [])]
  for (const k of scalarKeys) if (s[k] !== undefined) check(s[k], `${sp}.${k}`)
  if (s.part === 'polyline' || s.part === 'flow') {
    if (!Array.isArray(s.points) || s.points.length < 2 || s.points.length > 32) add(`${sp}.points`, '折线需要 2～32 个点')
    else s.points.forEach((pt, j) => vec3(pt, `${sp}.points[${j}]`))
  }
  if (s.part === 'plane' && s.size !== undefined && !(Array.isArray(s.size) && s.size.length === 2 && s.size.every(Number.isFinite))) add(`${sp}.size`, 'plane 的 size 须是 [宽, 深]')
  for (const k of ['color']) if (s[k] !== undefined && !(typeof s[k] === 'string' && COLOR_RE.test(s[k] as string))) add(`${sp}.${k}`, '颜色须是 #rrggbb')
  const NOT_PICKABLE = ['label', 'grid', 'axes', 'curve', 'path', 'arc', 'plane', 'particles', 'vectorfield', 'tone', 'stream']
  const NOT_DRAGGABLE = [...NOT_PICKABLE, 'line', 'polyline', 'spring', 'arrow', 'lever', 'flow', 'bubbles', 'stand', 'lamp']
  if (s.material !== undefined) {
    if (!['ball', 'box', 'cylinder', 'cone', 'torus', 'plane'].includes(s.part)) add(`${sp}.material`, `${s.part} 不支持 material（仅 ball / box / cylinder / cone / torus / plane）`)
    else if (!['plastic', 'metal', 'brushed', 'wood', 'glass', 'rubber', 'ceramic', 'water', 'matte', 'marble', 'concrete', 'tile', 'grass', 'sand', 'paper'].includes(s.material as string)) add(`${sp}.material`, 'material 只能是 plastic / metal / brushed / wood / glass / rubber / ceramic / water / matte / marble / concrete / tile / grass / sand / paper')
  }
  if (s.bevel !== undefined) {
    if (s.part !== 'box') add(`${sp}.bevel`, 'bevel（圆角）只有 box 支持')
    else if (!(typeof s.bevel === 'number' && s.bevel >= 0 && s.bevel <= 0.5)) add(`${sp}.bevel`, 'bevel 须是 0～0.5 的数字')
  }
  if (s.drag !== undefined) {
    const ds = Array.isArray(s.drag) ? s.drag : [s.drag]
    if (NOT_DRAGGABLE.includes(s.part)) add(`${sp}.drag`, `${s.part} 不能拖动（可拖：ball / box / cylinder / cone / torus / group / vessel 等有「位置」的实体）`)
    else if (ds.length < 1 || ds.length > 2) add(`${sp}.drag`, 'drag 需要 1～2 个方向')
    else ds.forEach((d: { param?: string; axis?: string; at?: unknown }, j) => {
      const dp = `${sp}.drag[${j}]`
      const prm = lessonParams?.find(q => q.key === d?.param)
      if (!prm) add(dp, `drag.param「${d?.param}」不是本课时的参数`)
      else if (prm.type === 'switch' || prm.type === 'select') add(dp, '拖动只能绑定滑块参数')
      if (!['x', 'y', 'z'].includes(d?.axis ?? '')) add(dp, 'axis 须是 x / y / z')
      if (d?.at !== undefined) check(d.at, `${dp}.at`)
      else if (!Array.isArray(s.pos)) add(dp, '没有 pos 时必须写 at（部件位置随参数变化的表达式）')
    })
  }
  if (s.tap !== undefined) {
    const t = s.tap as { param?: string }
    const prm = lessonParams?.find(q => q.key === t?.param)
    if (NOT_PICKABLE.includes(s.part)) add(`${sp}.tap`, `${s.part} 不能点击`)
    else if (!prm) add(`${sp}.tap`, `tap.param「${t?.param}」不是本课时的参数`)
    else {
      if (t && (t as { step?: unknown }).step !== undefined && !(Number.isFinite((t as { step: number }).step) && (t as { step: number }).step > 0)) add(`${sp}.tap.step`, 'step 须是正数')
      if (t && (t as { when?: unknown }).when !== undefined) check((t as { when: unknown }).when, `${sp}.tap.when`)
    }
  }
  if (s.colorBy !== undefined) {
    const c = s.colorBy as { expr?: string; from?: string; to?: string; min?: number; max?: number }
    check(c?.expr, `${sp}.colorBy.expr`)
    if (!(c && COLOR_RE.test(c.from ?? '') && COLOR_RE.test(c.to ?? '') && Number.isFinite(c.min) && Number.isFinite(c.max) && (c.min as number) < (c.max as number))) add(`${sp}.colorBy`, 'colorBy 需要 expr、from / to 两个 #rrggbb 颜色，以及 min < max')
  }

  switch (s.part) {
    case 'label':
      if (typeof s.text === 'string' && s.text.length > LIMITS.MAX_TEXT_LEN) add(`${sp}.text`, '文本过长')
      break
    case 'curve':
      if (!(Number.isFinite(s.from) && Number.isFinite(s.to) && (s.from as number) < (s.to as number))) add(sp, 'from 须小于 to')
      check(s.fn, `${sp}.fn`, new Set([...allowed, 'x']))
      break
    case 'path': {
      if (!(Number.isFinite(s.from) && Number.isFinite(s.to) && (s.from as number) < (s.to as number))) add(sp, 'from 须小于 to')
      if (!Array.isArray(s.fn) || s.fn.length !== 3) add(`${sp}.fn`, 'fn 必须是 [x表达式, y表达式, z表达式]')
      else s.fn.forEach((e, j) => check(e, `${sp}.fn[${j}]`, new Set([...allowed, 's'])))
      break
    }
    case 'line':
      if (s.width !== undefined && !(typeof s.width === 'number' && s.width >= 0.005 && s.width <= 0.2)) add(`${sp}.width`, 'width 须在 0.005～0.2 之间')
      for (const k of ['dashed', 'arrow'] as const) if (s[k] !== undefined && typeof s[k] !== 'boolean') add(`${sp}.${k}`, `${k} 必须是 true / false`)
      break
    case 'polyline': case 'flow':
      if (s.width !== undefined && !(typeof s.width === 'number' && s.width >= 0.005 && s.width <= 0.2)) add(`${sp}.width`, 'width 须在 0.005～0.2 之间')
      break
    case 'dropper':
      if (s.liquid !== undefined && !solutionColor(s.liquid)) add(`${sp}.liquid`, '液体颜色须是 #rrggbb 或常见溶液名')
      break
    case 'stream':
      if (s.liquid !== undefined && !solutionColor(s.liquid)) add(`${sp}.liquid`, '液体颜色须是 #rrggbb 或常见溶液名')
      if (s.of === undefined && s.flow === undefined) add(sp, 'stream 需要 of（参数名）或 flow（表达式）')
      if (s.of !== undefined && !lessonParams?.some(q => q.key === s.of)) add(`${sp}.of`, `of「${String(s.of)}」不是本课时的参数`)
      break
    case 'vessel':
      if (s.sediment !== undefined) {
        const d = s.sediment as { color?: string; amount?: unknown }
        if (!solutionColor(d?.color)) add(`${sp}.sediment.color`, '沉淀颜色须是 #rrggbb 或常见溶液名')
        check(d?.amount, `${sp}.sediment.amount`)
      }
      if (s.turbid !== undefined) {
        const d = s.turbid as { expr?: string; color?: string }
        check(d?.expr, `${sp}.turbid.expr`)
        if (!solutionColor(d?.color)) add(`${sp}.turbid.color`, '浑浊颜色须是 #rrggbb 或常见溶液名')
      }
      if (!VESSELS.includes(s.kind as string)) add(`${sp}.kind`, `kind 只能是 ${VESSELS.join(' / ')}`)
      if (s.liquid !== undefined && !solutionColor(s.liquid)) add(`${sp}.liquid`, `液体颜色须是 #rrggbb 或常见溶液名（${Object.keys(SOLUTIONS).join(' / ')}）`)
      if (s.liquidBy !== undefined) {
        const c = s.liquidBy as { expr?: string; indicator?: string; stops?: unknown; from?: string; to?: string; min?: number; max?: number }
        check(c?.expr, `${sp}.liquidBy.expr`)
        if (c?.indicator !== undefined) { if (!Object.prototype.hasOwnProperty.call(INDICATORS, c.indicator)) add(`${sp}.liquidBy.indicator`, `indicator 只能是 ${Object.keys(INDICATORS).join(' / ')}`) }
        else if (c?.stops !== undefined) {
          const st = c.stops as unknown
          if (!(Array.isArray(st) && st.length >= 2 && st.length <= 8 && st.every((x, k) => Array.isArray(x) && Number.isFinite(x[0]) && isHex(x[1]) && (k === 0 || x[0] > (st[k - 1] as [number])[0])))) add(`${sp}.liquidBy.stops`, 'stops 需要 2～8 个 [数值, #rrggbb]，数值严格递增')
        } else if (!(c && isHex(c.from) && isHex(c.to) && Number.isFinite(c.min) && Number.isFinite(c.max) && (c.min as number) < (c.max as number))) add(`${sp}.liquidBy`, 'liquidBy 需要 indicator、stops，或 from / to / min / max 之一')
      }
      break
    case 'meter':
      if (!(Number.isFinite(s.min) && Number.isFinite(s.max) && (s.min as number) < (s.max as number))) add(sp, '电表需要 min < max')
      if (typeof s.label !== 'string' || !s.label || (s.label as string).length > 8) add(`${sp}.label`, 'label 必填，不超过 8 个字')
      break
    case 'particles':
      if (!(Number.isInteger(s.count) && (s.count as number) >= 1 && (s.count as number) <= 150)) add(`${sp}.count`, 'count 须是 1～150 的整数')
      if (!(Array.isArray(s.size) && s.size.length === 3 && s.size.every(v => typeof v === 'number' && v > 0))) add(`${sp}.size`, 'size 须是 [宽, 高, 深]，都大于 0')
      break
    case 'vectorfield': {
      if (!(Array.isArray(s.size) && s.size.length === 2 && s.size.every(v => typeof v === 'number' && v > 0))) add(`${sp}.size`, 'size 须是 [宽, 高]，都大于 0')
      const okN = (n: unknown) => Number.isInteger(n) && (n as number) >= 2 && (n as number) <= 12
      if (!okN(s.nx) || !okN(s.ny) || (s.nx as number) * (s.ny as number) > 100) add(sp, 'nx、ny 须是 2～12 的整数，且 nx × ny ≤ 100')
      for (const k of ['fx', 'fy']) check(s[k], `${sp}.${k}`, new Set([...allowed, 'px', 'py']))
      if (s.gain !== undefined && !(typeof s.gain === 'number' && s.gain > 0 && s.gain <= 20)) add(`${sp}.gain`, 'gain 须是 (0, 20] 的数字')
      break
    }
    case 'tone':
      if (s.wave !== undefined && !['sine', 'square', 'triangle', 'sawtooth'].includes(s.wave as string)) add(`${sp}.wave`, 'wave 只能是 sine / square / triangle / sawtooth')
      break
    case 'ball':
      if (s.trail !== undefined && !(Number.isInteger(s.trail) && (s.trail as number) >= 2 && (s.trail as number) <= LIMITS.MAX_TRAIL)) add(`${sp}.trail`, `trail 须是 2～${LIMITS.MAX_TRAIL} 的整数`)
      break
    case 'torus':
      if (s.tube !== undefined && !(typeof s.tube === 'number' && s.tube > 0.01 && s.tube < 0.9)) add(`${sp}.tube`, 'tube（管径 / 半径）须在 0.01～0.9 之间')
      break
    case 'lever':
      if (!((s.length as number) > 0 && (s.length as number) <= 20)) add(`${sp}.length`, 'length 须在 (0, 20]')
      check(s.angle, `${sp}.angle`)
      for (const side of ['left', 'right'] as const) {
        const o = s[side] as { dist?: Num; mass?: Num } | undefined
        check(o?.dist, `${sp}.${side}.dist`)
        check(o?.mass, `${sp}.${side}.mass`)
        const dg = (o as { drag?: unknown } | undefined)?.drag
        if (dg !== undefined) {
          const prm = lessonParams?.find(q => q.key === dg)
          if (!prm) add(`${sp}.${side}.drag`, `drag「${String(dg)}」不是本课时的参数`)
          else if (prm.type === 'switch' || prm.type === 'select') add(`${sp}.${side}.drag`, '拖动只能绑定滑块参数')
          else if (typeof o?.dist !== 'string' || !new RegExp(`\\b${dg}\\b`).test(o.dist)) add(`${sp}.${side}.drag`, `${side}.dist 必须是含参数「${String(dg)}」的表达式，拖动才有效果`)
        }
      }
      break
    case 'group':
      if (depth >= LIMITS.MAX_GROUP_DEPTH) add(sp, `分组嵌套不能超过 ${LIMITS.MAX_GROUP_DEPTH} 层`)
      else if (!Array.isArray(s.children) || !s.children.length) add(`${sp}.children`, '分组至少要有一个部件')
      else (s.children as (Record<string, unknown> & { part: string })[]).forEach((c, j) => validatePart(c, `${sp}.children[${j}]`, allowed, add, depth + 1, lessonParams))
      break
  }
}
