<template>
  <div class="page-root asst-page">
    <section class="surface asst" :class="{ 'is-fresh': isFresh && !loading && !loadFailed }">
      <!-- 轻顶栏：助教身份 + 状态（没有分隔线，和画布融为一体） -->
      <header class="asst__hd">
        <span class="asst__brand"><SvgIcon name="sparkle" :size="17" />AI 助教</span>
        <span class="asst__state" :class="{ 'is-busy': busy, 'is-quiet': silence }"><i />{{ busy ? '正在回复…' : silence ? '安静陪伴中' : '随时提问' }}</span>
      </header>

      <!-- 对话区 -->
      <div v-show="!(isFresh && !loading && !loadFailed)" class="asst__wrap">
        <div ref="scrollEl" class="asst__scroll" @scroll="onScroll">
          <div class="asst__col asst__list">
            <div v-if="loading" class="asst__state-box"><el-skeleton :rows="3" animated /></div>
            <div v-else-if="loadFailed" class="asst__state-box"><span class="wb-muted">助教暂时连不上</span><button type="button" class="wb-link" @click="init">重试</button></div>
            <template v-else>
              <button v-if="hasMore" type="button" class="asst__more" :disabled="loadingMore" @click="loadMore">{{ loadingMore ? '加载中…' : '加载更早的消息' }}</button>
              <template v-for="(m, i) in messages" :key="m.message_id">
                <div v-if="showDivider(i)" class="divider"><span>{{ dayLabel(m.created_at) }}</span></div>
                <div class="msg" :class="[m.role === 'student' ? 'msg--me' : 'msg--ai', { 'is-last': m.message_id === lastAiId }]">
                  <template v-if="m.role === 'student'">
                    <div class="me">
                      <el-image v-if="m.image_url" :src="assetUrl(m.image_url)" :preview-src-list="[assetUrl(m.image_url)]" preview-teleported fit="cover" class="me__img" />
                      <div v-if="m.content" class="me__b">{{ m.content }}</div>
                    </div>
                  </template>
                  <template v-else>
                    <div class="asst__av"><SvgIcon name="sparkle" :size="14" /></div>
                    <div class="ai__body">
                      <div v-if="think(m)" class="think" :class="{ 'is-live': isThinking(m) }">
                        <button type="button" class="think__h" @click="toggleThink(m.message_id)">
                          <span v-if="isThinking(m)" class="think__dot" />
                          <span>{{ isThinking(m) ? '正在思考…' : `已思考${thinkSecs[m.message_id] ? `（用时 ${thinkSecs[m.message_id]} 秒）` : ''}` }}</span>
                          <SvgIcon name="chevron_down" :size="14" class="think__arrow" :class="{ 'is-open': thinkOpen(m) }" />
                        </button>
                        <div v-show="thinkOpen(m)" class="think__b">{{ think(m) }}</div>
                      </div>
                      <div v-if="m.is_aha_trigger" class="aha"><span class="aha__t">✨ 理解突破</span><div class="md" v-html="renderMarkdown(m.content)" /></div>
                      <div v-else-if="m.content || !isLive(m)" class="md" :class="{ 'is-typing': isLive(m) && !isThinking(m) }" v-html="renderMarkdown(m.content)" />
                      <div v-else-if="isLive(m) && !think(m)" class="wait"><i /><i /><i /></div>
                      <div v-if="!isLive(m)" class="acts">
                        <button type="button" class="act" title="复制" @click="copy(m)"><SvgIcon name="copy" :size="15" /></button>
                        <button v-if="canRegen(m)" type="button" class="act" title="换一种方式讲" :disabled="busy" @click="regenerate(m)"><SvgIcon name="refresh" :size="15" /></button>
                        <button type="button" class="act" :class="{ 'is-on': m.rating === 'like' }" title="有帮助" @click="rate(m, 'like')"><SvgIcon name="thumb_up" :size="15" /></button>
                        <button type="button" class="act" :class="{ 'is-on is-bad': m.rating === 'dislike' }" title="没帮助" @click="rate(m, 'dislike')"><SvgIcon name="thumb_down" :size="15" /></button>
                      </div>
                    </div>
                  </template>
                </div>
              </template>
            </template>
          </div>
        </div>
        <button v-show="!atBottom" type="button" class="asst__down" title="回到底部" @click="toBottom(true)"><SvgIcon name="chevron_down" :size="18" /></button>
      </div>

      <!-- 欢迎页：问候 + 居中的输入框 + 快捷提问（输入框和对话态是同一个，只是位置不同，同 DeepSeek 首页） -->
      <div v-if="isFresh && !loading && !loadFailed" class="hero">
        <div class="hero__logo"><SvgIcon name="sparkle" :size="26" /></div>
        <h2 class="hero__h">今天想弄懂什么？</h2>
        <p class="hero__p">{{ messages[0]?.content }}</p>
      </div>

      <!-- 输入区 -->
      <div class="asst__dock">
        <div class="asst__col">
          <div v-if="silence" class="silence"><SvgIcon name="pause" :size="14" /><span>你说想自己想一想，助教先不打扰你</span><button type="button" class="wb-link" @click="resume">点击恢复</button></div>
          <div v-if="chips.length" class="chips"><button v-for="c in chips" :key="c" type="button" class="chip" @click="send(c)"><SvgIcon name="sparkle" :size="13" />{{ c }}</button></div>
          <div class="box" :class="{ 'is-focus': focused }">
            <div v-if="pendingImage" class="box__img"><img :src="pendingImage.local" alt="待发送的图片" /><button type="button" title="移除" @click="pendingImage = null"><SvgIcon name="close_circle" :size="16" /></button></div>
            <textarea ref="inputEl" v-model="input" class="box__ta" rows="1" :maxlength="MAX_LEN" :disabled="loading || loadFailed" placeholder="问问助教，比如：这道题我卡在第二步了……"
              @focus="focused = true" @blur="focused = false" @input="autoGrow" @keydown.enter.exact.prevent="send()" />
            <div class="box__bar">
              <button type="button" class="box__pill" title="添加图片（拍题 / 截图）" :disabled="uploading || busy" @click="fileEl?.click()"><SvgIcon name="image" :size="15" />{{ uploading ? '上传中…' : '图片' }}</button>
              <input ref="fileEl" type="file" accept="image/jpeg,image/png,image/webp" class="box__file" @change="onPick" />
              <span class="wb-sp" />
              <span v-if="input.length > MAX_LEN * 0.8" class="box__cnt wb-mono" :class="{ 'is-over': input.length >= MAX_LEN }">{{ input.length }}/{{ MAX_LEN }}</span>
              <button v-if="busy" type="button" class="box__send is-stop" title="停止生成" @click="stop"><SvgIcon name="stop" :size="13" /></button>
              <button v-else type="button" class="box__send" :disabled="!canSend" title="发送（Enter）" @click="send()"><SvgIcon name="arrow_up" :size="17" /></button>
            </div>
          </div>
          <p class="asst__tip">Enter 发送 · Shift + Enter 换行 · 回答由 AI 生成，重要结论请和老师或教材核对</p>
        </div>
      </div>

      <!-- 欢迎页的快捷提问：输入框下方的一排胶囊 -->
      <div v-if="isFresh && !loading && !loadFailed && suggestions.length" class="sugs">
        <button v-for="(s, i) in suggestions" :key="s" type="button" class="sug" @click="send(s)"><SvgIcon :name="SUG_ICONS[i % SUG_ICONS.length]" :size="15" />{{ s }}</button>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { assistantApi, type ChatMessage } from '@/api/learning'
