/** 错因的选择：从字典选（pick）/ 手写（custom）/ 不确定，让 AI 判断（unsure）。后端规则见 wrong_cause_entry.py */
export type CauseMode = 'pick' | 'custom' | 'unsure'
export interface CauseChoice { mode: CauseMode | null; code: string | null; text: string }

export const CUSTOM_VALUE = '__custom__'
export const UNSURE_VALUE = '__unsure__'
export const CUSTOM_MIN = 2
export const CUSTOM_MAX = 100

export const emptyChoice = (): CauseChoice => ({ mode: null, code: null, text: '' })

/** 已填：选了字典项 / 手写够 2 个字 / 选了「不确定」 */
export const isCauseFilled = (c: CauseChoice) =>
  c.mode === 'unsure' || (c.mode === 'pick' && !!c.code) || (c.mode === 'custom' && c.text.trim().length >= CUSTOM_MIN)

/** 提交给后端的字段（录入确认 PATCH / 详情 PATCH 通用） */
export function causeBody(c: CauseChoice) {
  if (c.mode === 'custom') return { error_cause: null, error_cause_mode: 'custom', error_cause_text: c.text.trim() }
  if (c.mode === 'unsure') return { error_cause: null, error_cause_mode: 'unsure', error_cause_text: null }
  return { error_cause: c.code, error_cause_mode: 'pick', error_cause_text: null }
}

/** 由已保存的数据还原选择：手写优先（保留原话），其次有错因代码，其次明确选过「不确定」 */
export function choiceFrom(v: { error_cause: { code: string } | null; error_cause_mode?: string | null; error_cause_text?: string | null; error_cause_source?: string | null }): CauseChoice {
  if (v.error_cause_text) return { mode: 'custom', code: null, text: v.error_cause_text }
  if (v.error_cause_mode === 'unsure') return { mode: 'unsure', code: null, text: '' }
  if (v.error_cause) return { mode: 'pick', code: v.error_cause.code, text: '' }
  return v.error_cause_source === 'ai' ? { mode: 'unsure', code: null, text: '' } : emptyChoice()
}
