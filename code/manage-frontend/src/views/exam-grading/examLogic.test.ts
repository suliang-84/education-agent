import { describe, expect, it } from 'vitest'
import type { ExamQuestion, PaperDetail, PaperSummary, QuestionUpdateResp } from '@/types/examGrading'
import {
  applyUpdate, canPartial, canProofread, clampZoom, filterQuestions, fitSize, formatAccuracy, importResultText, isImageFile, isProcessing, moveItem, paperRoute, pickImages, pollInterval, stepPage, summaryText, wrongBookCandidates,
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
