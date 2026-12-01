import type { LabItem, LabStatus } from '@/api/labManage'

/** 实验的生命周期：草稿 → 待审核 → 待启用 → 已启用。每个状态只有一个「下一步」主操作，所有页面共用这一个定义 */
export type FlowKey = 'ai' | 'submit' | 'review' | 'publish' | 'offline'
export interface FlowStep { key: FlowKey; label: string; /** 悬停说明 */ tip: string; /** primary 突出显示；default 普通；warn 提醒 */ tone: 'primary' | 'default' | 'warn' }

export const STAGES: { key: LabStatus; text: string }[] = [
  { key: 'draft', text: '草稿' },
  { key: 'in_review', text: '待审核' },
  { key: 'approved', text: '待启用' },
  { key: 'published', text: '已启用' },
]
/** 当前处在第几个阶段（已停用算在「已启用」之后的一个独立状态，进度条走满） */
export const stageIndex = (s: LabStatus) => (s === 'offline' ? 3 : Math.max(0, STAGES.findIndex((x) => x.key === s)))

/** 下一步该做什么：按「最新版本」的自检 / 审核状态决定（学生看到的是已启用的那个版本） */
export function nextStep(it: Pick<LabItem, 'status' | 'current_version' | 'published_version_no'>): FlowStep {
  const cv = it.current_version
  if (!cv) return { key: 'ai', label: 'AI 创建内容', tip: '这个实验还没有内容，用 AI 生成', tone: 'primary' }
  if (it.status === 'published' && it.published_version_no === cv.no) return { key: 'offline', label: '停用', tip: '停用后学生端立即看不到，数据不会删除', tone: 'default' }
  if (cv.check_status === 'fail') return { key: 'ai', label: 'AI 修复', tip: '框架自检没通过，让 AI 按问题清单修复', tone: 'warn' }
  if (cv.check_status === 'none') return { key: 'ai', label: '去自检', tip: '最新版本还没有自检，打开后会自动自检', tone: 'primary' }
  if (cv.review_status === 'pending') return { key: 'review', label: '审核', tip: '逐项确认后通过或驳回', tone: 'warn' }
  if (cv.review_status === 'approved') return { key: 'publish', label: it.status === 'published' ? '切换为学生可见' : it.status === 'offline' ? '重新启用' : '启用', tip: '启用后学生端可见', tone: 'primary' }
  return { key: 'submit', label: '提交审核', tip: '自检已通过，提交给审核人', tone: 'primary' }
}