import { compressImage } from '@/utils/compressImage'
import { renderMarkdown } from '@/utils/miniMarkdown'
import dayjs from 'dayjs'
import '@/views/wrong-book/wrongBook.css'

const MAX_LEN = 500
const SUG_ICONS = ['target', 'repeat', 'book', 'sparkle']
const assetUrl = (p: string) => (p.startsWith('http') ? p : p)       // /uploads/... 由 vite / 网关代理到后端

/** 界面里的消息：服务端字段 + 本地的「正在生成」状态 */
type Msg = ChatMessage & { live?: boolean }
const sessionId = ref('')
const messages = ref<Msg[]>([])
const loading = ref(true), loadFailed = ref(false)
const hasMore = ref(false), loadingMore = ref(false)
const suggestions = ref<string[]>([])
const silence = ref(false)
const input = ref('')
const focused = ref(false)
const uploading = ref(false)
const pendingImage = ref<{ local: string; remote: string } | null>(null)
const scrollEl = ref<HTMLElement>(), inputEl = ref<HTMLTextAreaElement>(), fileEl = ref<HTMLInputElement>()
const atBottom = ref(true)

// ── 展示辅助：日期分隔、最后一条助教消息、输入框上方的快捷追问 ──
function dayLabel(iso: string): string {
  const d = dayjs(iso), now = dayjs()
  if (d.isSame(now, 'day')) return `今天 ${d.format('HH:mm')}`
  if (d.isSame(now.subtract(1, 'day'), 'day')) return `昨天 ${d.format('HH:mm')}`
  return d.format(d.isSame(now, 'year') ? 'M月D日 HH:mm' : 'YYYY年M月D日 HH:mm')
}
const showDivider = (i: number) => i === 0 || !dayjs(messages.value[i].created_at).isSame(dayjs(messages.value[i - 1].created_at), 'day')
const lastAiId = computed(() => [...messages.value].reverse().find((m) => m.role === 'assistant')?.message_id ?? null)
const chips = computed(() => (!busy.value && !isFresh.value && messages.value.at(-1)?.role === 'assistant' ? suggestions.value.slice(0, 3) : []))

