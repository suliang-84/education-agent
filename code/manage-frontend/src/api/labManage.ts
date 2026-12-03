/**
 * 实验管理（管理端）：新增、编辑、版本、审核、启用 / 停用、删除
 * 接口文档：12_实验功能设计说明书.md §9.2；Base URL：/api/v1/admin（路径 /labs/*）
 * 所有管理员可看；新增、编辑、审核、启用、停用、删除只有超级管理员。
 */
import request from './request'
import type { LabSpec } from '@/components/labs/engine'

export type LabStatus = 'draft' | 'in_review' | 'approved' | 'published' | 'offline'
export type CheckStatus = 'none' | 'pass' | 'fail'
export type ReviewStatus = 'none' | 'pending' | 'approved' | 'rejected'
export type LabSubject = 'math' | 'physics' | 'chemistry'

export interface LabVersionBrief { id: number; no: number; check_status: CheckStatus; review_status: ReviewStatus }
export interface LabItem {
  id: number; code: string; name: string; subject: LabSubject; grade: string | null; summary: string; status: LabStatus; sort_order: number
  updated_at: string; created_at: string
  current_version: LabVersionBrief | null; published_version_no: number | null
  lessons: number; explain: string; goal: string | null; tasks: number; kps: string[]
}
export interface LabVersionRow {
  id: number; version_no: number; schema_version: string; change_note: string | null; check_status: CheckStatus; review_status: ReviewStatus
  review_note: string | null; reviewed_at: string | null; created_at: string; reviewer: string | null; creator: string | null
}
export interface LabDetail extends LabItem { current_version_id: number | null; published_version_id: number | null; versions: LabVersionRow[] }
export interface LabVersionFull {
  id: number; experiment_id: number; version_no: number; schema_version: string; spec: LabSpec; change_note: string | null
  check_status: CheckStatus; check_report: { ok: boolean; issues: { path: string; message: string }[] } | null; review_status: ReviewStatus; review_note: string | null
}
export interface LabStats { total: number; by_status: Record<LabStatus, number>; by_subject: Record<string, number> }
export interface CheckReport { ok: boolean; issues: { path: string; message: string }[] }

/** spec 不传 = 只建基本信息，随后进入 AI 创建页生成 */
export interface LabCreateBody { name: string; subject: LabSubject; grade: string | null; summary: string; spec?: LabSpec; check_report?: CheckReport }

export interface AiMessage { id: number; role: 'user' | 'assistant'; content: string; assumptions: string | null; version_id: number | null; version_no: number | null; failed: boolean; is_fix?: boolean; created_at: string }
export interface AiQuota { used: number; limit: number; left: number }
export interface AiChatResult { reply: string; assumptions: string; change_note: string; version_id: number; version_no: number; mode: 'spec' | 'patch'; tokens: { input: number; output: number }; quota: AiQuota }
export interface LabPatchBody { name?: string; subject?: LabSubject; grade?: string | null; summary?: string; sort_order?: number }

export const labManageApi = {
  stats: (): Promise<LabStats> => request.get('/labs/stats'),
  list: (params: { subject?: string; status?: string; keyword?: string; page?: number; size?: number }): Promise<{ total: number; items: LabItem[] }> => request.get('/labs', { params }),
  detail: (id: number): Promise<LabDetail> => request.get(`/labs/${id}`),
  version: (id: number, versionId: number): Promise<LabVersionFull> => request.get(`/labs/${id}/versions/${versionId}`),
  create: (body: LabCreateBody): Promise<{ id: number }> => request.post('/labs', body),
  patch: (id: number, body: LabPatchBody) => request.patch(`/labs/${id}`, body),
  addVersion: (id: number, body: { spec: LabSpec; check_report: CheckReport; change_note?: string }): Promise<{ version_id: number }> => request.post(`/labs/${id}/versions`, body),
  submit: (id: number, versionId: number) => request.post(`/labs/${id}/versions/${versionId}/submit`),
  review: (id: number, versionId: number, body: { decision: 'approve' | 'reject'; note?: string; checked: number }) => request.post(`/labs/${id}/versions/${versionId}/review`, body),
  publish: (id: number, versionId?: number) => request.post(`/labs/${id}/publish`, { version_id: versionId ?? null }),
  offline: (id: number) => request.post(`/labs/${id}/offline`),
  remove: (id: number) => request.delete(`/labs/${id}`),
  /** 回写前端框架自检的结果（AI 生成的版本在预览页自检后调用） */
  saveCheck: (id: number, versionId: number, report: CheckReport): Promise<{ check_status: CheckStatus }> => request.post(`/labs/${id}/versions/${versionId}/check`, { report }),
  aiSession: (id: number): Promise<{ messages: AiMessage[]; quota: AiQuota }> => request.get(`/labs/${id}/ai`),
  /** 默认几秒到半分钟；deep（深度思考）可能要 1～3 分钟，所以单独放宽超时 */
  aiChat: (id: number, message: string, deep = false, fix = false): Promise<AiChatResult> => request.post(`/labs/${id}/ai/chat`, { message, deep, fix }, { timeout: 300000 }),
}
