/**
 * 实验规格（LabSpec）类型。规格是纯数据：由 AI 生成、存数据库，引擎只负责校验与渲染。
 * 设计见 12_实验功能设计说明书.md §14.3。本文件定义 schema_version 1.0。
 */

/** 数值：直接写数字，或写成表达式（可引用参数、状态变量、派生量、时间 t） */
export type Num = number | string
export type Vec3 = [Num, Num, Num]

/** 参数控件：slider 滑块（默认）/ switch 开关（0 或 1）/ select 下拉（取 options 里的值） */
export type ParamType = 'slider' | 'switch' | 'select'
export interface ParamSpec {
  key: string
  label: string
  unit?: string
  type?: ParamType
  /** slider 必填；switch / select 不用写 */
  min?: number
  max?: number
  step?: number
  default: number
  /** select 的选项 */
  options?: { label: string; value: number }[]
  /** 改变该参数时重置实验（如「初始位移」） */
  resets?: boolean
}

/** 事件（离散变化）：when 的值由 ≤ 0 变为 > 0 的那一刻触发（上升沿），把 set 里的状态变量改成新值（表达式按触发前的状态求值）；halt = 实验到此结束，等待重置。
 *  例：小球落地反弹 { when: '-y', set: { y: 0, v: '-e * v' } } */
export interface EventSpec { when: string; set?: Record<string, Num>; halt?: boolean }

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

/** 所有部件共有的可选外观：旋转（度，绕自身中心 / 原点）、整体缩放、是否显示（>0 显示）、不透明度（0～1）、按数值渐变着色 */
/** 拖动：学生直接拖这个部件，等于调节参数 param。at = 该部件在（所在坐标系）axis 方向上的位置，
 *  写成参数的函数（如弹簧球的位置就是振幅 A）；不写则取 pos 里对应分量。位置必须真的随参数变化，否则拖不动。 */
export interface DragSpec { param: string; axis: 'x' | 'y' | 'z'; at?: Num }

/** 材质预设：塑料（默认）/ 金属 / 拉丝金属 / 木头 / 玻璃 / 橡胶 / 陶瓷 / 水 / 哑光 / 大理石 / 水泥 / 瓷砖 / 草地 / 沙 / 纸 */
export type MaterialKind = 'plastic' | 'metal' | 'brushed' | 'wood' | 'glass' | 'rubber' | 'ceramic' | 'water' | 'matte' | 'marble' | 'concrete' | 'tile' | 'grass' | 'sand' | 'paper'

export interface PartBase {
  /** 材质（仅 ball / box / cylinder / cone / torus / plane）：color 仍是主色 */
  material?: MaterialKind
  /** 圆角（仅 box）：棱边倒圆的程度，0～0.5（相对单位方块），设备外壳 / 底座建议 0.04～0.12；默认直角 */
  bevel?: number
  /** 可拖动（一个或两个方向，每个方向绑一个 slider 参数） */
  drag?: DragSpec | DragSpec[]
  /** 可点击：点一下切换开关参数（switch）/ 轮换下拉参数（select）；滑块参数每点一次增加 step（按住不放持续增加，如放液、滴加）；when > 0 时才生效（如滴管要先拖到烧杯上方） */
  tap?: { param: string; step?: number; when?: Num }
  rot?: Vec3
  scale?: Num
  visible?: Num
  opacity?: Num
  /** 颜色随表达式在 from → to 两色之间渐变（温度、pH、浓度） */
  colorBy?: { expr: string; from: string; to: string; min: number; max: number }
}

/** 液体变色：三选一——indicator（写指示剂名，按真实变色范围着色，expr 一般是 pH）/ stops（多段：[[数值, 颜色], ...] 升序）/ from + to + min + max（两色渐变） */
export interface LiquidBy {
  expr: string
  indicator?: 'phenolphthalein' | 'methyl_orange' | 'litmus' | 'bromothymol_blue' | 'methyl_red' | 'universal'
  stops?: [number, string][]
  from?: string; to?: string; min?: number; max?: number
}

/** 颜色随表达式渐变（温度、pH、浓度）：与 PartBase.colorBy 同结构 */
export type ColorBy = NonNullable<PartBase['colorBy']>

/** 一道探究题：学生把实验调到某个状态，点「记录数据」，系统用 check 判定这条记录对不对。
 *  check 是表达式，值 > 0 为通过（用记录那一刻的参数 / 状态 / 派生量 / 测量值求值），如「入射角约等于 30°」写成 0.5 - abs(i - 30）。
 *  measure 用来在没通过时告诉学生「现在是多少、目标是多少、差多少」（不显示答案以外的东西）。 */
export interface QuestSpec {
  ask: string
  check: string
  measure?: { label: string; expr: string; unit?: string; target?: Num; digits?: number }
  /** 答对后给学生的小结（说明这一题说明了什么） */
  summary?: string
  /** 答错时给学生看的「原理提示」：解释这道题背后的道理（为什么这样做），而不只是告诉他怎么调；不要直接写出最终答案的数值 */
  hint?: string
  /** 难度：basic 基础 / advanced 进阶 / challenge 挑战（不写则按题号：第 1、2、3 题依次对应） */
  level?: 'basic' | 'advanced' | 'challenge'
  /** 备料：学生点「开始做题」时，场景先复位到默认状态，再把这些参数调到指定值（把本题要用的器材、初始状态摆好），然后由学生动手完成。note 是备料说明 */
  setup?: { set?: Record<string, number>; note?: string }
}

