import { describe, expect, it } from 'vitest'
import type { ExamQuestion, PaperDetail, PaperPage, PaperSummary, QuestionUpdateResp } from '@/types/examGrading'
import {
  anyPageMoved, applyUpdate, canPartial, canRejudgeQuestion, canProofread, clampZoom, filterQuestions, fitSize, formatAccuracy, displayLabels, failedPageNos, groupBySection, hasPendingFigures, importResultText, isImageFile, isProcessing, keepFigureUrls, moveItem, pageLabel, paperRoute, pickImages, pollInterval, recognizeProgress, stepPage, summaryText, wrongBookCandidates,
} from './examLogic'

describe('fitSize 按长边等比缩小，不放大', () => {
  it('横图 / 竖图缩到长边 2000', () => {
    expect(fitSize(4000, 3000, 2000)).toEqual({ w: 2000, h: 1500 })
    expect(fitSize(3000, 4000, 2000)).toEqual({ w: 1500, h: 2000 })
  })
  it('不超过上限的不放大、不改动', () => {
    expect(fitSize(1000, 800, 2000)).toEqual({ w: 1000, h: 800 })
    expect(fitSize(2000, 2000, 2000)).toEqual({ w: 2000, h: 2000 })
  })
  it('缩放结果是整数且至少 1', () => {
    expect(fitSize(5000, 3, 2000)).toEqual({ w: 2000, h: 1 })
    const { w, h } = fitSize(4001, 3001, 2000)
    expect(Number.isInteger(w) && Number.isInteger(h)).toBe(true)
  })
  it('非法尺寸抛错', () => {
    expect(() => fitSize(0, 100, 2000)).toThrow()
    expect(() => fitSize(100, -1, 2000)).toThrow()
    expect(() => fitSize(100, 100, 0)).toThrow()
    expect(() => fitSize(NaN, 100, 2000)).toThrow()
  })
})

describe('状态判断', () => {
  it('处理中只有识别中和判分中', () => {
    expect(['recognizing', 'grading'].every((s) => isProcessing(s as never))).toBe(true)
    expect(['to_check', 'graded', 'failed'].some((s) => isProcessing(s as never))).toBe(false)
  })
  it('只有待校对能校对', () => {
    expect(canProofread('to_check')).toBe(true)
    expect(['recognizing', 'grading', 'graded', 'failed'].some((s) => canProofread(s as never))).toBe(false)
  })
  it('轮询间隔：详情 3 秒、列表 5 秒', () => {
    expect(pollInterval('detail')).toBe(3000)
    expect(pollInterval('list')).toBe(5000)
  })
})

describe('展示文案', () => {
  it('正确率取整百分比，空值显示破折号', () => {
    expect(formatAccuracy(0.771)).toBe('77%')
    expect(formatAccuracy(1)).toBe('100%')
    expect(formatAccuracy(0)).toBe('0%')
    expect(formatAccuracy(null)).toBe('—')
    expect(formatAccuracy(undefined)).toBe('—')
  })
  it('汇总文案只列非 0 项，按 对 / 错 / 部分对 / 未答 / 无法判定 排序', () => {
    expect(summaryText({ correct_count: 18, wrong_count: 4, partial_count: 1, blank_count: 1, unjudged_count: 0 })).toBe('对 18 · 错 4 · 部分对 1 · 未答 1')
    expect(summaryText({ correct_count: 0, wrong_count: 0, partial_count: 0, blank_count: 0, unjudged_count: 2 })).toBe('无法判定 2')
  })
  it('未批改（全是 null）显示破折号', () => {
    expect(summaryText({ correct_count: null, wrong_count: null, partial_count: null, blank_count: null, unjudged_count: null })).toBe('—')
    expect(summaryText({ correct_count: 0, wrong_count: 0, partial_count: 0, blank_count: 0, unjudged_count: 0 })).toBe('—')
  })
})

