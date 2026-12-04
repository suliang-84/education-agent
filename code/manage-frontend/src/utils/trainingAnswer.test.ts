import { describe, expect, it } from 'vitest'
import { answerMode, answerText, buildSubmit, emptyAnswer, restoreAnswer } from './trainingAnswer'
import type { TrainingQuestion } from '@/api/learning'

const q = (o: Partial<TrainingQuestion>): TrainingQuestion => ({ question_id: 1, question_index: 0, stem: 's', image_url: null, difficulty: 'basic', power_type: 'INSIGHT', ...o })

describe('训练作答', () => {
  it('题型 → 作答模式；选项拆不出来的选择题退回文本框', () => {
    expect(answerMode(q({ question_type: 'SINGLE_CHOICE', options: [{ key: 'A', text: 'a' }, { key: 'B', text: 'b' }] }))).toBe('single')
    expect(answerMode(q({ question_type: 'SINGLE_CHOICE', options: null }))).toBe('text')
    expect(answerMode(q({ question_type: 'FILL_BLANK', blank_count: 2 }))).toBe('fill')
    expect(answerMode(q({ question_type: 'TRUE_FALSE' }))).toBe('tf')
    expect(answerMode(q({ question_type: 'APPLICATION' }))).toBe('application')
  })
  it('提交内容：多选按字母排序、填空按空、应用题带最终答案；未作答为 undefined', () => {
    const m = emptyAnswer(); m.selected = ['C', 'A']
    expect(answerText('multi', m)).toBe('AC')
    const f = emptyAnswer(2); f.blanks = [' 3 ', '5']
    expect(buildSubmit('fill', f)).toEqual({ student_answer: '3；5', student_answers: ['3', '5'] })
    const a = emptyAnswer(); a.text = '先设 x'; a.final = 'x=2'
    expect(buildSubmit('application', a).student_answer).toBe('解题过程：先设 x\n最终答案：x=2')
    expect(buildSubmit('single', emptyAnswer()).student_answer).toBeUndefined()
  })
  it('已存文本能还原回作答状态', () => {
    const fq = q({ question_type: 'FILL_BLANK', blank_count: 2 })
    expect(restoreAnswer(fq, '3；5').blanks).toEqual(['3', '5'])
    const aq = q({ question_type: 'APPLICATION' })
    const r = restoreAnswer(aq, '解题过程：先设 x\n最终答案：x=2')
    expect(r.text).toBe('先设 x'); expect(r.final).toBe('x=2')
    expect(restoreAnswer(q({ question_type: 'MULTIPLE_CHOICE', options: [{ key: 'A', text: '' }, { key: 'B', text: '' }] }), 'AC').selected).toEqual(['A', 'C'])
  })
})
