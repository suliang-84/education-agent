/**
 * 轮询核心（纯逻辑，不依赖 Vue / 浏览器，可单测）：
 * 每次拉完再排下一次（不会重叠发请求）；shouldPoll 为假就不再排；页面隐藏暂停、回到前台立即补拉；连续失败达到上限就放弃并通知。
 */
export interface PollerOptions {
  fetch: () => Promise<void>
  /** 拉完之后是否还需要继续轮询（如试卷还在识别 / 判分中） */
  shouldPoll: () => boolean
  intervalMs: number
  isHidden?: () => boolean
  maxFailures?: number
  onGiveUp?: () => void
}

export function createPoller(o: PollerOptions) {
  const maxFailures = o.maxFailures ?? 3
  let timer: ReturnType<typeof setTimeout> | undefined
  let failures = 0
  let stopped = false

  function clear() {
    if (timer !== undefined) clearTimeout(timer)
    timer = undefined
  }

  function schedule() {
    clear()
    if (stopped || o.isHidden?.() || !o.shouldPoll()) return
    timer = setTimeout(() => void refresh(), o.intervalMs)
  }

  /** 立即拉一次（首次加载、手动刷新、操作后刷新都用它），拉完按需排下一次 */
  async function refresh(): Promise<void> {
    if (stopped) return
    clear()
    try {
      await o.fetch()
      failures = 0
    } catch {
      failures++              // 错误提示由请求拦截器统一弹出，这里只计数
      if (failures >= maxFailures) {
        stopped = true
        o.onGiveUp?.()
        return
      }
    }
    schedule()
  }

  function stop() {
    stopped = true
    clear()
  }

  /** 页面可见性变化：隐藏时暂停；回到前台时（还需要轮询的话）立即补拉 */
  function visibilityChanged() {
    if (stopped) return
    if (o.isHidden?.()) clear()
    else if (o.shouldPoll()) void refresh()
  }

  return { refresh, stop, visibilityChanged }
}
