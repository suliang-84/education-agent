import { describe, expect, it } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import ElementPlus from 'element-plus'
import ExamQuestionCard from './ExamQuestionCard.vue'
import type { ExamQuestion, QuestionFigure } from '@/types/examGrading'

/** 在 node 里用服务端渲染把题目卡片渲染成 HTML，检查题图的各种状态（不需要浏览器） */
async function render(figure: QuestionFigure | null, extra: Record<string, unknown> = {}, props: Record<string, unknown> = {}) {
  const q = {
    id: 'q1', seq_no: 1, page_no: 2, question_type: 'SINGLE_CHOICE', stem_text: '如图，求角', student_answer: 'B', is_blank: false, has_figure: !!figure,
    figure, needs_check: false, knowledge_points: [], unmapped_knowledge_points: [], result: null, ai_result: null, result_source: null,
    judge_confidence: null, reference_answer: null, analysis: null, wrong_reason: null, rejudge_left: 3, can_add_to_wrong_book: false, in_wrong_book: null, ...extra,
  } as unknown as ExamQuestion
  const app = createSSRApp(ExamQuestionCard, { q, ...props })
  app.use(ElementPlus)
  return renderToString(app)
}

describe('题目卡片：题图重画的展示', () => {
  it('不含图的题没有题图区域', async () => {
    expect(await render(null)).not.toContain('qcard__fig')
  })
  it('成功：显示重画图、「示意图」说明和查看原图入口', async () => {
    const html = await render({ status: 'ok', url: '/api/v1/files/a.png', kind: 'geometry' })
    expect(html).toContain('qcard__figimg')
    expect(html).toContain('示意图，以试卷原图为准')
    expect(html).toContain('查看原图')
    expect(html).not.toContain('暂未能还原')
  })
  it('生成中：显示占位文字，没有图和按钮', async () => {
    const html = await render({ status: 'pending', url: null, kind: null })
    expect(html).toContain('题图生成中')
    expect(html).not.toContain('qcard__figimg')
    expect(html).not.toContain('重新生成')
  })
  it('失败：提示暂未能还原，给出原图入口和重新生成', async () => {
    const html = await render({ status: 'failed', url: null, kind: null })
    expect(html).toContain('这张图暂未能还原，请查看试卷原图')
    expect(html).toContain('查看第 2 页原图')
    expect(html).toContain('重新生成')
  })
  it('没做过（老试卷）：给出「生成示意图」入口', async () => {
    expect(await render({ status: 'none', url: null, kind: null })).toContain('生成示意图')
  })
  it('后台关闭了题图重画：没做过的题不显示题图区域；失败的仍提示但不给重新生成按钮', async () => {
    expect(await render({ status: 'none', url: null, kind: null }, {}, { figureRedraw: false })).not.toContain('qcard__fig')
    const failed = await render({ status: 'failed', url: null, kind: null }, {}, { figureRedraw: false })
    expect(failed).toContain('暂未能还原')
    expect(failed).not.toContain('重新生成')
  })
  it('成功的图关闭开关后照常显示', async () => {
    expect(await render({ status: 'ok', url: '/x.png', kind: 'circuit' }, {}, { figureRedraw: false })).toContain('qcard__figimg')
  })
})