describe('入错题本候选', () => {
  const q = (id: string, can: boolean) => ({ id, can_add_to_wrong_book: can }) as ExamQuestion
  it('只返回可入本的题，保持原顺序', () => {
    expect(wrongBookCandidates([q('a', true), q('b', false), q('c', true)]).map((x) => x.id)).toEqual(['a', 'c'])
    expect(wrongBookCandidates([])).toEqual([])
  })
})

describe('isImageFile 按类型或扩展名判断（手机 HEIC 的 type 常为空）', () => {
  it('常见图片通过', () => {
    expect(isImageFile({ name: 'a.jpg', type: 'image/jpeg' })).toBe(true)
    expect(isImageFile({ name: 'IMG_1.HEIC', type: '' })).toBe(true)
    expect(isImageFile({ name: 'x.webp', type: '' })).toBe(true)
  })
  it('其它文件不通过', () => {
    expect(isImageFile({ name: 'a.pdf', type: 'application/pdf' })).toBe(false)
    expect(isImageFile({ name: 'noext', type: '' })).toBe(false)
  })
})

describe('pickImages 选图：类型 / 单张大小 / 张数上限', () => {
  const f = (name: string, size = 1000, type = 'image/jpeg') => ({ name, type, size })
  it('全部合规：都接受', () => {
    const r = pickImages(0, [f('a.jpg'), f('b.jpg')], 8, 40)
    expect(r.accepted.map((x) => x.name)).toEqual(['a.jpg', 'b.jpg'])
    expect(r.notImage + r.tooBig + r.overflow).toBe(0)
  })
  it('非图片和过大的被拒绝并计数', () => {
    const r = pickImages(0, [f('a.jpg'), f('b.pdf', 10, 'application/pdf'), f('c.jpg', 41 * 1024 * 1024)], 8, 40)
    expect(r.accepted.map((x) => x.name)).toEqual(['a.jpg'])
    expect([r.notImage, r.tooBig, r.overflow]).toEqual([1, 1, 0])
  })
  it('超过张数上限的多出部分被忽略（按已选数量计算剩余名额）', () => {
    const r = pickImages(6, [f('a.jpg'), f('b.jpg'), f('c.jpg')], 8, 40)
    expect(r.accepted.map((x) => x.name)).toEqual(['a.jpg', 'b.jpg'])
    expect(r.overflow).toBe(1)
    expect(pickImages(8, [f('a.jpg')], 8, 40)).toMatchObject({ accepted: [], overflow: 1 })
  })
})

describe('moveItem 拖动排序（不改原数组）', () => {
  it('前移、后移', () => {
    expect(moveItem(['a', 'b', 'c', 'd'], 3, 1)).toEqual(['a', 'd', 'b', 'c'])
    expect(moveItem(['a', 'b', 'c', 'd'], 0, 2)).toEqual(['b', 'c', 'a', 'd'])
  })
  it('原地、越界时返回原样拷贝', () => {
    const src = ['a', 'b', 'c']
    expect(moveItem(src, 1, 1)).toEqual(src)
    expect(moveItem(src, 1, 1)).not.toBe(src)
    expect(moveItem(src, -1, 2)).toEqual(src)
    expect(moveItem(src, 0, 9)).toEqual(src)
    expect(src).toEqual(['a', 'b', 'c'])
  })
})

describe('paperRoute 点击试卷进入哪个页面', () => {
  const p = (status: string, fail_stage: string | null = null) => ({ id: 'p1', status, fail_stage }) as never
  it('待校对 / 识别中进校对页；已批改 / 判分中进结果页（判分进度在结果页）', () => {
    expect(paperRoute(p('to_check'))).toBe('/exam-grading/papers/p1/check')
    expect(paperRoute(p('recognizing'))).toBe('/exam-grading/papers/p1/check')
    expect(paperRoute(p('graded'))).toBe('/exam-grading/papers/p1')
    expect(paperRoute(p('grading'))).toBe('/exam-grading/papers/p1')
  })
  it('失败的按失败阶段：识别失败进校对页，判分失败进结果页', () => {
    expect(paperRoute(p('failed', 'recognize'))).toBe('/exam-grading/papers/p1/check')
    expect(paperRoute(p('failed', 'grade'))).toBe('/exam-grading/papers/p1')
    expect(paperRoute(p('failed', null))).toBe('/exam-grading/papers/p1/check')
  })
})

