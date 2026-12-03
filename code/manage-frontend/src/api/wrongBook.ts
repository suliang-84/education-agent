/**
 * 学生 / 家长使用的错题本接口：错题录入、分析与 AI 解答、我的错题本、今日复习
 * 接口文档：06_接口设计说明书.md §6.5；Base URL：/api/v1（路径 /wrong-book/*）
 * 与管理端共用同一个登录和 Token，按令牌角色（STUDENT / PARENT）鉴权，管理端接口不认这些角色。
 */
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { TOKEN_KEY, USER_KEY } from '@/utils/constants'
import router from '@/router'

/** 学习者端（学生 / 家长）的请求实例：带令牌、统一解包、401 回登录；实验室接口（api/lab.ts）也用它 */
export const http = axios.create({ baseURL: '/api/v1', timeout: 30000 })

http.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) config.headers['Authorization'] = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (res) => {
    if (res.data.code === 200) return res.data.data
    ElMessage.error(res.data.msg || '操作失败')
    return Promise.reject(new Error(res.data.msg))
  },
  (error) => {
    const status = error.response?.status
    const msg = error.response?.data?.msg
    const onLoginPage = location.pathname === '/login'
    if (status === 401 && !onLoginPage) {
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
      router.push('/login')
      ElMessage.error(msg || '登录已过期，请重新登录')
    } else {
      ElMessage.error(msg || '网络错误')
    }
    return Promise.reject(error)
  },
)

export interface ActingStudent { student_id: number; nickname: string; grade: string | null; semester: string | null }
export interface Overview {
  pending_count: number; mastered_count: number; today_review_count: number; overdue_max_days: number
  /** 待攻克的错题按当前复习轮次（1~6）的分布，「掌握之路」用 */
  stages: number[]
  /** 「已攻克」的掌握概率阈值（后台可配，默认 0.8） */
  mastery_threshold: number
  parsing_count: number; to_confirm_count: number; failed_count: number
  external_enabled: boolean; daily_recognition_limit: number; daily_recognition_left: number
}
/** 题目配图（AI 重画的示意图）：没有图的题为 null；url 只在 ok 时有，是 30 分钟的临时地址 */
export interface QuestionFigure { status: 'none' | 'pending' | 'ok' | 'failed'; url: string | null }
export interface KnowledgePoint { id: number; name: string }
export interface AiSolution { answer: string | null; steps: string[]; pitfalls: string[]; diagnosis: string | null; power_view: string | null }
export type ExternalStatus = 'parsing' | 'analyzing' | 'to_confirm' | 'confirmed' | 'failed'
export interface ExternalView {
  id: string; status: ExternalStatus; fail_reason: string | null; subject: string; source_note: string | null
  stem_text: string; image: string | null; figure?: QuestionFigure | null; student_answer: string | null; student_note: string | null
  knowledge_points: KnowledgePoint[]; unmapped_knowledge_points: (string | number)[]
  question_type: string | null; difficulty: string | null
  error_cause: { code: string; name: string; power: string | null } | null; power_tip: string | null
  /** 录入时选错因的方式：pick（字典）/ custom（手写）/ unsure（不确定，让 AI 判断）；error_cause_text 是手写原话 */
  error_cause_mode?: 'pick' | 'custom' | 'unsure' | null; error_cause_text?: string | null
  confidence: number | null; needs_attention: boolean; low_confidence_fields: string[]
  ai_solution: AiSolution | null; kp_candidates: KnowledgePoint[]; cause_options: { code: string; name: string; power?: string | null; desc?: string | null }[]
  created_at: string
}
export interface ExternalListItem {
  id: string; student_name: string; subject: string; source_type: string; stem: string; status: ExternalStatus
  fail_reason: string | null; needs_attention: boolean; created_at: string
}
export interface WrongItem {
  id: string; source_type: string; source_note: string | null; stem_preview: string; subject: string | null; knowledge_points: KnowledgePoint[]
  difficulty: string | null; mastery_prob: number; status: 'pending' | 'mastered'; review_stage: number
  next_review_at: string | null; overdue_days: number; teacher_flag: boolean; teacher_note: string | null
  error_cause_name: string | null; power: string | null; power_tip: string | null; created_at: string
}
export interface WrongItemDetail extends WrongItem {
  stem: string; image: string | null; figure?: QuestionFigure | null; student_answer: string | null; correct_answer: string | null; note: string | null
  source_note: string | null; student_note: string | null; ai_solution: AiSolution | null; mastery_text: string
  review_logs: { method: string; result: string; stage_before: number; stage_after: number; mastery_before: number; mastery_after: number; created_at: string }[]
  /** 选择题从题干拆出来的选项（stem 已是纯题干）；拆不出来为 null */
  options: { key: string; text: string }[] | null
  question_type: string | null
  correct_streak: number; last_review_at: string | null
  /** 题库解析（题库来源的错题没有 AI 解答时，用它说明「为什么是这个答案」） */
  solution_text?: string | null
  /** 已攻克阈值（0~1），走势图画虚线用；旧后端可能没有 */
  mastery_threshold?: number
  /** 累计复习次数 / 其中做对次数（不含手动标记） */
  review_total: number; review_correct: number
  /** 错因：AI 判断（source = ai）或学生自己选 / 清空（student）；cause_options 是可选的错因字典 */
  error_cause: { code: string; name: string; power: string | null } | null
  error_cause_source: 'ai' | 'student' | null
  error_cause_reason: string | null
  /** 手写的错因原话（已由 AI 归并到 error_cause 的字典项，归并不了则 error_cause 为空） */
  error_cause_text?: string | null
  /** AI 对学生所选错因的修改建议（学生自己选的错因 AI 不直接改，由学生采纳或忽略）；AI 判的错因不出现 */
  cause_suggestion?: { code: string; name: string; reason: string | null } | null
  /** 错因变更记录，新 → 旧 */
  cause_logs?: { trigger: 'entry' | 'student_edit' | 'ai_training' | 'ai_review' | 'suggest_accept'; old_name: string | null; new_name: string | null; new_source: string | null; cause_text: string | null; reason: string | null; created_at: string }[]
  cause_options: { code: string; name: string; power: string | null; desc?: string | null }[]
}
/** 答题区形态：single / multiple 有选项，judge 对错二选一，blank 按空填写，text 自由作答（应用题、拍照题，或选项拆不出来时） */
export type AnswerMode = 'single' | 'multiple' | 'judge' | 'blank' | 'text'
/** 今日复习的题：不含标准答案 / AI 解答，要看答案走 revealReview */
export interface ReviewItem extends WrongItem {
  stem: string; image: string | null; figure?: QuestionFigure | null
  answer_mode: AnswerMode; options: { key: string; text: string }[] | null; blank_count: number | null
}
export interface ReviewChange {
  mastery_before: number; mastery_after: number; stage_before: number; stage_after: number
  status: 'pending' | 'mastered'; next_review_at: string | null; mastery_text: string
}
export interface ReviewAnswerView { correct_answer: string | null; ai_solution: AiSolution | null; solution_text?: string | null }
export interface ReviewSubmitBody { student_answer?: string; student_answers?: string[]; final_answer?: string }
/** 提交结果；judged = need_self_check 时 AI 没能判分，已返回答案，等孩子自评（此时没有 ReviewChange 字段） */
export type ReviewSubmitResult =
  | (ReviewChange & { judged: 'correct' | 'wrong'; judged_by: 'rule' | 'ai'; ai_reason: string | null })
  | ({ judged: 'need_self_check'; judged_by: null } & ReviewAnswerView)
