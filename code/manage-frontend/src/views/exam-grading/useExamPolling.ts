import { onBeforeUnmount, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { createPoller } from './poller'

/**
 * 页面轮询：挂载时先拉一次，之后 shouldPoll() 为真就按间隔继续拉；卸载时清定时器；
 * 页面隐藏暂停、回到前台补拉；连续失败 3 次后停止并提示。返回 refresh，操作之后手动刷新用。
 */
export function useExamPolling(fetchFn: () => Promise<void>, shouldPoll: () => boolean, intervalMs: number) {
  const poller = createPoller({
    fetch: fetchFn,
    shouldPoll,
    intervalMs,
    isHidden: () => document.hidden,
    onGiveUp: () => ElMessage.warning('网络不稳定，已暂停自动刷新，请手动刷新页面'),
  })
  const onVisible = () => poller.visibilityChanged()
  onMounted(() => {
    document.addEventListener('visibilitychange', onVisible)
    void poller.refresh()
  })
  onBeforeUnmount(() => {
    document.removeEventListener('visibilitychange', onVisible)
    poller.stop()
  })
  return { refresh: poller.refresh }
}
