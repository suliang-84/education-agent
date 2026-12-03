/**
 * 试卷批改（学生）的接口类型，与 06_接口设计说明书.md §6.6 一一对应。
 * 判分前（校对中 / 判分中）判定相关字段都是 null，页面不能当成「判错」。
 */
export type PaperStatus = 'recognizing' | 'to_check' | 'grading' | 'graded' | 'failed'
export type QuestionResult = 'correct' | 'wrong' | 'partial' | 'blank' | 'unjudged'
export type FailStage = 'recognize' | 'grade'
export type FailReason = 'image_unclear' | 'no_question' | 'timeout' | 'ai_error' | 'other'
export type QuestionType = 'SINGLE_CHOICE' | 'MULTIPLE_CHOICE' | 'TRUE_FALSE' | 'FILL_BLANK' | 'APPLICATION'
/** 学生可以改判成的值（blank / unjudged 只能由程序给出） */
export type OverrideResult = 'correct' | 'wrong' | 'partial'

export interface SubjectRef { code: string; name: string }

/** 各判定题数，未批改时为 null */
export interface PaperCounts {
  correct_count: number | null; partial_count: number | null; wrong_count: number | null
  blank_count: number | null; unjudged_count: number | null; accuracy: number | null
}

export interface PaperListItem extends PaperCounts {
  id: string; title: string; subject: SubjectRef; grade_code: string | null
  status: PaperStatus; fail_stage: FailStage | null; fail_reason: FailReason | null
  /** 同一学生处理中的试卷超过 2 份时，本份任务还在排队 */
  queued: boolean
  page_count: number; question_count: number
  /** 可入错题本的题数 / 其中已入本的题数（未批改为 null） */
  wrong_total: number | null; in_book_count: number | null
  created_at: string; graded_at: string | null
}

export interface PaperListResp { list: PaperListItem[]; total: number; total_pages: number; page: number; limit: number }

export interface PaperListParams {
  subject_code?: string; status?: string; date_from?: string; date_to?: string; keyword?: string
  sort?: 'created_desc' | 'accuracy_asc' | 'accuracy_desc'; page?: number; limit?: number
}

export interface KnowledgePointRef { id: number; name: string }

/** 题图重画状态：none 还没做 / pending 生成中 / ok 成功（url 可用）/ failed 未能还原 */
export type FigureStatus = 'none' | 'pending' | 'ok' | 'failed'
export interface QuestionFigure { status: FigureStatus; url: string | null; kind: string | null }

export interface ExamQuestion {
  id: string; seq_no: number
  /** 试卷上印的原题号（识别出来的，没读到为 null） */
  paper_no: string | null; page_no: number | null; section_title: string | null; question_type: QuestionType | null
  stem_text: string; student_answer: string | null; is_blank: boolean; has_figure: boolean
  /** 含图题的重画图（仅示意，判分仍用原图）；不含图的题为 null */
  figure: QuestionFigure | null
  /** 识别把握低，校对页标「建议核对」 */
  needs_check: boolean
  knowledge_points: KnowledgePointRef[]; unmapped_knowledge_points: (string | number)[]
  result: QuestionResult | null; ai_result: QuestionResult | null; result_source: 'ai' | 'student' | null
  judge_confidence: number | null
  reference_answer: string | null; analysis: string | null; wrong_reason: string | null
  /** 还能 AI 重判几次（未批改为 null） */
  rejudge_left: number | null
  can_add_to_wrong_book: boolean
  in_wrong_book: { record_id: string } | null
}

export interface PaperSummary extends PaperCounts {
  question_count: number; wrong_total: number | null; in_book_count: number | null
}

/** 每页独立的识别状态：等待中 / 识别中 / 已识别 / 失败 */
export type PageStatus = 'pending' | 'running' | 'done' | 'failed'

export interface PaperPage {
  page_no: number; image_url: string | null
  recognize_status: PageStatus
  /** 本页失败原因（识别失败时有值），与整份试卷的失败原因同一套分类 */
  fail_reason: FailReason | null; fail_detail: string | null
  /** 上传时的第几张：识别后按试卷上印的页码调整页序，page_no 会变，upload_no 不变（不同就标「原第 N 张」） */
  upload_no: number
  /** 本页识别出的题数 */
  question_count: number
}

export interface PaperDetail {
  id: string; title: string; subject: SubjectRef | null; grade_code: string | null
  status: PaperStatus; fail_stage: FailStage | null; fail_reason: FailReason | null; fail_detail: string | null
  queued: boolean
  /** 后台是否开着「带图判题」：关闭时含图题不能 AI 重判 */
  figure_grading: boolean
  /** 后台是否开着「题图重画」：关闭时还没做过的含图题不显示生成入口 */
  figure_redraw: boolean
  progress: { done: number; total: number }
  summary: PaperSummary
  pages: PaperPage[]
  questions: ExamQuestion[]
  created_at: string; recognized_at: string | null; confirmed_at: string | null; graded_at: string | null
}

/** 校对时可改的字段（只发改动的） */
export interface QuestionPatch {
  stem_text?: string; student_answer?: string | null; question_type?: QuestionType | null; is_blank?: boolean
}
export interface NewQuestionBody extends QuestionPatch { stem_text: string; after_seq_no?: number; page_no?: number }

/** 改判 / AI 重判 / 校对修改后返回：更新后的题目 + 最新汇总；warning 非空时要提示学生 */
export interface QuestionUpdateResp { question: ExamQuestion; summary: PaperSummary; warning: string | null }

export interface ToBookManyResp { added: number; skipped: number; failed: { question_id: string; reason: string }[] }
