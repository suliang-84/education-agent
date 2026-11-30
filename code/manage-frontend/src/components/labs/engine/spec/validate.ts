import { compile, ExprError, NAME_RE, RESERVED_NAMES } from '../solver/expr'
import { LIMITS, SUPPORTED_SCHEMA_MAJOR, type LabSpec, type LessonSpec, type Num, type SpecIssue } from './types'

const SUBJECTS = ['math', 'physics', 'chemistry']
const PARTS = ['ball', 'box', 'plane', 'grid', 'spring', 'arrow', 'label', 'axes', 'curve', 'lever', 'line']

/** 课时内可用的名字：参数、状态变量、派生量（t 为内置） */
export function lessonNames(l: LessonSpec): Set<string> {
  const s = new Set<string>(['t'])
  l.params?.forEach(p => s.add(p.key))
  Object.keys(l.state ?? {}).forEach(k => s.add(k))
  l.derived?.forEach(d => s.add(d.name))
  l.measures?.forEach(m => s.add(m.name))
  return s
}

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
  if ((l.scene?.length ?? 0) > LIMITS.MAX_PARTS) add(`${p}.scene`, '部件过多')
  if ((l.readouts?.length ?? 0) > LIMITS.MAX_READOUTS) add(`${p}.readouts`, '读数过多')
  if ((l.charts?.length ?? 0) > LIMITS.MAX_CHARTS) add(`${p}.charts`, '图表过多')

  // 名字合法且不重复
  const seen = new Set<string>()
  const declare = (n: string, path: string) => {
    if (!NAME_RE.test(n) || RESERVED_NAMES.has(n)) add(path, `名字非法或为保留字：${n}`)
    else if (seen.has(n)) add(path, `名字重复：${n}`)
    seen.add(n)
  }
  params.forEach((q, i) => {
    declare(q.key, `${p}.params[${i}].key`)
    if (!(q.min < q.max) || q.default < q.min || q.default > q.max) add(`${p}.params[${i}]`, 'min < max 且 default 须在范围内')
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
  l.readouts?.forEach((r, i) => check(r.expr, `${p}.readouts[${i}].expr`))
  l.charts?.forEach((c, i) => {
    if (c.x !== 't') check(c.x, `${p}.charts[${i}].x`)
    check(c.y, `${p}.charts[${i}].y`)
  })

  l.scene?.forEach((s, i) => {
    const sp = `${p}.scene[${i}]`
    if (!PARTS.includes(s.part)) { add(sp, `未知部件：${(s as { part: string }).part}`); return }
    for (const [k, v] of Object.entries(s)) {
      if (Array.isArray(v) && (k === 'pos' || k === 'from' || k === 'to' || k === 'vec')) {
        if (v.length !== 3) add(`${sp}.${k}`, '必须是 3 维')
        else v.forEach((c, j) => { if (typeof c === 'string') check(c, `${sp}.${k}[${j}]`) })
      } else if (typeof v === 'string' && ['radius', 'value'].includes(k)) check(v, `${sp}.${k}`)
      if (typeof v === 'string' && ['text', 'id'].includes(k) && v.length > LIMITS.MAX_TEXT_LEN) add(`${sp}.${k}`, '文本过长')
    }
    if (s.part === 'curve') {
      if (allowed.has('x')) add(sp, '含 curve 的课时不能声明名为 x 的参数 / 状态 / 派生量（x 是曲线自变量）')
      if (!(Number.isFinite(s.from) && Number.isFinite(s.to) && s.from < s.to)) add(sp, 'from 须小于 to')
      check(s.fn, `${sp}.fn`, new Set([...allowed, 'x']))
    }
    if (s.part === 'line') {
      if (s.width !== undefined && !(typeof s.width === 'number' && s.width >= 0.005 && s.width <= 0.2)) add(`${sp}.width`, 'width 须在 0.005～0.2 之间')
      for (const k of ['dashed', 'arrow'] as const) if (s[k] !== undefined && typeof s[k] !== 'boolean') add(`${sp}.${k}`, `${k} 必须是 true / false`)
    }
    if (s.part === 'lever') {
      if (!(s.length > 0 && s.length <= 20)) add(`${sp}.length`, 'length 须在 (0, 20]')
      check(s.angle, `${sp}.angle`)
      for (const side of ['left', 'right'] as const) {
        check(s[side]?.dist, `${sp}.${side}.dist`)
        check(s[side]?.mass, `${sp}.${side}.mass`)
      }
    }
  })

  if (l.task) {
    const n = l.task.done_when?.records_at_least
    if (!Number.isInteger(n) || n < 1 || n > LIMITS.MAX_RECORDS_REQUIRED) add(`${p}.task.done_when`, 'records_at_least 须为 1～20 的整数')
    if (!l.task.goal || !l.task.summary) add(`${p}.task`, '任务须带 goal 与 summary')
  }
}