/** 实验介绍：为什么做这个实验、原理、要用到哪些器材（步骤用 LessonSpec.steps） */
export interface IntroSpec { purpose: string; principle?: string; materials?: string[] }

/** 演示的一步：先把 set 里的参数平滑调到指定值（场景里的器具跟着动）、镜头移到 camera，同时朗读 say；读完（至少 wait 秒）进入下一步 */
export interface DemoStep {
  say: string
  set?: Record<string, number>
  camera?: { position: [number, number, number]; target?: [number, number, number] }
  /** 这一步开始时让模拟运行 / 暂停（动态实验：弹簧、落体等）；不写则保持 */
  play?: boolean
  /** 朗读完后额外停留的秒数（默认 0.8） */
  wait?: number
}

export interface TaskSpec {
  goal: string
  done_when: { records_at_least: number }
  summary: string
}

export type PartSpec = PartBase & (
  | { part: 'ball'; id?: string; pos: Vec3; radius?: Num; color?: string; /** 拖尾：保留最近多少个位置点（≤ 600），画出运动轨迹 */ trail?: number }
  | { part: 'box'; id?: string; pos: Vec3; size: [Num, Num, Num]; color?: string }
  | { part: 'cylinder'; id?: string; pos: Vec3; radius: Num; height: Num; color?: string }
  | { part: 'cone'; id?: string; pos: Vec3; radius: Num; height: Num; color?: string }
  | { part: 'torus'; id?: string; pos: Vec3; radius: Num; tube?: number; color?: string }
  | { part: 'plane'; y?: number; size?: [number, number]; color?: string }
  | { part: 'grid'; y?: number; size?: number; divisions?: number; plane?: 'xz' | 'xy' }
  | { part: 'axes'; size?: number; step?: number }
  | { part: 'curve'; id?: string; fn: string; from: number; to: number; color?: string; dashed?: boolean }
  /** 参数曲线：fn 是 x、y、z 三个表达式，自变量固定叫 s，s 从 from 走到 to（电场线、轨道、螺旋线） */
  | { part: 'path'; id?: string; fn: [string, string, string]; from: number; to: number; color?: string; closed?: boolean }
  /** 圆弧（标角度）：圆心、半径、起止角（度，从 +x 轴逆时针），plane 默认 xy */
  | { part: 'arc'; id?: string; center: Vec3; radius: Num; from: Num; to: Num; color?: string; plane?: 'xy' | 'xz' | 'yz' }
  /** 线段 / 光线：两个端点（可为表达式，随参数实时变化）；arrow 在 to 端画箭头；dashed 为虚线（法线、辅助线）；width 为粗细（世界单位，默认 0.02） */
  | { part: 'line'; id?: string; from: Vec3; to: Vec3; color?: string; width?: number; dashed?: boolean; arrow?: boolean }
  /** 折线（导线、轨道）：依次连接 points，closed 首尾相连 */
  | { part: 'polyline'; id?: string; points: Vec3[]; color?: string; width?: number; closed?: boolean }
  /** 分组：把几个部件当作一个整体移动 / 旋转 / 缩放；children 的坐标相对于组 */
  | { part: 'group'; id?: string; pos?: Vec3; children: PartSpec[] }
  // ── 电路套件（xy 平面上的元件符号；电流电压由规格里的表达式算，部件只负责显示）──
  | { part: 'battery'; id?: string; pos: Vec3 }
  | { part: 'resistor'; id?: string; pos: Vec3; length?: number }
  /** 灯泡：brightness（0～1）越大越亮 */
  | { part: 'bulb'; id?: string; pos: Vec3; radius?: number; brightness: Num }
  /** 开关：from / to 是两个接线柱，closed > 0 为闭合，否则打开 */
  | { part: 'switch'; id?: string; from: Vec3; to: Vec3; closed: Num }
  /** 电表：指针按 value 在 min～max 之间偏转，label 写 A / V 等，表盘下方显示读数 */
  | { part: 'meter'; id?: string; pos: Vec3; value: Num; min: number; max: number; label: string; radius?: number }
  /** 电流流动：沿 points 折线移动的小圆点，speed 为速度（长度单位 / 秒，负数反向，0 静止） */
  | { part: 'flow'; id?: string; points: Vec3[]; speed: Num; color?: string; closed?: boolean }
  // ── 粒子与场 ──
  /** 粒子：count 个小球在 size 大小的盒子里做无规则运动（碰壁反弹），speed 是运动速率（可随温度变化）；用来表示分子热运动、气体 */
  | { part: 'particles'; id?: string; pos: Vec3; size: [number, number, number]; count: number; speed: Num; radius?: number; color?: string }
  /** 矢量场：在 size 范围内按 nx × ny 排成箭头网格，每个格子中心的坐标叫 px、py，箭头方向和长度由 (fx, fy) 两个表达式给出（电场、磁场、流速场） */
  | { part: 'vectorfield'; id?: string; pos: Vec3; size: [number, number]; nx: number; ny: number; fx: string; fy: string; /** 箭头长度 = 场强 × gain（再按格子大小软饱和） */ gain?: number; color?: string }
  /** 声音：按 frequency（Hz）和 volume（0～1）发出声音；需要学生点「声音」按钮才会响（浏览器要求用户操作），没有画面 */
  | { part: 'tone'; id?: string; frequency: Num; volume: Num; wave?: 'sine' | 'square' | 'triangle' | 'sawtooth' }
  // ── 化学仪器套件 ──
  /** 玻璃仪器：kind 选形状，level（0～1）是液面高度占容器的比例，liquid 是液体颜色，liquidBy 让液体颜色随表达式变化（如 pH） */
  | { part: 'vessel'; id?: string; kind: 'beaker' | 'tube' | 'flask' | 'cylinder' | 'burette' | 'bottle'; pos: Vec3; level: Num; liquid?: string; liquidBy?: LiquidBy
      /** 沉淀：color 是沉淀颜色，amount（0～1）是沉淀量；turbid 让溶液变浑浊（expr 0～1，向 color 过渡） */
      sediment?: { color: string; amount: Num }; turbid?: { expr: string; color: string } }
  /** 滴管：pos 是管口（滴出液体的位置），向上延伸；liquid 是管里液体 */
  | { part: 'dropper'; id?: string; pos: Vec3; liquid?: string }
  /** 液流：from → to 的一股液体（滴定管放液、滴管滴加）。of = 参数名，该参数刚被改动（点击 / 按住 / 拖滑块）时才流出；flow（>0）是额外条件 */
  | { part: 'stream'; id?: string; from: Vec3; to: Vec3; liquid?: string; of?: string; flow?: Num }
  /** 酒精灯：flame（0～1）是火焰大小，0 为熄灭 */
  | { part: 'lamp'; id?: string; pos: Vec3; flame: Num }
  /** 气泡：在 pos 为底面中心、半径 radius、高度 height 的圆柱范围内上升；rate（0～1）控制气泡多少 */
  | { part: 'bubbles'; id?: string; pos: Vec3; radius?: number; height?: number; rate: Num }
  /** 铁架台：底座 + 立杆 + 一根可夹持的横杆 */
  | { part: 'stand'; id?: string; pos: Vec3; height?: number }
  | { part: 'lever'; pivot?: [number, number, number]; length: number; angle: Num; left: LeverSide; right: LeverSide }
  | { part: 'spring'; id?: string; from: Vec3; to: Vec3; coils?: number; radius?: number; color?: string }
  | { part: 'arrow'; id?: string; from: Vec3; vec: Vec3; color?: string }
  | { part: 'label'; id?: string; pos: Vec3; text: string; value?: string; digits?: number; unit?: string }
)

