/**
 * 实验规格（LabSpec）类型。规格是纯数据：由 AI 生成、存数据库，引擎只负责校验与渲染。
 * 设计见 12_实验功能设计说明书.md §14.3。本文件定义 schema_version 1.0。
 */

/** 数值：直接写数字，或写成表达式（可引用参数、状态变量、派生量、时间 t） */
export type Num = number | string
export type Vec3 = [Num, Num, Num]

export interface ParamSpec {
  key: string
  label: string
  unit?: string
  min: number
  max: number
  step?: number
  default: number
  /** 改变该参数时重置实验（如「初始位移」） */
  resets?: boolean
}

export interface DerivedSpec { name: string; expr: string }
export interface EquationSpec { d: string; expr: string }

/** 测量：从某个状态变量自动测出周期（上升过零点之间的时间） */
export interface MeasureSpec { name: string; type: 'period'; of: string }

export interface ReadoutSpec { label: string; expr: string; unit?: string; digits?: number }
export interface ChartSpec {
  title: string
  /** x 轴：`t`（时间）或表达式 */
  x: string
  y: string
  xLabel?: string
  yLabel?: string
  /** 滚动窗口（秒），默认 10 */
  window?: number
}

export interface TaskSpec {
  goal: string
  done_when: { records_at_least: number }
  summary: string
}

export type PartSpec =
  | { part: 'ball'; id?: string; pos: Vec3; radius?: Num; color?: string }
  | { part: 'box'; id?: string; pos: Vec3; size: [number, number, number]; color?: string }
  | { part: 'plane'; y?: number; size?: [number, number]; color?: string }
  | { part: 'grid'; y?: number; size?: number; divisions?: number; plane?: 'xz' | 'xy' }
  | { part: 'axes'; size?: number; step?: number }
  | { part: 'curve'; id?: string; fn: string; from: number; to: number; color?: string; dashed?: boolean }
  /** 线段 / 光线：两个端点（可为表达式，随参数实时变化）；arrow 在 to 端画箭头；dashed 为虚线（法线、辅助线）；width 为粗细（世界单位，默认 0.02） */
  | { part: 'line'; id?: string; from: Vec3; to: Vec3; color?: string; width?: number; dashed?: boolean; arrow?: boolean }
  | { part: 'lever'; pivot?: [number, number, number]; length: number; angle: Num; left: LeverSide; right: LeverSide }
  | { part: 'spring'; id?: string; from: Vec3; to: Vec3; coils?: number; radius?: number; color?: string }
  | { part: 'arrow'; id?: string; from: Vec3; vec: Vec3; color?: string }
  | { part: 'label'; id?: string; pos: Vec3; text: string; value?: string; digits?: number; unit?: string }

/** 杠杆一侧：悬挂点到支点的距离与钩码质量（均可为表达式） */
export interface LeverSide { dist: Num; mass: Num }

export interface LessonSpec {
  id: string
  title: string
  explain: string
  steps: string[]
  task?: TaskSpec
  params: ParamSpec[]
  /** 状态变量初始值：数字，或引用参数的表达式 */
  state: Record<string, Num>
  derived?: DerivedSpec[]
  equations: EquationSpec[]
  measures?: MeasureSpec[]
  scene: PartSpec[]
  camera?: { position: [number, number, number]; target?: [number, number, number] }
  readouts: ReadoutSpec[]
  charts?: ChartSpec[]
  /** 积分步长（秒），默认 0.002 */
  dt?: number
}

export interface LabSpec {
  schema_version: string
  meta: { code: string; name: string; subject: 'math' | 'physics' | 'chemistry'; grade?: string }
  lessons: LessonSpec[]
  /** AI 建议的关联知识点（需管理员确认才生效） */
  suggested_kps?: string[]
}

/** 资源上限：防止低配设备卡死（12 §14.2） */
export const LIMITS = {
  MAX_LESSONS: 12,
  MAX_PARTS: 40,
  MAX_PARAMS: 8,
  MAX_STATE: 8,
  MAX_DERIVED: 20,
  MAX_READOUTS: 10,
  MAX_CHARTS: 4,
  MAX_STEPS: 12,
  MAX_EXPR_LEN: 200,
  MAX_TEXT_LEN: 400,
  MAX_RECORDS_REQUIRED: 20,
  MAX_SPEC_BYTES: 64 * 1024,
} as const

export const SUPPORTED_SCHEMA_MAJOR = 1

export interface SpecIssue { path: string; message: string }