describe('clampZoom 缩放范围 50% ~ 300%', () => {
  it('范围内原样，越界夹到边界', () => {
    expect(clampZoom(1)).toBe(1)
    expect(clampZoom(0.2)).toBe(0.5)
    expect(clampZoom(5)).toBe(3)
  })
  it('非法值回到 1', () => {
    expect(clampZoom(NaN)).toBe(1)
    expect(clampZoom(Infinity)).toBe(1)
  })
})

describe('stepPage 翻页', () => {
  const pages = [3, 5, 7]                          // 页号不一定连续（补传、重试后）
  it('前后翻页', () => {
    expect(stepPage(pages, 3, 1)).toBe(5)
    expect(stepPage(pages, 7, -1)).toBe(5)
  })
  it('到头尾不再动', () => {
    expect(stepPage(pages, 3, -1)).toBe(3)
    expect(stepPage(pages, 7, 1)).toBe(7)
  })
  it('当前页号不在列表里：回到第一页；空列表原样', () => {
    expect(stepPage(pages, 99, 1)).toBe(3)
    expect(stepPage([], 1, 1)).toBe(1)
  })
})

describe('filterQuestions 结果页筛选', () => {
  const q = (id: string, result: string | null, can = false) => ({ id, result, can_add_to_wrong_book: can }) as ExamQuestion
  const qs = [q('a', 'correct'), q('b', 'wrong', true), q('c', 'partial', true), q('d', 'blank', true), q('e', 'unjudged'), q('f', 'wrong')]
  const ids = (f: Parameters<typeof filterQuestions>[1]) => filterQuestions(qs, f).map((x) => x.id)
  it('全部', () => expect(ids('all')).toEqual(['a', 'b', 'c', 'd', 'e', 'f']))
  it('仅错题 = 错误 / 部分对 / 未作答', () => expect(ids('wrong')).toEqual(['b', 'c', 'd', 'f']))
  it('无法判定', () => expect(ids('unjudged')).toEqual(['e']))
  it('未入本 = 后端标了可入本的题', () => expect(ids('unbooked')).toEqual(['b', 'c', 'd']))
  it('未批改（result 为 null）的题只出现在「全部」里', () => {
    const pending = [q('x', null)]
    expect(filterQuestions(pending, 'all')).toHaveLength(1)
    expect(filterQuestions(pending, 'wrong')).toHaveLength(0)
  })
})

describe('canPartial 客观题不能判部分对', () => {
  it('客观题不可，解答题和未知题型可以', () => {
    expect(canPartial('SINGLE_CHOICE')).toBe(false)
    expect(canPartial('MULTIPLE_CHOICE')).toBe(false)
    expect(canPartial('TRUE_FALSE')).toBe(false)
    expect(canPartial('FILL_BLANK')).toBe(false)
    expect(canPartial('APPLICATION')).toBe(true)
    expect(canPartial(null)).toBe(true)
  })
})

describe('applyUpdate 改判 / 重判后原地更新', () => {
  const summary = (accuracy: number) => ({ question_count: 2, accuracy }) as PaperSummary
  const detail = { questions: [{ id: 'a', result: 'wrong' }, { id: 'b', result: 'correct' }], summary: summary(0.5) } as unknown as PaperDetail
  const resp = { question: { id: 'a', result: 'correct' }, summary: summary(1), warning: null } as unknown as QuestionUpdateResp
  it('替换对应题目和汇总，其它题不变，不改原对象', () => {
    const out = applyUpdate(detail, resp)
    expect(out.questions.map((x) => x.result)).toEqual(['correct', 'correct'])
    expect(out.questions[1]).toBe(detail.questions[1])
    expect(out.summary.accuracy).toBe(1)
    expect(detail.questions[0].result).toBe('wrong')
  })
  it('题目不在列表里时只更新汇总', () => {
    const other = { ...resp, question: { id: 'zzz', result: 'wrong' } } as unknown as QuestionUpdateResp
    expect(applyUpdate(detail, other).questions.map((x) => x.id)).toEqual(['a', 'b'])
  })
})