const isFresh = computed(() => messages.value.length <= 1 && messages.value.every((m) => m.role === 'assistant'))
const busy = ref(false)                                                 // 正在生成回复（含重新生成）
const canSend = computed(() => !busy.value && !loading.value && (!!input.value.trim() || !!pendingImage.value))

// ── 滚动 ──
const nearBottom = () => !!scrollEl.value && scrollEl.value.scrollHeight - scrollEl.value.scrollTop - scrollEl.value.clientHeight < 80
function toBottom(smooth = false) { nextTick(() => { const el = scrollEl.value; if (el) el.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' }) }) }
function onScroll() {
  atBottom.value = nearBottom()
  if (scrollEl.value && scrollEl.value.scrollTop < 40 && hasMore.value && !loadingMore.value && !busy.value) loadMore()
}
// 生成过程中：用户停在底部就跟着滚；往上翻了就不打扰
const follow = () => { if (atBottom.value) toBottom() }

// ── 加载 ──
async function init() {
  loading.value = true; loadFailed.value = false
  try {
    const s = await assistantApi.session()
    sessionId.value = s.session_id; silence.value = s.silence
    const r = await assistantApi.messages(s.session_id)
    messages.value = r.messages; hasMore.value = r.has_more
    assistantApi.suggestions().then((x) => { suggestions.value = x.suggestions }).catch(() => { /* 没有快捷提问也能用 */ })
    await nextTick(); toBottom()
  } catch { loadFailed.value = true } finally { loading.value = false }
}
async function loadMore() {
  const first = messages.value[0]
  if (!first || loadingMore.value) return
  loadingMore.value = true
  const el = scrollEl.value, prevH = el?.scrollHeight ?? 0
  try {
    const r = await assistantApi.messages(sessionId.value, first.message_id)
    messages.value = [...r.messages, ...messages.value]; hasMore.value = r.has_more
    await nextTick(); if (el) el.scrollTop = el.scrollHeight - prevH          // 保持阅读位置
  } catch { /* 已提示 */ } finally { loadingMore.value = false }
}
async function reloadLatest() {
  try { const r = await assistantApi.messages(sessionId.value); messages.value = r.messages; hasMore.value = r.has_more } catch { /* 保持现状 */ }
}

// ── 思考过程 ──
const reasoning = reactive<Record<number, string>>({})                  // 本次生成的思考文字（历史消息不保存）
const thinkSecs = reactive<Record<number, number>>({})
const thinkExpanded = reactive<Record<number, boolean | undefined>>({})
const thinkStart: Record<number, number> = {}
const think = (m: Msg) => reasoning[m.message_id] || ''
const isLive = (m: Msg) => !!m.live
const isThinking = (m: Msg) => isLive(m) && !!think(m) && !m.content
const thinkOpen = (m: Msg) => thinkExpanded[m.message_id] ?? isThinking(m)           // 思考中默认展开，答案开始输出后自动收起；用户点过就听用户的
const toggleThink = (id: number) => { const m = messages.value.find((x) => x.message_id === id); thinkExpanded[id] = !(thinkExpanded[id] ?? (m ? isThinking(m) : false)) }

// ── 发送 / 流式 ──
let abort: AbortController | null = null
let tempId = -1
async function send(text?: string) {
  const content = (text ?? input.value).trim()
  if (busy.value || loading.value || (!content && !pendingImage.value)) return
  const img = pendingImage.value
  const stuId = tempId--, aiId = tempId--
  messages.value.push({ message_id: stuId, role: 'student', content, image_url: img?.remote ?? null, is_aha_trigger: false, created_at: new Date().toISOString() })
  messages.value.push({ message_id: aiId, role: 'assistant', content: '', is_aha_trigger: false, created_at: new Date().toISOString(), live: true })
  if (text === undefined) { input.value = ''; autoGrow() }
  pendingImage.value = null
  atBottom.value = true; toBottom(true)
  await stream((h, sig) => assistantApi.streamMessage({ session_id: sessionId.value, content, image_url: img?.remote }, h, sig), aiId, () => {
    // 失败：撤掉这一轮，把输入放回输入框（图片已经上传过，保留）
    messages.value = messages.value.filter((m) => m.message_id !== stuId && m.message_id !== aiId)
    if (text === undefined) input.value = content
    if (img) pendingImage.value = img
  }, stuId)
}

async function regenerate(m: Msg) {
  if (busy.value) return
  const old = { content: m.content, rating: m.rating }
  m.content = ''; m.rating = null; m.live = true; delete reasoning[m.message_id]
  await stream((h, sig) => assistantApi.streamRegenerate(sessionId.value, m.message_id, h, sig), m.message_id, () => { m.content = old.content; m.rating = old.rating; m.live = false }, null)
}

/** 通用的流式收发：start / thinking / delta / done / error */
async function stream(run: (h: { onEvent: (e: string, d: any) => void }, sig: AbortSignal) => Promise<void>, aiId: number, onFail: () => void, stuId: number | null) { // eslint-disable-line @typescript-eslint/no-explicit-any
  busy.value = true
  abort = new AbortController()
  let failed = false, stopped = false
  const target = () => messages.value.find((x) => x.message_id === aiId)
  try {
    await run({
      onEvent: (event, d) => {
        const m = target()
        if (event === 'thinking' && m) { if (!thinkStart[aiId]) thinkStart[aiId] = Date.now(); reasoning[aiId] = (reasoning[aiId] ?? '') + d.text; follow() }
        else if (event === 'delta' && m) {
          if (thinkStart[aiId] && !thinkSecs[aiId]) thinkSecs[aiId] = Math.max(1, Math.round((Date.now() - thinkStart[aiId]) / 1000))
          m.content += d.text; follow()
        } else if (event === 'done' && m) {
          const reasoningText = reasoning[aiId] || d.reasoning || ''
          const real: Msg = { ...d, live: false }
          if (stuId !== null) { const s = messages.value.find((x) => x.message_id === stuId); if (s) s.message_id = d.student_message_id }
          if (reasoningText) { reasoning[d.message_id] = reasoningText; if (thinkSecs[aiId]) thinkSecs[d.message_id] = thinkSecs[aiId] }
          Object.assign(m, real)
          silence.value = !!d.silence
          follow()
        } else if (event === 'error') { failed = true; ElMessage.error(d.message || 'AI 暂时无法回复，请稍后重试') }
      },
    }, abort.signal)
  } catch (e) {
    if ((e as Error).name === 'AbortError') stopped = true
    else { failed = true; ElMessage.error('网络中断了，请重试') }
  } finally {
    busy.value = false; abort = null
    const m = target()
    if (m) m.live = false
    if (failed) onFail()
    else if (stopped) { setTimeout(reloadLatest, 700) }          // 后端会把已生成的部分存下来，稍等再同步一次
  }
}
function stop() { abort?.abort() }

// ── 消息操作 ──
const canRegen = (m: Msg) => !m.is_aha_trigger && m.message_id > 0 && messages.value.findIndex((x) => x.message_id === m.message_id) > 0 && !busy.value
async function copy(m: Msg) {
  try { await navigator.clipboard.writeText(m.content); ElMessage.success('已复制') } catch { ElMessage.error('复制失败，请手动选中文字复制') }
}
async function rate(m: Msg, r: 'like' | 'dislike') {
  if (m.message_id < 0 || m.rating === r) return
  const old = m.rating ?? null; m.rating = r
  try { await assistantApi.rate(m.message_id, r) } catch { m.rating = old }
}
async function resume() { try { await assistantApi.resumeSilence(sessionId.value); silence.value = false } catch { /* 已提示 */ } }

// ── 输入框 ──
function autoGrow() { const el = inputEl.value; if (!el) return; el.style.height = 'auto'; el.style.height = `${Math.min(el.scrollHeight, 180)}px` }
async function onPick(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]; (e.target as HTMLInputElement).value = ''
  if (!f) return
  uploading.value = true
  try {
    const small = await compressImage(f, 1600, 0.85)
    const b64 = await new Promise<string>((res, rej) => { const r = new FileReader(); r.onload = () => res(String(r.result).split(',')[1] ?? ''); r.onerror = () => rej(new Error('读取失败')); r.readAsDataURL(small) })
    const { image_url } = await assistantApi.uploadImage(b64, small.type || 'image/jpeg')
    pendingImage.value = { local: URL.createObjectURL(small), remote: image_url }
  } catch (err) { if (err instanceof Error && err.message) ElMessage.error(err.message) } finally { uploading.value = false }
}

onMounted(init)
onBeforeUnmount(() => {
  abort?.abort()
  if (sessionId.value) assistantApi.digest().catch(() => { /* 静默 */ })       // 离开助教页：通知服务端按需更新摘要和个人洞察
})
</script>

<style scoped>
.asst-page { display: flex; flex-direction: column; }
.asst { position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; padding: 0; overflow: hidden; }

/* 轻顶栏 */
.asst__hd { display: flex; align-items: center; justify-content: space-between; padding: 14px 24px 4px; flex-shrink: 0; }
.asst__brand { display: inline-flex; align-items: center; gap: 8px; font-size: 14.5px; font-weight: 700; color: var(--text-1); }
.asst__brand :deep(.svg-icon) { color: var(--indigo); }
.asst__state { display: inline-flex; align-items: center; gap: 7px; font-size: 12.5px; color: var(--text-3); }
.asst__state i { width: 7px; height: 7px; border-radius: 50%; background: var(--green); }
.asst__state.is-busy { color: var(--indigo); } .asst__state.is-busy i { background: var(--indigo); animation: wait 1.2s ease-in-out infinite; }
.asst__state.is-quiet i { background: var(--amber); }

/* 对话区 */
.asst__wrap { position: relative; flex: 1; min-height: 0; }
.asst__scroll { height: 100%; overflow-y: auto; }
.asst__col { max-width: 760px; margin: 0 auto; padding: 0 24px; width: 100%; }
.asst__list { padding-top: 18px; padding-bottom: 28px; display: flex; flex-direction: column; gap: 26px; }
.asst__state-box { display: flex; align-items: center; justify-content: center; gap: 12px; padding: 60px 0; }
.asst__more { align-self: center; padding: 4px 14px; border: 0; border-radius: 9999px; background: color-mix(in srgb, var(--text-3) 12%, transparent); font: inherit; font-size: 12.5px; color: var(--text-2); cursor: pointer; }
.asst__more:hover { color: var(--indigo); }
.asst__down { position: absolute; right: 28px; bottom: 12px; display: grid; place-items: center; width: 34px; height: 34px; border: 1px solid var(--border-hover); border-radius: 50%; background: var(--bg-surface); color: var(--text-2); box-shadow: var(--shadow-md); cursor: pointer; }
.asst__down:hover { color: var(--indigo); }
.divider { text-align: center; font-size: 12px; color: var(--text-3); }
.divider span { padding: 2px 12px; border-radius: 9999px; background: color-mix(in srgb, var(--text-3) 10%, transparent); }

/* 消息 */
.msg { display: flex; gap: 12px; }
.msg--me { justify-content: flex-end; }
.me { display: flex; flex-direction: column; align-items: flex-end; gap: 8px; max-width: 78%; }
.me__b { padding: 10px 18px; border-radius: 20px 20px 6px 20px; font-size: 15px; line-height: 1.75; white-space: pre-wrap; word-break: break-word; color: var(--text-1); background: color-mix(in srgb, var(--text-3) 14%, transparent); }
.me__img { width: 190px; height: 136px; border-radius: 14px; overflow: hidden; }
.asst__av { flex-shrink: 0; display: grid; place-items: center; width: 28px; height: 28px; margin-top: 3px; border-radius: 50%; color: var(--indigo); background: color-mix(in srgb, var(--indigo) 11%, transparent); }
.ai__body { flex: 1; min-width: 0; }
.md { font-size: 15px; line-height: 1.95; color: var(--text-1); word-break: break-word; }
.md :deep(p) { margin: 0 0 12px; } .md :deep(p:last-child) { margin-bottom: 0; }
.md :deep(ul), .md :deep(ol) { margin: 0 0 12px; padding-left: 22px; }
.md :deep(li) { margin: 4px 0; }
.md :deep(h3), .md :deep(h4), .md :deep(h5) { margin: 16px 0 8px; font-size: 15.5px; font-weight: 700; }
.md :deep(strong) { font-weight: 700; }
.md :deep(code) { padding: 1px 6px; border-radius: 5px; font-size: 13.5px; background: color-mix(in srgb, var(--text-3) 14%, transparent); }
.md :deep(pre) { margin: 0 0 12px; padding: 12px 16px; overflow: auto; border-radius: 10px; background: color-mix(in srgb, var(--text-3) 12%, transparent); }
.md :deep(pre code) { padding: 0; background: transparent; }
.md :deep(blockquote) { margin: 0 0 12px; padding: 2px 14px; border-left: 3px solid var(--indigo); color: var(--text-2); }
.md.is-typing::after { content: ''; display: inline-block; width: 7px; height: 16px; margin-left: 2px; vertical-align: -3px; border-radius: 2px; background: var(--indigo); animation: caret 1s steps(2) infinite; }
@keyframes caret { 50% { opacity: 0; } }
.wait { display: inline-flex; gap: 5px; padding: 12px 0; }
.wait i { width: 7px; height: 7px; border-radius: 50%; background: var(--text-3); animation: wait 1.2s ease-in-out infinite; }
.wait i:nth-child(2) { animation-delay: 0.15s; } .wait i:nth-child(3) { animation-delay: 0.3s; }
@keyframes wait { 0%, 80%, 100% { opacity: 0.25; transform: scale(0.85); } 40% { opacity: 1; transform: scale(1); } }
.aha { padding: 12px 16px; border-radius: 12px; background: color-mix(in srgb, var(--amber) 10%, transparent); }
.aha__t { display: block; margin-bottom: 4px; font-size: 12.5px; font-weight: 700; color: var(--amber); }

/* 思考过程：像 DeepSeek，一行文字 + 折叠内容，不做按钮样式 */
.think { margin-bottom: 8px; }
.think__h { display: inline-flex; align-items: center; gap: 6px; padding: 2px 0; border: 0; background: transparent; font: inherit; font-size: 13px; color: var(--text-3); cursor: pointer; }
.think__h:hover { color: var(--text-1); }
.think__dot { width: 8px; height: 8px; border-radius: 50%; background: var(--indigo); animation: wait 1.2s ease-in-out infinite; }
.think__arrow { transition: transform 0.15s; } .think__arrow.is-open { transform: rotate(180deg); }
.think__b { margin-top: 6px; padding: 2px 0 2px 14px; border-left: 2px solid var(--border-strong); font-size: 13.5px; line-height: 1.9; color: var(--text-3); white-space: pre-wrap; word-break: break-word; }

/* 操作：只有图标，最后一条常显，其余悬停显示 */
.acts { display: flex; align-items: center; gap: 2px; margin-top: 8px; margin-left: -7px; opacity: 0; transition: opacity 0.15s; }
.msg:hover .acts, .msg.is-last .acts { opacity: 1; }
.act { display: grid; place-items: center; width: 30px; height: 28px; padding: 0; border: 0; border-radius: 8px; background: transparent; color: var(--text-3); cursor: pointer; transition: background 0.15s, color 0.15s; }
.act:hover:not(:disabled) { background: color-mix(in srgb, var(--text-3) 14%, transparent); color: var(--text-1); }
.act.is-on { color: var(--indigo); } .act.is-on.is-bad { color: var(--red); }
.act:disabled { opacity: 0.4; cursor: not-allowed; }

/* 输入区 */
.asst__dock { flex-shrink: 0; padding: 6px 0 12px; }
.silence { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; padding: 7px 14px; border-radius: 10px; font-size: 12.5px; color: var(--text-2); background: color-mix(in srgb, var(--amber) 10%, transparent); }
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.chip { display: inline-flex; align-items: center; gap: 6px; max-width: 100%; padding: 5px 13px; border: 0; border-radius: 9999px; background: color-mix(in srgb, var(--indigo) 9%, transparent); font: inherit; font-size: 12.5px; color: var(--indigo); cursor: pointer; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; transition: background 0.15s; }
.chip:hover { background: color-mix(in srgb, var(--indigo) 16%, transparent); }
.box { padding: 12px 14px 10px; border: 1px solid var(--border-hover); border-radius: 22px; background: var(--bg-surface); box-shadow: 0 6px 28px rgba(30, 45, 90, 0.08); transition: border-color 0.15s, box-shadow 0.15s; }
.box.is-focus { border-color: var(--indigo); box-shadow: 0 6px 28px rgba(30, 45, 90, 0.10); }
.box__ta { display: block; width: 100%; max-height: 180px; padding: 4px 6px 10px; border: 0; outline: none; resize: none; background: transparent; font: inherit; font-size: 15px; line-height: 1.7; color: var(--text-1); }
.box__ta::placeholder { color: var(--text-3); }
.box__img { position: relative; display: inline-block; margin: 2px 0 8px 6px; }
.box__img img { display: block; height: 72px; border-radius: 10px; border: 1px solid var(--border-hover); }
.box__img button { position: absolute; top: -7px; right: -7px; display: grid; place-items: center; width: 20px; height: 20px; padding: 0; border: 0; border-radius: 50%; background: var(--text-1); color: var(--bg-surface); cursor: pointer; }
.box__bar { display: flex; align-items: center; gap: 10px; }
.box__file { display: none; }
.box__pill { display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 13px; border: 1px solid var(--border-hover); border-radius: 9999px; background: transparent; font: inherit; font-size: 13px; color: var(--text-2); cursor: pointer; }
.box__pill:hover:not(:disabled) { color: var(--indigo); border-color: var(--indigo); }
.box__pill:disabled { opacity: 0.45; cursor: not-allowed; }
.box__cnt { font-size: 12px; color: var(--text-3); } .box__cnt.is-over { color: var(--red); }
.box__send { display: grid; place-items: center; width: 36px; height: 36px; padding: 0; border: 0; border-radius: 50%; background: var(--indigo); color: #fff; cursor: pointer; transition: opacity 0.15s, transform 0.15s; }
.box__send:hover:not(:disabled) { transform: translateY(-1px); }
.box__send:disabled { background: color-mix(in srgb, var(--text-3) 28%, transparent); cursor: not-allowed; }
.box__send.is-stop { background: var(--text-1); color: var(--bg-surface); }
.asst__tip { margin: 9px 0 0; text-align: center; font-size: 11.5px; color: var(--text-3); }

/* 欢迎态：问候 + 居中输入框 + 快捷提问，整体在垂直方向居中 */
.asst.is-fresh { justify-content: center; }
.asst.is-fresh .asst__hd { position: absolute; top: 0; left: 0; right: 0; }
.hero { display: flex; flex-direction: column; align-items: center; padding: 0 24px 26px; text-align: center; }
.hero__logo { display: grid; place-items: center; width: 56px; height: 56px; border-radius: 16px; color: #fff; background: var(--indigo); }
.hero__h { margin: 22px 0 8px; font-size: 28px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-1); }
.hero__p { max-width: 520px; margin: 0; font-size: 14.5px; line-height: 1.85; color: var(--text-3); white-space: pre-wrap; }
.asst.is-fresh .asst__dock { padding-bottom: 0; }
.asst.is-fresh .asst__tip { display: none; }
.sugs { display: flex; flex-wrap: wrap; justify-content: center; gap: 10px; max-width: 760px; margin: 18px auto 0; padding: 0 24px; }
.sug { display: inline-flex; align-items: center; gap: 8px; padding: 8px 16px; border: 1px solid var(--border-hover); border-radius: 9999px; background: var(--bg-surface); font: inherit; font-size: 13.5px; color: var(--text-1); cursor: pointer; transition: border-color 0.15s, color 0.15s, background 0.15s; }
.sug :deep(.svg-icon) { color: var(--indigo); }
.sug:hover { border-color: var(--indigo); background: color-mix(in srgb, var(--indigo) 5%, var(--bg-surface)); }
.asst.is-fresh { padding-bottom: 6vh; }
</style>
