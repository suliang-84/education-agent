import type { TrainingDimension } from '@/api/learning'

export const SUBJECTS = [
  { code: 'MATH', name: '数学', icon: 'math', color: 'var(--indigo)' },
  { code: 'PHYSICS', name: '物理', icon: 'physics', color: 'var(--teal)' },
  { code: 'CHEMISTRY', name: '化学', icon: 'chemistry', color: 'var(--purple)' },
] as const

export const DIMENSIONS: { key: TrainingDimension; title: string; desc: string; icon: string; color: string }[] = [
  { key: 'KNOWLEDGE_POINT', title: '按知识点', desc: '精准练习单个知识点，AI 从你擅长的角度引导入门', icon: 'target', color: 'var(--color-primary)' },
  { key: 'UNIT', title: '按单元', desc: '以单元为单位，系统贯通知识脉络', icon: 'book', color: 'var(--teal)' },
  { key: 'ERROR_QUESTIONS', title: '错题集', desc: '复盘错题，AI 借你的优势帮你攻克薄弱环节', icon: 'repeat', color: 'var(--red)' },
  { key: 'FAVORITES', title: '收藏夹', desc: '收藏的题目，按单元、知识点分类回顾', icon: 'star', color: 'var(--amber)' },
  { key: 'SMART', title: '智能训练', desc: '综合五力、错题、收藏和聊天中的困惑，帮你补弱项、固强项', icon: 'sparkle', color: 'var(--purple)' },
  { key: 'RANDOM', title: '随机练习', desc: '随机抽取当前学期的题目，保持训练广度', icon: 'dice', color: 'var(--sky)' },
]

export const DIFFICULTY_TEXT: Record<string, string> = { basic: '基础', advanced: '进阶', challenge: '挑战' }
export const QUESTION_TYPE_META: Record<string, { label: string; icon: string; color: string }> = {
  SINGLE_CHOICE: { label: '单选题', icon: 'qt_single', color: 'var(--qt-single)' },
  MULTIPLE_CHOICE: { label: '多选题', icon: 'qt_multi', color: 'var(--qt-multi)' },
  FILL_BLANK: { label: '填空题', icon: 'qt_fill', color: 'var(--qt-fill)' },
  TRUE_FALSE: { label: '判断题', icon: 'qt_judge', color: 'var(--qt-judge)' },
  APPLICATION: { label: '应用题', icon: 'qt_application', color: 'var(--qt-application)' },
}