/** 杠杆一侧：悬挂点到支点的距离与钩码质量（均可为表达式） */
export interface LeverSide {
  /** 学生可沿杠杆拖动这个钩码：写它的力臂（dist）所绑定的滑块参数名 */
  drag?: string
  dist: Num
  mass: Num
}

export interface LessonSpec {
  id: string
  title: string
  explain: string
  steps: string[]
  task?: TaskSpec
  /** 三道探究题（新版任务，与 task 二选一）：按顺序一次一题，每道题记录一次并判定 */
  quests?: QuestSpec[]
  /** 实验介绍（目的 / 原理 / 器材）：点「开始实验」后先展示 */
  intro?: IntroSpec
  /** 分步演示脚本（带讲解词）：学生点「观看演示」后，场景按步骤自动操作并朗读 */
  demo?: DemoStep[]
  params: ParamSpec[]
  /** 状态变量初始值：数字，或引用参数的表达式 */
  state: Record<string, Num>
  derived?: DerivedSpec[]
  equations: EquationSpec[]
  measures?: MeasureSpec[]
  /** 事件（离散变化）：碰撞反弹、到达终点停止、开关切换 */
  events?: EventSpec[]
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
  MAX_PARTS: 80,           // 精细建模：一个器具常由 5～15 个基本形体拼成，整个场景 40 个不够用
  MAX_PARAMS: 8,
  MAX_STATE: 8,
  MAX_DERIVED: 20,
  MAX_READOUTS: 10,
  MAX_CHARTS: 4,
  MAX_STEPS: 12,
  MAX_EVENTS: 8,
  QUESTS: 3,
  MAX_DEMO: 12,
  MAX_SAY_LEN: 160,
  MAX_MATERIALS: 10,
  MAX_GROUP_DEPTH: 3,
  MAX_TRAIL: 600,
  MAX_EXPR_LEN: 200,
  MAX_TEXT_LEN: 400,
  MAX_RECORDS_REQUIRED: 20,
  MAX_SPEC_BYTES: 64 * 1024,
} as const

export const SUPPORTED_SCHEMA_MAJOR = 1

export interface SpecIssue { path: string; message: string }
