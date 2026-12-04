import { describe, expect, it } from 'vitest'
import { renderMarkdown } from './miniMarkdown'

describe('renderMarkdown', () => {
  it('转义 HTML，不会执行学生 / 模型输出里的标签', () => {
    expect(renderMarkdown('<img src=x onerror=alert(1)>')).toBe('<p>&lt;img src=x onerror=alert(1)&gt;</p>')
  })
  it('粗体、行内代码、列表、换行', () => {
    expect(renderMarkdown('**先想想**：`x` 是什么？\n再看第二行')).toBe('<p><strong>先想想</strong>：<code>x</code> 是什么？<br>再看第二行</p>')
    expect(renderMarkdown('1. 一\n2. 二')).toBe('<ol><li>一</li><li>二</li></ol>')
    expect(renderMarkdown('- a\n- b')).toBe('<ul><li>a</li><li>b</li></ul>')
  })
  it('流式输出到一半的代码块（没有结束围栏）也能渲染', () => {
    expect(renderMarkdown('```\na = 1')).toBe('<pre><code>a = 1</code></pre>')
  })
})
