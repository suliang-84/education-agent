/**
 * 极简 Markdown 渲染（AI 助教回复用）：标题、粗体 / 斜体、行内代码、代码块、有序 / 无序列表、引用、分隔线、换行。
 * 先整体转义 HTML 再加标签，所以输出是安全的，不需要额外净化。不支持表格 / 图片 / 链接（助教回复用不到）。
 */
const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

function inline(s: string): string {
  return esc(s)
    .replace(/`([^`\n]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>')
}

export function renderMarkdown(src: string): string {
  const lines = (src || '').replace(/\r\n/g, '\n').split('\n')
  const out: string[] = []
  let i = 0
  const para: string[] = []
  const flush = () => { if (para.length) { out.push(`<p>${para.map(inline).join('<br>')}</p>`); para.length = 0 } }
  while (i < lines.length) {
    const line = lines[i]
    if (/^```/.test(line)) {                       // 代码块（没写结束围栏时一直到文末，流式输出中途也能正常显示）
      flush()
      const buf: string[] = []
      i++
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++])
      i++
      out.push(`<pre><code>${esc(buf.join('\n'))}</code></pre>`)
      continue
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(line)
    if (h) { flush(); out.push(`<h${h[1].length + 2}>${inline(h[2])}</h${h[1].length + 2}>`); i++; continue }
    if (/^\s*([-*_]){3,}\s*$/.test(line)) { flush(); out.push('<hr>'); i++; continue }
    if (/^>\s?/.test(line)) {
      flush()
      const buf: string[] = []
      while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, ''))
      out.push(`<blockquote>${buf.map(inline).join('<br>')}</blockquote>`)
      continue
    }
    const ul = /^\s*[-*•]\s+(.*)$/.exec(line), ol = /^\s*(\d+)[.、)]\s+(.*)$/.exec(line)
    if (ul || ol) {
      flush()
      const tag = ul ? 'ul' : 'ol'
      const items: string[] = []
      while (i < lines.length) {
        const m = (ul ? /^\s*[-*•]\s+(.*)$/ : /^\s*\d+[.、)]\s+(.*)$/).exec(lines[i])
        if (!m) break
        items.push(`<li>${inline(m[1])}</li>`)
        i++
      }
      out.push(`<${tag}>${items.join('')}</${tag}>`)
      continue
    }
    if (!line.trim()) { flush(); i++; continue }
    para.push(line)
    i++
  }
  flush()
  return out.join('')
}
