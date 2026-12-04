/**
 * 学生端「训练 / 收藏夹 / AI 助教」接口
 * 与小程序共用同一批后端接口（路径 /training/* /knowledge/* /favorites/* /assistant/* /profile/*），
 * 网页登录的学生令牌可直接调用；这里只是网页端的 TypeScript 封装。家长账号不用这些功能。
 */
import { http } from './wrongBook'
import { TOKEN_KEY } from '@/utils/constants'
import { postSSE, type SseHandlers } from '@/utils/sse'

export type TrainingDimension = 'KNOWLEDGE_POINT' | 'UNIT' | 'ERROR_QUESTIONS' | 'FAVORITES' | 'SMART' | 'RANDOM'

// ── 知识点导航 ──
export interface OutlinePoint { id: number; name: string; question_count: number }
export interface OutlineChapter { id: number; name: string; question_count: number; points: OutlinePoint[] }
export interface GradeOption { code: string; name: string }
export interface Outline {
  need_profile: boolean
  grade: GradeOption | null
  semester: GradeOption | null
  grade_options: GradeOption[]
  semester_options: GradeOption[]
  chapters: OutlineChapter[]
}
export const knowledgeApi = {
  outline: (subject_code: string): Promise<Outline> => http.get('/knowledge/outline', { params: { subject_code } }),
}

// ── 个人资料（补充年级 / 学期）──
export const profileApi = {
  updateMe: (data: { grade?: string; semester?: string }) => http.patch('/profile/me', data),
}

// ── 收藏 ──
export interface WrongPoint { id: number; name: string; count: number }
export interface WrongChapter { id: number; name: string; count: number; points: WrongPoint[] }
export interface FavoritesOutline {
  need_profile: boolean
  grade: GradeOption | null
  semester: GradeOption | null
  grade_options: GradeOption[]
  semester_options: GradeOption[]
  tree: { count: number; chapters: WrongChapter[] }
}
export interface FavItem {
  question_id: number; stem_preview: string; question_type: string | null; difficulty: string | null; power: string | null
  knowledge_points: { id: number; name: string }[]; subject: string | null; subject_code: string | null; favorited_at: string; in_wrong_book: boolean
}
export interface FavOverview { total: number; in_book: number; by_subject: Record<string, { name: string; count: number }> }
export interface FavDetail {
  question_id: number; stem: string; options: { key: string; text: string }[] | null; question_type: string | null; difficulty: string | null; power: string | null
  subject: string | null; subject_code: string | null; knowledge_points: { id: number; name: string }[]; image: string | null; figure: string | null
  favorited_at: string; in_wrong_book: boolean; correct_answer: string | null; solution_text: string | null; common_error: string | null
}
export const favoriteApi = {
  mineOverview: (): Promise<FavOverview> => http.get('/favorites/mine/overview'),
  mineItems: (params: { subject_code?: string; in_book?: string; keyword?: string; page?: number; size?: number }): Promise<{ items: FavItem[]; total: number }> => http.get('/favorites/mine/items', { params }),
  mineDetail: (question_id: number): Promise<FavDetail> => http.get(`/favorites/mine/${question_id}`),
  /** 把收藏的题加入错题本（已在本里不重复建） */
  mineAddWrong: (question_id: number): Promise<{ record_id: string; created: boolean }> => http.post(`/favorites/mine/${question_id}/wrong-book`),
  add: (question_id: number) => http.post('/favorites', { question_id }),
  remove: (question_id: number) => http.delete(`/favorites/${question_id}`),
  status: (question_ids: number[]): Promise<{ favorite_ids: number[] }> => http.get('/favorites/status', { params: { question_ids: question_ids.join(',') } }),
  count: (subject_code: string): Promise<{ count: number }> => http.get('/favorites/count', { params: { subject_code } }),
  outline: (subject_code: string): Promise<FavoritesOutline> => http.get('/favorites/outline', { params: { subject_code } }),
}

