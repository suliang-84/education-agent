import { describe, expect, it } from 'vitest'
import { parseSseChunk } from './sse'

describe('parseSseChunk', () => {
  it('切出完整事件，残缺的留到下一次', () => {
    const a = parseSseChunk('event: start\ndata: {}\n\nevent: delta\ndata: {"text":"你')
    expect(a.events).toEqual([{ event: 'start', data: {} }])
    const b = parseSseChunk(a.rest + '好"}\n\n')
    expect(b.events).toEqual([{ event: 'delta', data: { text: '你好' } }])
    expect(b.rest).toBe('')
  })
  it('忽略无法解析的块', () => {
    expect(parseSseChunk('event: x\ndata: not-json\n\n').events).toEqual([])
  })
})
