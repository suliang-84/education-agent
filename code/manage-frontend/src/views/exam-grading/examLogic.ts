/**
 * 试卷批改的纯逻辑（不依赖 Vue / 浏览器，可单测）：图片缩放尺寸、状态判断、轮询节奏、展示文案、入本候选。
 */
import type {
  ExamQuestion, FailStage, PaperCounts, PaperDetail, PaperPage, PaperSummary, PaperStatus, QuestionType, QuestionUpdateResp, ToBookManyResp,
} from '@/types/examGrading'
import { OBJECTIVE_TYPES, PAGE_STATUS } from './constants'

/** 按长边等比缩小到 maxEdge；已不超过的原样返回（不放大）；结果是 ≥ 1 的整数 */
export function fitSize(w: number, h: number, maxEdge: number): { w: number; h: number } {
  if (![w, h, maxEdge].every((n) => Number.isFinite(n) && n > 0)) throw new Error('图片尺寸不合法')
  const longest = Math.max(w, h)
  if (longest <= maxEdge) return { w, h }
  const k = maxEdge / longest
  return { w: Math.max(1, Math.round(w * k)), h: Math.max(1, Math.round(h * k)) }
}

/** 识别中 / 判分中：页面要轮询 */
export function isProcessing(status: PaperStatus): boolean {
  return status === 'recognizing' || status === 'grading'
}

/** 有题图还在后台生成：详情页要继续轮询，生成完了图才会出现 */
export function hasPendingFigures(questions: ExamQuestion[]): boolean {
  return questions.some((q) => q.figure?.status === 'pending')
}

/** 轮询刷新时沿用已有的题图地址：每次取详情都会签发新的临时地址，不沿用的话图会跟着每次轮询重新加载闪一下 */
export function keepFigureUrls(prev: ExamQuestion[] | undefined, next: ExamQuestion[]): ExamQuestion[] {
  if (!prev?.length) return next
  const old = new Map(prev.map((q) => [q.id, q.figure]))
  return next.map((q) => {
    const o = old.get(q.id)
    return q.figure?.status === 'ok' && o?.status === 'ok' && o.url ? { ...q, figure: { ...q.figure, url: o.url } } : q
  })
}

/** 只有待校对状态能改题干和作答（判分完成后不允许再改） */
export function canProofread(status: PaperStatus): boolean {
  return status === 'to_check'
}

/** 轮询间隔（毫秒）：详情页 3 秒，列表页 5 秒 */
export function pollInterval(kind: 'detail' | 'list'): number {
  return kind === 'detail' ? 3000 : 5000
}

/** 正确率展示：取整百分比，没有（未批改 / 全部无法判定）显示 — */
export function formatAccuracy(v: number | null | undefined): string {
  return v === null || v === undefined ? '—' : `${Math.round(v * 100)}%`
}

/** 「对 18 · 错 4 · 部分对 1 · 未答 1」：只列非 0 项；全是 0 或 null（未批改）显示 — */
export function summaryText(c: Omit<PaperCounts, 'accuracy'>): string {
  const parts: [string, number | null][] = [
    ['对', c.correct_count], ['错', c.wrong_count], ['部分对', c.partial_count], ['未答', c.blank_count], ['无法判定', c.unjudged_count],
  ]
  const shown = parts.filter(([, n]) => n).map(([label, n]) => `${label} ${n}`)
  return shown.length ? shown.join(' · ') : '—'
}

/** 「全部错题入本」的候选：后端标了可入本且未入本的题 */
export function wrongBookCandidates(questions: ExamQuestion[]): ExamQuestion[] {
  return questions.filter((q) => q.can_add_to_wrong_book)
}

/** 是不是图片：看 MIME 类型，或扩展名（手机 HEIC 照片的 type 经常是空串） */
export function isImageFile(f: { name: string; type: string }): boolean {
  return f.type.startsWith('image/') || /\.(jpe?g|png|webp|heic|heif)$/i.test(f.name)
}

/** 选图校验：非图片、单张过大（原图，压缩前）、超出张数上限的分别计数并拒绝；currentCount 是已选张数 */
export function pickImages<T extends { name: string; type: string; size: number }>(
  currentCount: number, incoming: T[], maxPages: number, maxRawMb: number,
): { accepted: T[]; notImage: number; tooBig: number; overflow: number } {
  const out = { accepted: [] as T[], notImage: 0, tooBig: 0, overflow: 0 }
  for (const f of incoming) {
    if (!isImageFile(f)) out.notImage++
    else if (f.size > maxRawMb * 1024 * 1024) out.tooBig++
    else if (currentCount + out.accepted.length >= maxPages) out.overflow++
    else out.accepted.push(f)
  }
  return out
}

/** 把第 from 项移到第 to 项的位置（拖动排序）；越界或原地返回原样拷贝，不改原数组 */
export function moveItem<T>(arr: T[], from: number, to: number): T[] {
  const out = arr.slice()
  if (from === to || from < 0 || to < 0 || from >= arr.length || to >= arr.length) return out
  const [it] = out.splice(from, 1)
  out.splice(to, 0, it)
  return out
}

/** 点击一份试卷该去哪：识别阶段（含识别失败）去校对页，判分阶段（含判分失败）和已批改去结果页 */
export function paperRoute(p: { id: string; status: PaperStatus; fail_stage: FailStage | null }): string {
  const base = `/exam-grading/papers/${p.id}`
  if (p.status === 'graded' || p.status === 'grading') return base
  if (p.status === 'failed' && p.fail_stage === 'grade') return base
  return `${base}/check`
}