describe('importResultText 批量入本结果文案', () => {
  it('只列有的项', () => {
    expect(importResultText({ added: 5, skipped: 0, failed: [] })).toBe('新入本 5 题')
    expect(importResultText({ added: 5, skipped: 1, failed: [] })).toBe('新入本 5 题，已在错题本 1 题')
    expect(importResultText({ added: 3, skipped: 1, failed: [{ question_id: 'x', reason: 'r' }] })).toBe('新入本 3 题，已在错题本 1 题，1 题失败')
    expect(importResultText({ added: 0, skipped: 0, failed: [] })).toBe('没有需要入本的题')
  })
})

describe('页识别状态（每页独立）', () => {
  const pg = (no: number, status: string, extra: Partial<PaperPage> = {}) => ({ page_no: no, image_url: null, recognize_status: status, fail_reason: null, fail_detail: null, question_count: 0, ...extra }) as PaperPage

  it('recognizeProgress：各状态页数与进度（已识别 + 失败都算「处理完」）', () => {
    const p = recognizeProgress([pg(1, 'done'), pg(2, 'failed'), pg(3, 'running'), pg(4, 'pending'), pg(5, 'done')])
    expect(p).toEqual({ total: 5, done: 2, failed: 1, running: 1, pending: 1, finished: 3, percent: 60 })
  })
  it('recognizeProgress：空列表为 0%；全部完成为 100%', () => {
    expect(recognizeProgress([]).percent).toBe(0)
    expect(recognizeProgress([pg(1, 'done'), pg(2, 'done')]).percent).toBe(100)
  })

  it('pageLabel：每页的状态文案', () => {
    expect(pageLabel(pg(1, 'pending'))).toBe('等待中')
    expect(pageLabel(pg(1, 'running'))).toBe('识别中')
    expect(pageLabel(pg(1, 'done', { question_count: 8 }))).toBe('已识别 · 8 题')
    expect(pageLabel(pg(1, 'done', { question_count: 0 }))).toBe('已识别 · 没有题目')
    expect(pageLabel(pg(1, 'failed'))).toBe('识别失败')
  })

  it('failedPageNos：失败的页号，按页序', () => {
    expect(failedPageNos([pg(3, 'failed'), pg(1, 'done'), pg(2, 'failed')])).toEqual([2, 3])
    expect(failedPageNos([pg(1, 'done')])).toEqual([])
  })
})

describe('canRejudgeQuestion 是否显示「AI 重判」', () => {
  const q = (is_blank: boolean, has_figure: boolean) => ({ is_blank, has_figure }) as ExamQuestion
  it('普通题可以；未作答的题不行', () => {
    expect(canRejudgeQuestion(q(false, false), true)).toBe(true)
    expect(canRejudgeQuestion(q(false, false), false)).toBe(true)
    expect(canRejudgeQuestion(q(true, false), true)).toBe(false)
  })
  it('含图题：后台开着「带图判题」才可以（连同页图重判）', () => {
    expect(canRejudgeQuestion(q(false, true), true)).toBe(true)
    expect(canRejudgeQuestion(q(false, true), false)).toBe(false)
    expect(canRejudgeQuestion(q(true, true), true)).toBe(false)
  })
})

