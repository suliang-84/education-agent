/**
 * 学生使用的试卷批改接口：上传、识别、校对、判分、改判与重判、入错题本、试卷管理
 * 接口文档：06_接口设计说明书.md §6.6；Base URL：/api/v1（路径 /exam-grading/*）
 * 与错题本共用学习者端的请求实例 http（带令牌、统一解包、401 回登录）；只有学生令牌能用，家长和管理员返回 403。
 */
import { http } from './wrongBook'
import type {
  NewQuestionBody, OverrideResult, PaperDetail, PaperListParams, PaperListResp, PaperStatus, QuestionPatch,
  QuestionUpdateResp, ToBookManyResp,
} from '@/types/examGrading'

const UPLOAD_TIMEOUT = 90000       // 多张图片 + 后端落盘
const REJUDGE_TIMEOUT = 200000     // AI 重判是同步调用模型；含图题要看图推理，后端最长可能等两次各 90 秒

export const examGradingApi = {
  list: (p: PaperListParams): Promise<PaperListResp> => http.get('/exam-grading/papers', { params: p }),
  detail: (id: string): Promise<PaperDetail> => http.get(`/exam-grading/papers/${id}`),
  /** form 字段：subject_code、grade_code?、title?、images（按页序重复追加） */
  create: (form: FormData): Promise<{ paper_id: string; status: PaperStatus }> =>
    http.post('/exam-grading/papers', form, { timeout: UPLOAD_TIMEOUT }),
  rename: (id: string, title: string): Promise<{ id: string; title: string }> => http.patch(`/exam-grading/papers/${id}`, { title }),
  remove: (id: string): Promise<{ deleted: number }> => http.delete(`/exam-grading/papers/${id}`),
  batchRemove: (ids: string[]): Promise<{ deleted: number }> => http.post('/exam-grading/papers/batch-delete', { ids }),
  retry: (id: string): Promise<{ status: PaperStatus }> => http.post(`/exam-grading/papers/${id}/retry`),
  regrade: (id: string, keepOverrides: boolean): Promise<{ status: PaperStatus }> =>
    http.post(`/exam-grading/papers/${id}/regrade`, { keep_overrides: keepOverrides }),
  confirm: (id: string): Promise<{ status: PaperStatus }> => http.post(`/exam-grading/papers/${id}/confirm`),
  addPages: (id: string, form: FormData): Promise<{ status: PaperStatus; page_count: number }> =>
    http.post(`/exam-grading/papers/${id}/pages`, form, { timeout: UPLOAD_TIMEOUT }),

  /** 待校对时重试识别失败的页；pageNos 缺省 = 全部失败的页 */
  retryPages: (id: string, pageNos?: number[]): Promise<{ status: PaperStatus }> =>
    http.post(`/exam-grading/papers/${id}/pages/retry`, { page_nos: pageNos ?? null }),

  // 校对（仅待校对状态）
  updateQuestion: (id: string, qid: string, body: QuestionPatch): Promise<QuestionUpdateResp> =>
    http.patch(`/exam-grading/papers/${id}/questions/${qid}`, body),
  addQuestion: (id: string, body: NewQuestionBody): Promise<QuestionUpdateResp> => http.post(`/exam-grading/papers/${id}/questions`, body),
  deleteQuestion: (id: string, qid: string): Promise<{ deleted: number }> => http.delete(`/exam-grading/papers/${id}/questions/${qid}`),

  // 改判与重判（仅已批改状态）
  override: (id: string, qid: string, result: OverrideResult): Promise<QuestionUpdateResp> =>
    http.post(`/exam-grading/papers/${id}/questions/${qid}/override`, { result }),
  rejudge: (id: string, qid: string, note: string): Promise<QuestionUpdateResp> =>
    http.post(`/exam-grading/papers/${id}/questions/${qid}/rejudge`, { student_note: note }, { timeout: REJUDGE_TIMEOUT }),

  // 修正识别内容：改题干 / 作答 / 题型后 AI 重判这一题（计入重判次数）
  correct: (id: string, qid: string, body: { stem_text?: string; student_answer?: string | null; question_type?: string | null; is_blank?: boolean }): Promise<QuestionUpdateResp> =>
    http.post(`/exam-grading/papers/${id}/questions/${qid}/correct`, body, { timeout: REJUDGE_TIMEOUT }),

  /** 重画含图题的图（后台异步，返回已排队的题数）；questionIds 缺省 = 全部还没做过 / 失败的含图题 */
  redrawFigures: (id: string, questionIds?: string[]): Promise<{ pending: number }> =>
    http.post(`/exam-grading/papers/${id}/figures/redraw`, { question_ids: questionIds ?? null }),

  // 加入错题本
  toWrongBook: (id: string, qid: string): Promise<{ wrong_record_id: string }> => http.post(`/exam-grading/papers/${id}/questions/${qid}/to-wrong-book`),
  /** questionIds 缺省 = 全部可入本且未入本的题 */
  toWrongBookMany: (id: string, questionIds?: string[]): Promise<ToBookManyResp> =>
    http.post(`/exam-grading/papers/${id}/to-wrong-book`, { question_ids: questionIds ?? null }),
}