// ── 训练 ──
export interface TrainingQuestion {
  question_id: number
  question_index: number
  stem: string
  image_url: string | null
  difficulty: string
  power_type: string
  question_type?: string | null
  options?: { key: string; text: string }[] | null
  blank_count?: number | null
  reason?: { tag: string; label: string }
}
export interface CreateSessionReq {
  training_dimension: TrainingDimension
  knowledge_point_id?: number
  chapter_id?: number
  subject_code?: string
}
export interface TrainingSessionResp {
  session_id: string
  training_dimension: TrainingDimension
  training_focus_power: string
  preferred_force: string
  questions: TrainingQuestion[]
  total_questions: number
  scope_info?: { knowledge_point_id?: number; name?: string }
  tips: { focus_power_name: string; hint: string }
}
export interface SubmitAnswerReq {
  session_id: string
  question_id: number
  question_index: number
  student_answer?: string
  student_answers?: string[]
  final_answer?: string
  time_spent_sec: number
}
export interface SubmitAnswerResp { answer_record_id: number; is_correct: boolean; already_answered?: boolean; student_answer?: string | null; in_wrong_book?: boolean }
export interface AnalysisResp { status: 'completed' | 'degraded'; content: string | null; static_solution: string | null; cached: boolean }
export const trainingApi = {
  wrongSummary: (subject_code?: string): Promise<{ total_pending: number; subjects: { subject_code: string; subject_name: string; pending_count: number }[] }> =>
    http.get('/training/wrong-summary', { params: subject_code ? { subject_code } : {} }),
  createSession: (data: CreateSessionReq): Promise<TrainingSessionResp> => http.post('/training/session', data, { timeout: 60000 }),
  submitAnswer: (data: SubmitAnswerReq): Promise<SubmitAnswerResp> => http.post('/training/answer', data),
  /** 智能解答：大模型较慢，放宽超时；失败时服务端降级返回静态解析 */
  analysis: (data: { session_id: string; question_id: number; regenerate?: boolean }): Promise<AnalysisResp> => http.post('/training/analysis', data, { timeout: 90000 }),
  /** 答错后点「加入错题本」：答错不再自动入本，学生点了才入（已在本里不重复建） */
  addWrongBook: (data: { session_id: string; question_id: number }): Promise<{ record_id: string; created: boolean }> => http.post('/training/wrong-book', data),
  abandon: (session_id: string) => http.post('/training/abandon', { session_id }),
  complete: (session_id: string): Promise<{ summary: { total_questions: number; correct_count: number; accuracy_rate: number }; wrong_answer_count: number }> =>
    http.post('/training/complete', { session_id }),
}

// ── AI 助教（单一永久会话）──
export interface ChatMessage {
  message_id: number
  role: 'student' | 'assistant'
  content: string
  image_url?: string | null
  is_aha_trigger: boolean
  rating?: 'like' | 'dislike' | null
  created_at: string
  /** 仅本次流式回复带：模型的思考过程（历史消息不保存） */
  reasoning?: string | null
}
export interface SendResult extends ChatMessage { student_message_id: number; silence: boolean }

export const assistantApi = {
  session: (): Promise<{ session_id: string; is_new: boolean; silence: boolean }> => http.post('/assistant/session'),
  messages: (session_id: string, before_id?: number, limit = 30): Promise<{ messages: ChatMessage[]; has_more: boolean }> =>
    http.get('/assistant/messages', { params: before_id ? { session_id, before_id, limit } : { session_id, limit } }),
  rate: (message_id: number, rating: 'like' | 'dislike') => http.patch(`/assistant/message/${message_id}/rating`, { rating }),
  resumeSilence: (session_id: string) => http.post('/assistant/silence/resume', null, { params: { session_id } }),
  digest: () => http.post('/assistant/digest'),
  suggestions: (): Promise<{ suggestions: string[] }> => http.get('/assistant/suggestions'),
  uploadImage: (image_base64: string, media_type: string): Promise<{ image_url: string }> => http.post('/assistant/image', { image_base64, media_type }, { timeout: 60000 }),
  /** 流式发送：事件 start / thinking / delta / done / error；传入 AbortSignal 可「停止生成」（已生成的部分后端会保存） */
  streamMessage: (body: { session_id: string; content: string; image_url?: string }, h: SseHandlers, signal?: AbortSignal) =>
    postSSE('/api/v1/assistant/message/stream', body, localStorage.getItem(TOKEN_KEY) ?? '', h, signal),
  streamRegenerate: (session_id: string, message_id: number, h: SseHandlers, signal?: AbortSignal) =>
    postSSE(`/api/v1/assistant/message/${message_id}/regenerate/stream?session_id=${encodeURIComponent(session_id)}`, null, localStorage.getItem(TOKEN_KEY) ?? '', h, signal),
}
