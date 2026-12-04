/**
 * POST 方式的 SSE（EventSource 只支持 GET，不能带令牌和请求体，所以用 fetch 读流）。
 * 事件格式：`event: 名字\ndata: JSON\n\n`。signal 触发 abort 即中断读取（服务端据此停止生成）。
 */
export interface SseHandlers {
  onEvent: (event: string, data: any) => void   // eslint-disable-line @typescript-eslint/no-explicit-any
}

/** 把累积的文本切成完整事件；返回解析出的事件和剩余（不完整的）文本。纯函数，可单测 */
export function parseSseChunk(buffer: string): { events: { event: string; data: unknown }[]; rest: string } {
  const events: { event: string; data: unknown }[] = []
  const parts = buffer.split('\n\n')
  const rest = parts.pop() ?? ''
  for (const block of parts) {
    let event = 'message'
    const dataLines: string[] = []
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
    }
    if (!dataLines.length) continue
    try { events.push({ event, data: JSON.parse(dataLines.join('\n')) }) } catch { /* 忽略无法解析的块 */ }
  }
  return { events, rest }
}

export async function postSSE(url: string, body: unknown, token: string, h: SseHandlers, signal?: AbortSignal): Promise<void> {
  const resp = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}`, Accept: 'text/event-stream' },
    body: body === null ? undefined : JSON.stringify(body),
    signal,
  })
  if (!resp.ok || !resp.body) {
    let msg = '网络错误'
    try { msg = (await resp.json()).msg || msg } catch { /* 不是 JSON */ }
    h.onEvent('error', { message: msg, status: resp.status })
    return
  }
  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const { events, rest } = parseSseChunk(buf)
    buf = rest
    for (const e of events) h.onEvent(e.event, e.data)
  }
}
