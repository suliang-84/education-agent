import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPoller } from './poller'

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

function setup(over: Partial<Parameters<typeof createPoller>[0]> = {}) {
  const state = { poll: true, hidden: false, calls: 0, fail: false }
  const fetch = vi.fn(async () => {
    state.calls++
    if (state.fail) throw new Error('net')
  })
  const onGiveUp = vi.fn()
  const p = createPoller({ fetch, shouldPoll: () => state.poll, intervalMs: 3000, isHidden: () => state.hidden, maxFailures: 3, onGiveUp, ...over })
  return { state, fetch, onGiveUp, p }
}

describe('createPoller', () => {
  it('refresh 拉一次，shouldPoll 为真时按间隔继续拉', async () => {
    const { p, fetch } = setup()
    await p.refresh()
    expect(fetch).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(3000)
    expect(fetch).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(3000)
    expect(fetch).toHaveBeenCalledTimes(3)
    p.stop()
  })

  it('shouldPoll 变为假之后不再继续', async () => {
    const { p, fetch, state } = setup()
    await p.refresh()
    state.poll = false
    await vi.advanceTimersByTimeAsync(3000)               // 这次还会拉（定时器已排好），拉完发现不用再轮询
    const n = fetch.mock.calls.length
    await vi.advanceTimersByTimeAsync(30000)
    expect(fetch).toHaveBeenCalledTimes(n)
  })

  it('一开始就不需要轮询：只拉一次', async () => {
    const { p, fetch, state } = setup()
    state.poll = false
    await p.refresh()
    await vi.advanceTimersByTimeAsync(30000)
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('请求没返回时不会重叠发起下一次', async () => {
    let resolve!: () => void
    const slow = vi.fn(() => new Promise<void>((r) => { resolve = r }))
    const { p } = setup({ fetch: slow })
    const first = p.refresh()
    await vi.advanceTimersByTimeAsync(10000)
    expect(slow).toHaveBeenCalledTimes(1)
    resolve()
    await first
    p.stop()
  })

  it('连续失败 3 次后放弃并通知，不再轮询', async () => {
    const { p, fetch, state, onGiveUp } = setup()
    state.fail = true
    await p.refresh()
    await vi.advanceTimersByTimeAsync(3000)
    await vi.advanceTimersByTimeAsync(3000)
    expect(fetch).toHaveBeenCalledTimes(3)
    expect(onGiveUp).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(30000)
    expect(fetch).toHaveBeenCalledTimes(3)
  })

  it('成功一次就清零失败计数', async () => {
    const { p, fetch, state, onGiveUp } = setup()
    state.fail = true
    await p.refresh()
    await vi.advanceTimersByTimeAsync(3000)               // 第 2 次失败
    state.fail = false
    await vi.advanceTimersByTimeAsync(3000)               // 成功，计数清零
    state.fail = true
    await vi.advanceTimersByTimeAsync(3000)
    await vi.advanceTimersByTimeAsync(3000)               // 又失败 2 次，仍未到 3
    expect(onGiveUp).not.toHaveBeenCalled()
    expect(fetch.mock.calls.length).toBeGreaterThanOrEqual(5)
    p.stop()
  })

  it('页面隐藏时暂停，回到前台立即补拉一次并恢复', async () => {
    const { p, fetch, state } = setup()
    await p.refresh()
    state.hidden = true
    p.visibilityChanged()
    await vi.advanceTimersByTimeAsync(30000)
    expect(fetch).toHaveBeenCalledTimes(1)
    state.hidden = false
    p.visibilityChanged()
    await vi.advanceTimersByTimeAsync(0)
    expect(fetch).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(3000)
    expect(fetch).toHaveBeenCalledTimes(3)
    p.stop()
  })

  it('stop 之后 refresh 和定时器都不再生效', async () => {
    const { p, fetch } = setup()
    await p.refresh()
    p.stop()
    await p.refresh()
    await vi.advanceTimersByTimeAsync(30000)
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})
