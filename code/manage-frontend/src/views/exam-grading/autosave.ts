/**
 * 校对页自动保存（纯逻辑，不依赖 Vue / 浏览器，可单测）：
 * 每道题的修改合并成一个补丁，防抖 delayMs 后保存；保存串行进行（不并发）；保存过程中又有修改就在这一轮之后接着存；
 * 失败时保留补丁（状态 error），retry / flush 会重发，期间对同一题的新修改优先。
 */
export type SaveState = 'saving' | 'saved' | 'error'

export interface AutoSaverOptions<P extends Record<string, unknown>> {
  save: (qid: string, patch: P) => Promise<unknown>
  delayMs?: number
  onState?: (s: SaveState) => void
}

export function createAutoSaver<P extends Record<string, unknown> = Record<string, unknown>>(o: AutoSaverOptions<P>) {
  const delay = o.delayMs ?? 800
  const dirty = new Map<string, P>()
  let timer: ReturnType<typeof setTimeout> | undefined
  let running: Promise<boolean> | null = null

  function clearTimer() {
    if (timer !== undefined) clearTimeout(timer)
    timer = undefined
  }

  /** 记一次修改：同一题的字段合并（后改的覆盖先改的），重新计时 */
  function push(qid: string, patch: P) {
    dirty.set(qid, { ...(dirty.get(qid) ?? {}), ...patch } as P)
    o.onState?.('saving')
    clearTimer()
    timer = setTimeout(() => { timer = undefined; void run() }, delay)
  }

  /** 立即保存所有待存的修改并等待完成；全部成功返回 true。没有待存内容直接返回 true */
  function run(): Promise<boolean> {
    clearTimer()
    if (running) return running.then(() => (dirty.size ? run() : true))
    if (!dirty.size) return Promise.resolve(true)
    running = (async () => {
      let ok = true
      while (dirty.size && ok) {
        const batch = [...dirty]
        dirty.clear()
        for (const [qid, patch] of batch) {
          try {
            await o.save(qid, patch)
          } catch {
            ok = false
            dirty.set(qid, { ...patch, ...(dirty.get(qid) ?? {}) } as P)      // 失败的补丁放回去，保存期间的新修改优先
          }
        }
      }
      running = null
      o.onState?.(ok ? 'saved' : 'error')
      return ok
    })()
    return running
  }

  return { push, flush: run, retry: run, pending: () => dirty.size }
}
