import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createAutoSaver, type SaveState } from './autosave'

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

function setup(fail = { on: false }) {
  const calls: [string, Record<string, unknown>][] = []
  const save = vi.fn(async (qid: string, patch: Record<string, unknown>) => {
    calls.push([qid, patch])
    if (fail.on) throw new Error('net')
  })
  const states: SaveState[] = []
  const s = createAutoSaver({ save, delayMs: 800, onState: (st) => states.push(st) })
  return { s, save, calls, states, fail }
}

describe('createAutoSaver', () => {
  it('防抖：800ms 内的多次修改合并成一次保存（同一题的字段合并）', async () => {
    const { s, calls } = setup()
    s.push('q1', { stem_text: 'a' })
    await vi.advanceTimersByTimeAsync(500)
    s.push('q1', { student_answer: 'B' })
    await vi.advanceTimersByTimeAsync(799)
    expect(calls).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(1)
    expect(calls).toEqual([['q1', { stem_text: 'a', student_answer: 'B' }]])
  })

  it('同一题后改的字段覆盖先改的', async () => {
    const { s, calls } = setup()
    s.push('q1', { stem_text: 'a' })
    s.push('q1', { stem_text: 'ab' })
    await vi.advanceTimersByTimeAsync(800)
    expect(calls).toEqual([['q1', { stem_text: 'ab' }]])
  })

  it('不同题各保存各的', async () => {
    const { s, calls } = setup()
    s.push('q1', { stem_text: 'a' })
    s.push('q2', { question_type: 'FILL_BLANK' })
    await vi.advanceTimersByTimeAsync(800)
    expect(calls).toEqual([['q1', { stem_text: 'a' }], ['q2', { question_type: 'FILL_BLANK' }]])
  })

  it('状态：有修改时是「保存中」，保存完是「已保存」', async () => {
    const { s, states } = setup()
    s.push('q1', { stem_text: 'a' })
    expect(states).toEqual(['saving'])
    await vi.advanceTimersByTimeAsync(800)
    expect(states).toEqual(['saving', 'saved'])
    expect(s.pending()).toBe(0)
  })

  it('flush 立即保存并等待完成；没有待存内容时直接返回 true 且不调用接口', async () => {
    const { s, save, calls } = setup()
    expect(await s.flush()).toBe(true)
    expect(save).not.toHaveBeenCalled()
    s.push('q1', { stem_text: 'a' })
    expect(await s.flush()).toBe(true)
    expect(calls).toEqual([['q1', { stem_text: 'a' }]])
    await vi.advanceTimersByTimeAsync(2000)                 // 定时器已被取消，不会重复保存
    expect(calls).toHaveLength(1)
  })

  it('保存失败：状态 error，修改保留；retry 重发相同内容并成功', async () => {
    const { s, calls, states, fail } = setup({ on: true })
    s.push('q1', { stem_text: 'a' })
    await vi.advanceTimersByTimeAsync(800)
    expect(states.at(-1)).toBe('error')
    expect(s.pending()).toBe(1)
    fail.on = false
    expect(await s.retry()).toBe(true)
    expect(calls.at(-1)).toEqual(['q1', { stem_text: 'a' }])
    expect(states.at(-1)).toBe('saved')
    expect(s.pending()).toBe(0)
  })

  it('失败后又改了同一题：重试时发合并后的内容（新值优先）', async () => {
    const { s, calls, fail } = setup({ on: true })
    s.push('q1', { stem_text: 'a', student_answer: 'A' })
    await vi.advanceTimersByTimeAsync(800)
    s.push('q1', { stem_text: 'ab' })
    fail.on = false
    await s.flush()
    expect(calls.at(-1)).toEqual(['q1', { stem_text: 'ab', student_answer: 'A' }])
  })

  it('保存过程中又有新修改：等这一轮结束后再保存，不丢', async () => {
    let release!: () => void
    const calls: Record<string, unknown>[] = []
    const save = vi.fn((_: string, patch: Record<string, unknown>) => { calls.push(patch); return new Promise<void>((r) => { release = r }) })
    const s = createAutoSaver({ save, delayMs: 800 })
    s.push('q1', { stem_text: 'a' })
    await vi.advanceTimersByTimeAsync(800)
    expect(calls).toHaveLength(1)
    s.push('q1', { stem_text: 'ab' })                       // 第一次还没返回
    await vi.advanceTimersByTimeAsync(800)
    expect(calls).toHaveLength(1)                           // 串行：不并发保存
    release()
    await vi.advanceTimersByTimeAsync(0)
    expect(calls).toHaveLength(2)
    expect(calls[1]).toEqual({ stem_text: 'ab' })
    release()
    await vi.advanceTimersByTimeAsync(0)
    expect(s.pending()).toBe(0)
  })
})