export const ZOOM_MIN = 0.5
export const ZOOM_MAX = 3

/** 页图缩放夹在 50% ~ 300%；非法值回到 100% */
export function clampZoom(v: number): number {
  if (!Number.isFinite(v)) return 1
  return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, v))
}

/** 翻页：pages 是现有页号（不一定连续）；到头尾不动；当前页号不在列表里回到第一页 */
export function stepPage(pages: number[], current: number, dir: 1 | -1): number {
  if (!pages.length) return current
  const i = pages.indexOf(current)
  if (i < 0) return pages[0]
  return pages[Math.min(pages.length - 1, Math.max(0, i + dir))]
}

export type QuestionFilter = 'all' | 'wrong' | 'unjudged' | 'unbooked'

/** 结果页的题目筛选：仅错题 = 错误 / 部分对 / 未作答；未入本 = 后端标了可入本的题；未批改（判定为空）的题只出现在「全部」 */
export function filterQuestions(qs: ExamQuestion[], f: QuestionFilter): ExamQuestion[] {
  if (f === 'wrong') return qs.filter((q) => q.result === 'wrong' || q.result === 'partial' || q.result === 'blank')
  if (f === 'unjudged') return qs.filter((q) => q.result === 'unjudged')
  if (f === 'unbooked') return qs.filter((q) => q.can_add_to_wrong_book)
  return qs
}

/** 客观题（单选、多选、判断、填空）只能判对或错；解答题和未知题型可以判部分对 */
export function canPartial(type: QuestionType | null): boolean {
  return !type || !OBJECTIVE_TYPES.includes(type)
}

/** 改判 / 重判后用响应里的题目和汇总原地更新详情（不改原对象，其它题保持同一引用） */
export function applyUpdate(detail: PaperDetail, resp: QuestionUpdateResp): { questions: ExamQuestion[]; summary: PaperSummary } {
  return { questions: detail.questions.map((q) => (q.id === resp.question.id ? resp.question : q)), summary: resp.summary }
}

/** 批量入本后的提示文案：只列有的项 */
export function importResultText(r: ToBookManyResp): string {
  if (!r.added && !r.skipped && !r.failed.length) return '没有需要入本的题'
  const parts = [`新入本 ${r.added} 题`]
  if (r.skipped) parts.push(`已在错题本 ${r.skipped} 题`)
  if (r.failed.length) parts.push(`${r.failed.length} 题失败`)
  return parts.join('，')
}

/** 整份试卷的识别进度：各状态页数；已识别 + 失败都算「处理完」；percent 是处理完的页占比（取整） */
export function recognizeProgress(pages: PaperPage[]): { total: number; done: number; failed: number; running: number; pending: number; finished: number; percent: number } {
  const n = (st: PaperPage['recognize_status']) => pages.filter((p) => p.recognize_status === st).length
  const done = n('done'), failed = n('failed')
  return { total: pages.length, done, failed, running: n('running'), pending: n('pending'), finished: done + failed, percent: pages.length ? Math.round(((done + failed) / pages.length) * 100) : 0 }
}

/** 每页的状态文案：已识别时带题数 */
export function pageLabel(p: PaperPage): string {
  if (p.recognize_status === 'done') return p.question_count ? `已识别 · ${p.question_count} 题` : '已识别 · 没有题目'
  return PAGE_STATUS[p.recognize_status].text
}

/** 识别失败的页号（按页序） */
export function failedPageNos(pages: PaperPage[]): number[] {
  return pages.filter((p) => p.recognize_status === 'failed').map((p) => p.page_no).sort((a, b) => a - b)
}

/** 是否显示「AI 重判」：未作答的题不行；含图题要后台开着「带图判题」（重判时才能连同页图一起交给视觉模型） */
export function canRejudgeQuestion(q: Pick<ExamQuestion, 'is_blank' | 'has_figure'>, figureGrading: boolean): boolean {
  if (q.is_blank) return false
  return q.has_figure ? figureGrading : true
}

/** 题目编号：每道题都读出了试卷原题号、且全卷不重复时，显示试卷上的题号（和试卷一致）；
 *  题号在不同大题里重新编号（会出现两个「第 1 题」）或有题没读到题号时，用整卷顺序号，避免混淆 */
export function displayLabels(qs: Pick<ExamQuestion, 'id' | 'seq_no' | 'paper_no'>[]): Record<string, string> {
  const nos = qs.map((q) => q.paper_no)
  const usable = qs.length > 0 && nos.every((n) => !!n) && new Set(nos).size === nos.length
  return Object.fromEntries(qs.map((q) => [q.id, usable ? (q.paper_no as string) : String(q.seq_no)]))
}

/** 按大题分组：相邻的、大题标题相同的题放一组（保持试卷顺序，不相邻的同名大题不合并）；没有标题的题标题为 null */
export function groupBySection(qs: ExamQuestion[]): { title: string | null; items: ExamQuestion[] }[] {
  const groups: { title: string | null; items: ExamQuestion[] }[] = []
  for (const q of qs) {
    const last = groups[groups.length - 1]
    if (last && last.title === q.section_title) last.items.push(q)
    else groups.push({ title: q.section_title, items: [q] })
  }
  return groups
}

/** 识别后是否按页码调整过页序（有页的 page_no 和上传时的第几张不同） */
export function anyPageMoved(pages: Pick<PaperPage, 'page_no' | 'upload_no'>[]): boolean {
  return pages.some((p) => p.upload_no !== p.page_no)
}
