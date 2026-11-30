import type { CheckStatus, LabStatus, ReviewStatus } from '@/api/labManage'

/** 实验状态：文案与颜色（同错题本的语义色） */
export const LAB_STATUS: Record<LabStatus, { text: string; color: string }> = {
  draft: { text: '草稿', color: 'var(--text-3)' },
  in_review: { text: '待审核', color: 'var(--amber)' },
  approved: { text: '待启用', color: 'var(--indigo)' },
  published: { text: '已启用', color: 'var(--green)' },
  offline: { text: '已停用', color: 'var(--text-2)' },
}
export const REVIEW_TEXT: Record<ReviewStatus, string> = { none: '未提交', pending: '待审核', approved: '已通过', rejected: '已驳回' }
export const REVIEW_COLOR: Record<ReviewStatus, string> = { none: 'var(--text-3)', pending: 'var(--amber)', approved: 'var(--green)', rejected: 'var(--red)' }
export const CHECK_TEXT: Record<CheckStatus, string> = { none: '未自检', pass: '自检通过', fail: '自检未通过' }
export const CHECK_COLOR: Record<CheckStatus, string> = { none: 'var(--text-3)', pass: 'var(--green)', fail: 'var(--red)' }

/** 审核清单：7 项必须全部勾选才能通过（12 §15.5） */
export const REVIEW_CHECKLIST = [
  '公式与结论科学正确，与教材一致',
  '单位、量级、小数位合理',
  '参数范围不会出现反常现象（如负质量、除零）',
  '讲解与操作步骤表述准确、适合目标年级',
  '没有与学习无关或不适宜未成年人的内容',
  '关联的知识点准确',
  '探究任务可完成，总结准确',
] as const

export const GRADES = ['初一', '初二', '初三', '高一', '高二', '高三']
