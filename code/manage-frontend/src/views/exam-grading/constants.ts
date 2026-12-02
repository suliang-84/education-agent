import type { FailReason, PageStatus, PaperStatus, QuestionResult } from '@/types/examGrading'

/** 试卷状态：文案 + 颜色（系统令牌，深浅主题各一套）+ 图标（处理中用转圈，不用图标） */
export const PAPER_STATUS: Record<PaperStatus, { text: string; color: string; icon: string | null }> = {
  recognizing: { text: '识别中', color: 'var(--indigo)', icon: null },
  to_check: { text: '待校对', color: 'var(--amber)', icon: 'edit' },
  grading: { text: '判分中', color: 'var(--indigo)', icon: null },
  graded: { text: '已批改', color: 'var(--green)', icon: 'check_circle' },
  failed: { text: '失败', color: 'var(--red)', icon: 'close_circle' },
}

/** 每页的识别状态：文案 + 颜色 + 图标（处理中 / 等待中不用图标：识别中是转圈，等待中是灰点） */
export const PAGE_STATUS: Record<PageStatus, { text: string; color: string; icon: string | null }> = {
  pending: { text: '等待中', color: 'var(--text-3)', icon: null },
  running: { text: '识别中', color: 'var(--indigo)', icon: null },
  done: { text: '已识别', color: 'var(--green)', icon: 'check_circle' },
  failed: { text: '识别失败', color: 'var(--red)', icon: 'close_circle' },
}

/** 单题判定：文案 + 图标 + 颜色。判定不能只靠颜色，每种都有图标和文字 */
export const RESULT_META: Record<QuestionResult, { text: string; icon: string; color: string }> = {
  correct: { text: '正确', icon: 'check_circle', color: 'var(--green)' },
  wrong: { text: '错误', icon: 'close_circle', color: 'var(--red)' },
  partial: { text: '部分对', icon: 'exam_partial', color: 'var(--amber)' },
  blank: { text: '未作答', icon: 'exam_blank', color: 'var(--text-3)' },
  unjudged: { text: '无法判定', icon: 'help', color: 'var(--indigo)' },
}

export const FAIL_TEXT: Record<FailReason, string> = {
  image_unclear: '图片不太清楚，换一张更清晰的试试',
  no_question: '没有识别到题目，请确认拍的是已作答的试卷',
  timeout: '处理超时，点「重试」再来一次',
  ai_error: 'AI 服务暂时不可用，请稍后重试',
  other: '处理失败，请重试',
}

/** 上传限制的默认值：学生读不了后台配置，这里写死，以接口报错为准（后台可调）。maxRawMb 是压缩前的原图上限（手机原图常有十几 MB，压缩后才受 maxImageMb 约束） */
export const UPLOAD_DEFAULTS = { maxPages: 8, maxImageMb: 8, maxEdge: 2000, quality: 0.85, maxRawMb: 40 }

/** 客观题（单选、多选、判断、填空）只能判对或错，没有「部分对」 */
export const OBJECTIVE_TYPES = ['SINGLE_CHOICE', 'MULTIPLE_CHOICE', 'TRUE_FALSE', 'FILL_BLANK']

export const PAPER_SORTS = [
  { label: '最新上传', value: 'created_desc' },
  { label: '正确率从低到高', value: 'accuracy_asc' },
  { label: '正确率从高到低', value: 'accuracy_desc' },
] as const