describe('displayLabels 题目编号：试卷原题号可靠就用原题号，否则用顺序号', () => {
  const q = (id: string, seq: number, no: string | null) => ({ id, seq_no: seq, paper_no: no }) as ExamQuestion
  it('每道题都有原题号且全卷不重复：显示试卷上的题号', () => {
    expect(displayLabels([q('a', 1, '1'), q('b', 2, '2'), q('c', 3, '5')])).toEqual({ a: '1', b: '2', c: '5' })
  })
  it('题号在不同大题里重新编号（出现重复）：用顺序号，避免两个「第 1 题」', () => {
    expect(displayLabels([q('a', 1, '1'), q('b', 2, '2'), q('c', 3, '1')])).toEqual({ a: '1', b: '2', c: '3' })
  })
  it('有题没读出题号：用顺序号', () => {
    expect(displayLabels([q('a', 1, '1'), q('b', 2, null)])).toEqual({ a: '1', b: '2' })
    expect(displayLabels([])).toEqual({})
  })
})

describe('groupBySection 按大题分组（保持顺序）', () => {
  const q = (id: string, sec: string | null) => ({ id, section_title: sec }) as ExamQuestion
  it('相邻同一大题的题放在一组', () => {
    const g = groupBySection([q('a', '一、选择题'), q('b', '一、选择题'), q('c', '二、填空题'), q('d', '二、填空题')])
    expect(g.map((x) => [x.title, x.items.map((i) => i.id)])).toEqual([['一、选择题', ['a', 'b']], ['二、填空题', ['c', 'd']]])
  })
  it('没有大题标题的题：标题为 null；全卷都没有时只有一组', () => {
    expect(groupBySection([q('a', null), q('b', null)]).map((x) => x.title)).toEqual([null])
    expect(groupBySection([q('a', null), q('b', '一、选择题')]).map((x) => x.title)).toEqual([null, '一、选择题'])
    expect(groupBySection([])).toEqual([])
  })
  it('不相邻的同名大题不合并（顺序以试卷为准）', () => {
    expect(groupBySection([q('a', '一、选择题'), q('b', '二、填空题'), q('c', '一、选择题')]).map((x) => x.title)).toEqual(['一、选择题', '二、填空题', '一、选择题'])
  })
})

describe('页序是否被调整过', () => {
  const pg = (no: number, up: number) => ({ page_no: no, upload_no: up }) as PaperPage
  it('upload_no 和 page_no 不同就是调整过', () => {
    expect(anyPageMoved([pg(1, 2), pg(2, 1)])).toBe(true)
    expect(anyPageMoved([pg(1, 1), pg(2, 2)])).toBe(false)
    expect(anyPageMoved([])).toBe(false)
  })
})

describe('题图重画：轮询与地址沿用', () => {
  const fq = (id: string, status: string | null, url: string | null = null) =>
    ({ id, figure: status ? { status, url, kind: 'geometry' } : null }) as unknown as ExamQuestion
  it('有题图在生成（pending）就要继续轮询，其它状态不用', () => {
    expect(hasPendingFigures([fq('a', 'ok', 'u'), fq('b', 'pending')])).toBe(true)
    expect(hasPendingFigures([fq('a', 'ok', 'u'), fq('b', 'failed'), fq('c', 'none'), fq('d', null)])).toBe(false)
    expect(hasPendingFigures([])).toBe(false)
  })
  it('轮询刷新时已成功的题图沿用原来的地址，避免图跟着重新加载', () => {
    const prev = [fq('a', 'ok', 'old-a'), fq('b', 'pending')]
    const next = [fq('a', 'ok', 'new-a'), fq('b', 'ok', 'new-b')]
    const out = keepFigureUrls(prev, next)
    expect(out[0].figure?.url).toBe('old-a')
    expect(out[1].figure?.url).toBe('new-b')                    // 刚生成好的用新地址
  })
  it('第一次加载、或没有可沿用的地址时原样返回', () => {
    const next = [fq('a', 'ok', 'new-a'), fq('b', null)]
    expect(keepFigureUrls(undefined, next)).toBe(next)
    expect(keepFigureUrls([fq('a', 'failed')], next)[0].figure?.url).toBe('new-a')
  })
})
