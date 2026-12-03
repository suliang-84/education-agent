import { describe, expect, it } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import ReviewSheet, { type SheetStatus } from './ReviewSheet.vue'

async function render(statuses: SheetStatus[], current: number) {
  return renderToString(createSSRApp(ReviewSheet, { statuses, current }))
}

describe('今日复习答题卡', () => {
  it('每题一格，题号从 1 开始，每格都是可点的按钮', async () => {
    const html = await render(['pending', 'pending', 'pending'], 0)
    expect((html.match(/<button/g) ?? []).length).toBe(3)
    for (const n of ['>1<', '>2<', '>3<']) expect(html).toContain(n)
  })
  it('颜色表示状态：答对 / 需再练 / 已在别处复习过 / 还没做', async () => {
    const html = await render(['correct', 'wrong', 'skipped', 'pending'], 3)
    expect(html).toContain('is-correct')
    expect(html).toContain('is-wrong')
    expect(html).toContain('is-skipped')
    expect(html).toContain('第 2 题，需要再练')
  })
  it('只有当前题带 is-cur，并标记 aria-current', async () => {
    const html = await render(['correct', 'pending', 'pending'], 1)
    expect((html.match(/is-cur/g) ?? []).length).toBe(1)
    expect((html.match(/aria-current="step"/g) ?? []).length).toBe(1)
  })
})
