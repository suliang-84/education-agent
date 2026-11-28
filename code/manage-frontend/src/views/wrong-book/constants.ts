import dayjs from 'dayjs'
export const SUBJECTS = [
  { code: 'MATH', name: '数学' },
  { code: 'PHYSICS', name: '物理' },
  { code: 'CHEMISTRY', name: '化学' },
]

/** 题目来源：下拉快速选择，也可以直接输入别的（后端限制 100 字） */
export const SOURCE_OPTIONS = ['期中试卷', '期末试卷', '月考', '周测', '单元测试', '课堂练习', '家庭作业', '课外辅导', '教辅资料']
export const SOURCE_MAX = 100

export const QUESTION_TYPES: Record<string, string> = {
  SINGLE_CHOICE: '单选题', MULTIPLE_CHOICE: '多选题', TRUE_FALSE: '判断题', FILL_BLANK: '填空题', APPLICATION: '解答题',
}
export const DIFFICULTIES: Record<string, string> = { basic: '基础', advanced: '进阶', challenge: '挑战' }

export const POWER_NAMES: Record<string, string> = {
  INSIGHT: '洞察力', CONSTRUCT: '建构力', DEDUCE: '推演力', ADAPT: '调适力', MIGRATE: '迁移力',
}

/** 五力色（系统令牌，深 / 浅主题各一套）；没有归因（粗心等非能力失分）用中性灰 */
export const POWER_COLORS: Record<string, string> = {
  INSIGHT: 'var(--power-insight)', CONSTRUCT: 'var(--power-construct)', DEDUCE: 'var(--power-deduce)',
  ADAPT: 'var(--power-adapt)', MIGRATE: 'var(--power-migrate)',
}
/** 错题来源：平台训练 / 图片录入 / 手输录入，各配一个系统图标（卡片底部用「图标 + 弱化文字」表达，不做成标签） */
export const SOURCE_TYPES: Record<string, { icon: string; text: string }> = {
  training: { icon: 'play', text: '平台训练' },
  photo: { icon: 'camera', text: '图片录入' },
  manual: { icon: 'edit', text: '手输录入' },
}
export const sourceText = (type: string, note?: string | null) =>
  `${(SOURCE_TYPES[type] ?? SOURCE_TYPES.training).text}${note ? ` · ${note}` : ''}`

/** 五力图标（系统 icons 目录里已有的 power_* 图标） */
export const POWER_ICONS: Record<string, string> = {
  INSIGHT: 'power_insight', CONSTRUCT: 'power_construct', DEDUCE: 'power_deduce', ADAPT: 'power_adapt', MIGRATE: 'power_migrate',
}

export const powerColor = (p: string | null | undefined) => (p && POWER_COLORS[p]) || 'var(--text-3)'

/** 录入进度的状态 → 语义色 */
export const STATUS_TEXT: Record<string, string> = {
  parsing: '识别中', analyzing: '分析中', to_confirm: '待确认', confirmed: '已入本', failed: '识别失败',
}
export const STATUS_COLOR: Record<string, string> = {
  parsing: 'var(--indigo)', analyzing: 'var(--indigo)', to_confirm: 'var(--amber)', confirmed: 'var(--green)', failed: 'var(--red)',
}

/** 掌握之路：1/2/4/7/15/30 天，颜色从橙 → 琥珀 → 青 → 绿逐轮过渡（已掌握为绿） */
export const ROAD_STEPS = [
  { label: '第 1 轮', days: '1 天', color: 'var(--red)' },
  { label: '第 2 轮', days: '2 天', color: 'color-mix(in srgb, var(--red) 55%, var(--amber))' },
  { label: '第 3 轮', days: '4 天', color: 'var(--amber)' },
  { label: '第 4 轮', days: '7 天', color: 'color-mix(in srgb, var(--amber) 50%, var(--teal))' },
  { label: '第 5 轮', days: '15 天', color: 'var(--teal)' },
  { label: '第 6 轮', days: '30 天', color: 'color-mix(in srgb, var(--teal) 55%, var(--green))' },
]

/** 复习状态标签：已逾期（红）/ 今天复习（琥珀）/ 明天 · N 天后复习（天蓝）/ 已掌握（绿）；列表卡片和详情头部共用 */
export function reviewState(it: { status: string; overdue_days: number; next_review_at: string | null }) {
  if (it.status === 'mastered') return { text: '已掌握', color: 'var(--green)' }
  if (!it.next_review_at) return { text: '复习已完成', color: 'var(--green)' }
  if (it.overdue_days > 0) return { text: `已逾期 ${it.overdue_days} 天`, color: 'var(--red)' }
  const days = dayjs(it.next_review_at).startOf('day').diff(dayjs().startOf('day'), 'day')
  if (days <= 0) return { text: '今天复习', color: 'var(--amber)' }
  return { text: days === 1 ? '明天复习' : `${days} 天后复习`, color: 'var(--sky)' }
}
export const masteryColor = (p: number) => (p >= 0.8 ? 'var(--green)' : p >= 0.4 ? 'var(--teal)' : 'var(--amber)')
