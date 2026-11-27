/**
 * 错题识别监控（管理端，只读为主）
 * 接口文档：06_接口设计说明书.md §9.11.4；录入 / 识别 / 确认由学生、家长在学习者端完成，管理端不代录入
 */
import request from './request'

export interface TrendPoint { date: string; total: number; failed: number; tokens: number }
export interface MonitorStats {
  days: number; total: number; done: number; failed: number; running: number
  avg_ms: number; max_ms: number; prompt_tokens: number; completion_tokens: number; total_tokens: number
  success_rate: number | null
  fail_reasons: { category: string; count: number }[]
  trend: TrendPoint[]
  daily_cap: number
  heavy_users: { student_id: number; name: string; used: number; hit_cap: boolean }[]
  items_by_status: Record<string, number>
  items_by_role: Record<string, number>
}
export interface MonitorTask {
  id: number; item_id: string; status: 'queued' | 'running' | 'done' | 'failed'; stage: 'recognize' | 'analyze'
  fail_reason: string | null; fail_category: string | null; model: string | null
  prompt_tokens: number | null; completion_tokens: number | null; cost_ms: number | null
  created_at: string; finished_at: string | null
  student_id: number; student_name: string; created_by_role: string; subject: string; source_type: string
  stem: string; item_status: string; confidence: number | null; needs_attention: boolean; has_image: boolean
}
export interface MonitorItem {
  id: string; student_id: number; student_name: string; created_by_role: string; subject: string; source_type: string; source_note: string | null
  stem_text: string; image: string | null; student_answer: string | null; student_note: string | null
  question_type: string | null; difficulty: string | null; knowledge_points: { id: number; name: string }[]; unmapped_kps: (string | number)[]
  error_cause: string | null; primary_power: string | null; confidence: number | null; needs_attention: boolean
  ai_solution: { answer: string | null; steps: string[]; pitfalls: string[]; diagnosis: string | null; power_view: string | null } | null
  status: string; fail_reason: string | null; created_at: string; updated_at: string
  tasks: { id: number; status: string; stage: string; fail_reason: string | null; model: string | null; prompt_tokens: number | null; completion_tokens: number | null; cost_ms: number | null; created_at: string; finished_at: string | null }[]
}

export const wrongBookMonitorApi = {
  stats: (days: number): Promise<MonitorStats> => request.get('/wrong-book/monitor/stats', { params: { days } }),
  tasks: (params: Record<string, unknown>): Promise<{ total: number; page: number; size: number; items: MonitorTask[] }> =>
    request.get('/wrong-book/monitor/tasks', { params }),
  item: (id: string): Promise<MonitorItem> => request.get(`/wrong-book/monitor/items/${id}`),
  retry: (id: string): Promise<{ item_id: string; status: string }> => request.post(`/wrong-book/monitor/items/${id}/retry`),
}
