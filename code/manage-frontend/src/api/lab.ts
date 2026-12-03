/**
 * 学生 / 家长使用的实验室接口：只读已启用的实验
 * 接口文档：12_实验功能设计说明书.md §9.1；Base URL：/api/v1（路径 /labs/*）
 */
import { http } from './wrongBook'
import type { LabSpec } from '@/components/labs/engine'

export interface LabCard {
  id: number; code: string; name: string; subject: 'math' | 'physics' | 'chemistry'; grade: string | null; summary: string
  /** 课时数 / 第一课时的讲解 / 第一课时的探究任务 / 带探究任务的课时数 / 知识点文字 */
  lessons: number; explain: string; goal: string | null; tasks: number; kps: string[]
}

export const labApi = {
  list: (): Promise<{ items: LabCard[]; grade: string | null }> => http.get('/labs'),
  spec: (code: string): Promise<{ spec: LabSpec }> => http.get(`/labs/${code}`),
}

// ── 我的实验（学生自建，只有本人可见；免审核，AI 对话按学生每日限额）──
import type { AiChatResult, AiMessage, AiQuota, CheckReport, CheckStatus, LabSubject, LabVersionFull, LabVersionRow } from './labManage'

export interface MineLab {
  id: number; code: string; name: string; subject: LabSubject; grade: string | null; summary: string; updated_at: string
  current_version: { id: number; no: number; check_status: CheckStatus } | null; lessons: number; explain: string; kps: string[]; tasks?: number; goal?: string | null
  /** 有自检通过的版本才能做实验 */
  playable: boolean
}
export interface MineLabDetail extends MineLab { current_version_id: number | null; published_version_id: number | null; versions: LabVersionRow[] }

export const labMineApi = {
  list: (): Promise<{ items: MineLab[]; max: number }> => http.get('/labs/mine'),
  create: (body: { name: string; subject: LabSubject; grade: string | null; summary: string }): Promise<{ id: number }> => http.post('/labs/mine', body),
  detail: (id: number): Promise<MineLabDetail> => http.get(`/labs/mine/${id}`),
  patch: (id: number, body: { name?: string; subject?: LabSubject; grade?: string | null; summary?: string }) => http.patch(`/labs/mine/${id}`, body),
  remove: (id: number) => http.delete(`/labs/mine/${id}`),
  play: (id: number): Promise<{ spec: LabSpec }> => http.get(`/labs/mine/${id}/play`),
  version: (id: number, versionId: number): Promise<LabVersionFull> => http.get(`/labs/mine/${id}/versions/${versionId}`),
  saveCheck: (id: number, versionId: number, report: CheckReport): Promise<{ check_status: CheckStatus }> => http.post(`/labs/mine/${id}/versions/${versionId}/check`, { report }),
  aiSession: (id: number): Promise<{ messages: AiMessage[]; quota: AiQuota }> => http.get(`/labs/mine/${id}/ai`),
  /** 默认几秒到半分钟；深度思考可能要 1～3 分钟 */
  aiChat: (id: number, message: string, deep = false, fix = false): Promise<AiChatResult> => http.post(`/labs/mine/${id}/ai/chat`, { message, deep, fix }, { timeout: 300000 }),
}