export type ReviewRevealResult = ReviewAnswerView & { penalized: boolean } & Partial<ReviewChange>
export type ReviewSelfJudgeResult = ReviewChange & { judged: 'correct' | 'wrong'; judged_by: 'self' }
/** 旧自评接口的返回，复习页已不再使用 */
export type ReviewResult = ReviewChange

/** 举一反三的一道新题：不含标准答案，提交后才返回 */
export interface PracticeQuestion {
  index: number; question_id: number; question_type: string | null; difficulty: string | null
  answer_mode: AnswerMode; stem: string; options: { key: string; text: string }[] | null; blank_count: number | null
}
export interface PracticeGroup { session_id: string; total: number; questions: PracticeQuestion[] }
export interface PracticeAnswerResult extends ReviewAnswerView {
  already_answered: boolean; is_correct: boolean
  /** 原错题掌握度的变化（按 ×0.7 权重回写）；重复提交（already_answered）时没有这些字段 */
  mastery_before?: number; mastery_after?: number; stage_before?: number; stage_after?: number
  status?: 'pending' | 'mastered'; next_review_at?: string | null; mastery_text?: string
}
export interface PracticeSummary { session_id: string; total_questions: number; answered: number; correct_count: number }

export const wrongBookApi = {
  overview: (p: { student_id?: number; subject_code?: string }): Promise<Overview> => http.get('/wrong-book/overview', { params: p }),
  items: (p: Record<string, unknown>): Promise<{ total: number; page: number; size: number; items: WrongItem[] }> => http.get('/wrong-book/items', { params: p }),
  itemDetail: (id: string, student_id?: number): Promise<WrongItemDetail> => http.get(`/wrong-book/items/${id}`, { params: { student_id } }),
  saveNote: (id: string, note: string | null, student_id?: number) => http.patch(`/wrong-book/items/${id}`, { note }, { params: { student_id } }),
  /** 学生改错因：从字典选 / 手写 / 不确定，让 AI 判断（body 见 causeChoice.causeBody）；错因必填，不能清空 */
  saveCause: (id: string, body: { error_cause: string | null; error_cause_mode: string; error_cause_text: string | null }, student_id?: number) => http.patch(`/wrong-book/items/${id}`, body, { params: { student_id } }),
  /** 采纳 / 忽略 AI 的错因修改建议 */
  acceptCauseSuggestion: (id: string, student_id?: number) => http.post(`/wrong-book/items/${id}/cause-suggestion/accept`, null, { params: { student_id } }),
  ignoreCauseSuggestion: (id: string, student_id?: number) => http.post(`/wrong-book/items/${id}/cause-suggestion/ignore`, null, { params: { student_id } }),
  /** 移出错题本：仅外部录入的题（软删除），平台训练的题不可移出 */
  removeItem: (id: string, student_id?: number) => http.post(`/wrong-book/items/${id}/remove`, null, { params: { student_id } }),
  /** 手动标记已掌握：不覆盖系统算出的掌握概率，复习日程也不动 */
  markMastered: (id: string, student_id?: number): Promise<{ status: 'mastered'; mastery_prob: number }> =>
    http.post(`/wrong-book/items/${id}/mastered`, null, { params: { student_id } }),
  reviewToday: (p: { student_id?: number; subject_code?: string }): Promise<{ total: number; items: ReviewItem[] }> => http.get('/wrong-book/review/today', { params: p }),
  submitReview: (id: string, body: ReviewSubmitBody, student_id?: number): Promise<ReviewSubmitResult> =>
    http.post(`/wrong-book/review/${id}/submit`, body, { params: { student_id } }),
  revealReview: (id: string, student_id?: number): Promise<ReviewRevealResult> => http.post(`/wrong-book/review/${id}/reveal`, null, { params: { student_id } }),
  selfJudgeReview: (id: string, result: 'correct' | 'wrong', student_id?: number): Promise<ReviewSelfJudgeResult> =>
    http.post(`/wrong-book/review/${id}/self-judge`, { result }, { params: { student_id } }),

  /** 举一反三：按这道错题的知识点出一组同类新题 */
  similarStart: (id: string, student_id?: number): Promise<PracticeGroup> => http.post(`/wrong-book/items/${id}/similar`, null, { params: { student_id } }),
  similarAnswer: (id: string, sessionId: string, body: ReviewSubmitBody & { index: number; time_spent_sec?: number }, student_id?: number): Promise<PracticeAnswerResult> =>
    http.post(`/wrong-book/items/${id}/similar/${sessionId}/answer`, body, { params: { student_id } }),
  similarComplete: (id: string, sessionId: string, student_id?: number): Promise<PracticeSummary> =>
    http.post(`/wrong-book/items/${id}/similar/${sessionId}/complete`, null, { params: { student_id } }),

  createExternal: (form: FormData): Promise<{ item_id: string; status: string }> => http.post('/wrong-book/external', form),
  listExternal: (student_id?: number): Promise<{ items: ExternalListItem[] }> => http.get('/wrong-book/external', { params: { student_id } }),
  getExternal: (id: string, student_id?: number): Promise<ExternalView> => http.get(`/wrong-book/external/${id}`, { params: { student_id } }),
  patchExternal: (id: string, body: Record<string, unknown>, student_id?: number): Promise<ExternalView> =>
    http.patch(`/wrong-book/external/${id}`, body, { params: { student_id } }),
  confirmExternal: (id: string, body: Record<string, unknown>, student_id?: number): Promise<{ record_id: string }> =>
    http.post(`/wrong-book/external/${id}/confirm`, body, { params: { student_id } }),
  discardExternal: (id: string, student_id?: number) => http.post(`/wrong-book/external/${id}/discard`, null, { params: { student_id } }),
  redrawExternalFigure: (id: string, student_id?: number) => http.post(`/wrong-book/external/${id}/figure/redraw`, null, { params: { student_id } }),
  retryExternal: (id: string, student_id?: number) => http.post(`/wrong-book/external/${id}/retry`, null, { params: { student_id } }),
  regenerateSolution: (id: string, power_view: string | null, student_id?: number): Promise<{ ai_solution: AiSolution }> =>
    http.post(`/wrong-book/external/${id}/solution/regenerate`, { power_view }, { params: { student_id } }),
}
