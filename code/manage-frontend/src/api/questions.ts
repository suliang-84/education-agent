/**
 * 题库管理接口模块
 * 接口文档：§9.1（题目管理）
 *
 * 流程：录入题目 → 触发模型分析（异步）→ 审核结果（可修改）→ 发布 / 驳回
 * 状态流：draft → analyzing → pending_review → published / archived
 *
 * v1.2.0：新增 analyze、publish、reject 接口，撤销独立 AI 标注审核
 * v1.3.0：新增知识体系树接口（9.1.0），题目列表支持五级体系节点过滤
 */
import request from './request'
import type { Question, PaginatedResponse } from '@/types'

// ── 知识体系树（五级）────────────────────────────────────────

/** 知识体系树节点类型 */
export interface KnowledgeTreeNode {
  type: 'subject' | 'grade' | 'semester' | 'chapter' | 'knowledge_point'
  id: number
  name: string
  code?: string
  /** 已发布题目数量（含已启用和已停用，不含草稿/分析中/待审核） */
  published_count: number
  children?: KnowledgeTreeNode[]
}

export interface KnowledgeTreeResponse {
  tree: KnowledgeTreeNode[]
}

export const knowledgeTreeApi = {
  /**
   * 获取完整五级知识体系树（科目→年级→学期→单元→知识点）
   * 各节点附带已发布题目数量，用于题库管理左侧导航树渲染
   * GET /api/v1/admin/knowledge-tree
   * 接口文档：§9.1.0
   */
  getTree: (params?: { with_counts?: boolean }) =>
    request.get<unknown, KnowledgeTreeResponse>('/knowledge-tree', { params }),
}

// ── 题目列表查询参数 ─────────────────────────────────────────

export interface QuestionListParams {
  // 知识体系节点过滤（五级，互斥使用）
  subject_id?: number
  grade_id?: number
  semester_id?: number
  chapter_id?: number
  knowledge_point_id?: number
  // 其他筛选
  status?: 'draft' | 'analyzing' | 'pending_review' | 'published' | 'archived'
  difficulty?: 'basic' | 'advanced' | 'challenge'
  /** 状态：true 已启用 / false 已停用（不传=全部） */
  is_active?: boolean
  keyword?: string
  // 排序
  order_by?: string
  // 页码分页
  page?: number
  limit?: number
}

// ── 发布请求体（审核确认后携带的完整字段）────────────────────

export interface PublishPayload {
  subject_id: number
  grade_id: number
  semester_id: number
  chapter_id: number
  knowledge_point_ids: number[]
  difficulty: 'basic' | 'advanced' | 'challenge'
  solution: string
  common_error?: string
  power_solutions?: Record<string, string>
  five_power_weights: Record<string, number>
  transfer_directions?: string[]
  question_type?: string
  answer?: Record<string, unknown>
}

// ── 批量操作（后端批量接口，接口文档 §9.1.10）──────────────────

/** 批量接口逐条结果：success 已处理 / skipped 状态不符未处理 / failed 处理出错 */
export interface BatchItemResult {
  question_id: number
  result: 'success' | 'skipped' | 'failed'
  status?: string
  /** STATUS_NOT_ALLOWED / NOT_FOUND / ANALYSIS_INCOMPLETE / STATE_UNCHANGED / SYSTEM_ERROR */
  reason_code?: string
  reason?: string
  /** 批量启用 / 停用返回：处理后的启用状态 */
  is_active?: boolean
}

export interface BatchResult {
  total: number
  success_count: number
  skipped_count: number
  failed_count: number
  items: BatchItemResult[]
}

// ── 题目管理接口 ─────────────────────────────────────────────

export const questionApi = {
  /**
   * 题目状态统计（各状态数量）
   * GET /api/v1/admin/questions/stats
   */
  getStats: () =>
    request.get<unknown, { total: number; draft: number; analyzing: number; pending_review: number; published: number; archived: number }>(
      '/questions/stats'
    ),

  /**
   * 题目列表（支持五级知识体系节点过滤 + 状态 / 难度 / 关键词筛选，页码分页）
   * GET /api/v1/admin/questions
   * 接口文档：§9.1.1
   */
  getList: (params: QuestionListParams) =>
    request.get<unknown, PaginatedResponse<Question>>('/questions', { params }),

  /**
   * 查询题目详情（含最新 AI 分析结果，用于审核页面渲染）
   * GET /api/v1/admin/questions/{question_id}
   * 接口文档：§9.1.4
   */
  getOne: (questionId: number) =>
    request.get<unknown, Question & { latest_analysis: Record<string, any> | null }>(`/questions/${questionId}`),

  /**
   * 录入题目—— 仅需 stem + 可选 image_url
   * 创建后状态为 draft，其余字段由大模型分析后填充
   * POST /api/v1/admin/questions
   * 接口文档：§9.1.2
   */
  create: (data: { stem: string; image_url?: string | null; figure_path?: string | null; figure_kind?: string | null }) =>
    request.post<unknown, { question_id: number; status: string }>('/questions', data),

  /**
   * 识别图片里的配图并重画成系统风格（同试卷批改）；保存题目时带上 figure_path
   * POST /api/v1/admin/questions/recognize-figure
   */
  recognizeFigure: (file: File, stem = '') => {
    const form = new FormData()
    form.append('file', file)
    form.append('stem', stem)
    return request.post<unknown, { status: 'ok' | 'none' | 'failed' | 'disabled'; figure_path: string | null; url: string | null; kind?: string }>(
      '/questions/recognize-figure',
      form,
      { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 240000 }       // 重画要多次调用视觉模型，几十秒到两分钟
    )
  },

  /**
   * 识别图片中的题目文字（大模型视觉）
   * POST /api/v1/admin/questions/recognize-image
   */
  recognizeImage: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request.post<unknown, { stem: string }>(
      '/questions/recognize-image',
      form,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    )
  },

  /**
   * 编辑草稿题目（仅 draft 状态允许）
   * PATCH /api/v1/admin/questions/{question_id}
   */
  update: (questionId: number, data: { stem: string; image_url?: string | null }) =>
    request.patch<unknown, { question_id: number; status: string }>(`/questions/${questionId}`, data),

  /**
   * 触发大模型分析（draft → analyzing）
   * 异步执行，前端轮询详情接口等待状态变为 pending_review
   * POST /api/v1/admin/questions/{question_id}/analyze
   * 接口文档：§9.1.3
   */
  analyze: (questionId: number) =>
    request.post<unknown, { question_id: number; status: string; analysis_round: number }>(
      `/questions/${questionId}/analyze`
    ),

  /**
   * 批量触发大模型分析（仅 draft 状态参与，其余由后端跳过并在 items 中说明）
   * 一次请求提交全部勾选的题目 ID（单次 1~200 条），不要在前端循环调用 analyze
   * POST /api/v1/admin/questions/batch-analyze
   * 接口文档：§9.1.10.1
   */
  batchAnalyze: (questionIds: number[]) =>
    request.post<unknown, BatchResult>('/questions/batch-analyze', { question_ids: questionIds }),

  /**
   * 批量发布（仅 pending_review 状态参与，使用各题最新大模型分析结果发布）
   * POST /api/v1/admin/questions/batch-publish
   * 接口文档：§9.1.10.2
   */
  batchPublish: (questionIds: number[]) =>
    request.post<unknown, BatchResult>('/questions/batch-publish', { question_ids: questionIds }),

  /**
   * 批量软删除（仅 draft 状态参与）
   * POST /api/v1/admin/questions/batch-delete
   * 接口文档：§9.1.10.3
   */
  batchDelete: (questionIds: number[]) =>
    request.post<unknown, BatchResult>('/questions/batch-delete', { question_ids: questionIds }),

  /**
   * 批量启用（仅已发布且已停用的题目参与，已启用的由后端跳过）
   * POST /api/v1/admin/questions/batch-activate
   * 接口文档：§9.1.10.4
   */
  batchActivate: (questionIds: number[]) =>
    request.post<unknown, BatchResult>('/questions/batch-activate', { question_ids: questionIds }),

  /**
   * 批量停用（仅已发布且已启用的题目参与，已停用的由后端跳过）
   * POST /api/v1/admin/questions/batch-deactivate
   * 接口文档：§9.1.10.5
   */
  batchDeactivate: (questionIds: number[]) =>
    request.post<unknown, BatchResult>('/questions/batch-deactivate', { question_ids: questionIds }),

  /**
   * 发布题目（审核通过）
   * 携带管理员确认 / 修改后的完整字段，题目状态变为 published，触发向量化
   * POST /api/v1/admin/questions/{question_id}/publish
   * 接口文档：§9.1.5
   */
  publish: (questionId: number, data: PublishPayload) =>
    request.post<unknown, { question_id: number; status: string; embedding_status: string }>(
      `/questions/${questionId}/publish`,
      data
    ),

  /**
   * 保存审核页当前编辑结果（暂存），不改变题目状态
   * PATCH /api/v1/admin/questions/{question_id}/review
   */
  saveReview: (questionId: number, data: Partial<PublishPayload> & { stem?: string }) =>
    request.patch<unknown, { question_id: number; status: string }>(
      `/questions/${questionId}/review`,
      data
    ),

  /**
   * 驳回题目（审核不通过，自动重新触发模型分析）
   * 填写驳回意见后系统自动提交重分析，状态变回 analyzing
   * POST /api/v1/admin/questions/{question_id}/reject
   * 接口文档：§9.1.6
   */
  reject: (questionId: number, data: { rejection_reason: string }) =>
    request.post<unknown, { question_id: number; status: string; analysis_round: number }>(
      `/questions/${questionId}/reject`,
      data
    ),

  /**
   * 停用题目：is_active → false，题目从小程序端练习抽题中移除
   * 题目 status 保持 published 不变，仅更新启用状态字段
   * PATCH /api/v1/admin/questions/{question_id}/active
   * 接口文档：§9.1.7
   */
  deactivate: (questionId: number) =>
    request.patch<unknown, { question_id: number; is_active: boolean }>(
      `/questions/${questionId}/active`,
      { is_active: false }
    ),

  /**
   * 启用题目：is_active → true，题目重新加入小程序端练习抽题
   * 题目 status 保持 published 不变，仅更新启用状态字段
   * PATCH /api/v1/admin/questions/{question_id}/active
   * 接口文档：§9.1.8
   */
  activate: (questionId: number) =>
    request.patch<unknown, { question_id: number; is_active: boolean }>(
      `/questions/${questionId}/active`,
      { is_active: true }
    ),

  /**
   * 更新已发布/已停用题目的完整字段（subject/grade/answer/weights 等）
   * 不改变状态，仅更新内容字段
   * PATCH /api/v1/admin/questions/{question_id}/content
   */
  updateFull: (questionId: number, data: PublishPayload & { stem?: string }) =>
    request.patch<unknown, { question_id: number }>(`/questions/${questionId}/content`, data),

  /**
   * 软删除题目（仅 draft 状态允许）
   * DELETE /api/v1/admin/questions/{question_id}
   * 接口文档：§9.1.8
   */
  delete: (questionId: number) =>
    request.delete(`/questions/${questionId}`),

  /**
   * 批量导入题目（文件上传，每条自动触发模型分析）
   * POST /api/v1/admin/questions/batch-import
   * Content-Type: multipart/form-data
   * 接口文档：§9.1.9
   */
  batchImport: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request.post<unknown, { import_task_id: string; total_count: number; status: string }>(
      '/questions/batch-import',
      form,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    )
  },

  /**
   * 批量导入题目（文本数组形式，兼容当前前端实现）
   * POST /api/v1/admin/questions/batch-import
   */
  batchImportStems: (stems: string[]) =>
    request.post<unknown, { import_task_id: string; total_count: number; status: string }>(
      '/questions/batch-import',
      { stems }
    ),
}
