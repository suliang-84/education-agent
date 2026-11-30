<template>
  <div class="dx">
    <div class="dx__hd">
      <h4>错因</h4>
      <button v-if="!editing" type="button" class="dx__edit" @click="editing = true"><SvgIcon name="edit" :size="13" />换一个</button>
      <button v-else type="button" class="dx__edit" @click="cancel">收起</button>
    </div>

    <!-- ① 选择态：卡片式选项，一点就选 -->
    <CauseSelect v-if="editing" v-model="draft" :options="detail.cause_options" :loading="saving" show-save @commit="emit('save', causeBody($event))" />

    <!-- ① 展示态：一张诊断卡 -->
    <div v-else class="dxc" :style="{ '--c': color }">
      <div class="dxc__top">
        <SvgIcon v-if="current?.power" :name="POWER_ICONS[current.power]" :size="26" class="dxc__ic" />
        <div class="dxc__name" :class="{ 'is-empty': !name }">{{ name || '暂未判断' }}</div>
      </div>
      <p v-if="mean" class="dxc__mean">{{ mean }}</p>
      <p v-if="detail.error_cause_text" class="dxc__mean dxc__mean--me">你写的：「{{ detail.error_cause_text }}」<template v-if="!detail.error_cause">，暂时没有对应的分类，只保留了你的原话。</template></p>
      <p v-if="!name" class="dxc__mean">可以自己选一个；选了「不确定」的话，之后复习做错时 AI 会帮你判断。</p>
      <div v-if="name" class="dxc__meta">
        <span v-if="current?.power">对应能力 <b>{{ POWER_NAMES[current.power] }}</b></span>
        <span v-else-if="detail.error_cause">不算能力问题</span>
        <span>来源 <b class="dxc__src">{{ source }}</b></span>
      </div>
    </div>

    <!-- ② AI 建议：像助手在说话，直观看出「从什么换成什么」；学生决定，AI 不直接改 -->
    <div v-if="detail.cause_suggestion" class="ai">
      <div class="ai__av"><SvgIcon name="sparkle" :size="16" /></div>
      <div class="ai__body">
        <div class="ai__say">{{ detail.cause_suggestion.reason ? `看了你最近的作答：${detail.cause_suggestion.reason}` : '看了你最近的作答，我有一个不同的看法。' }}</div>
        <div class="ai__swap"><span class="ai__chip">{{ name || '暂未判断' }}</span><span class="ai__to">→</span><span class="ai__chip is-new">{{ detail.cause_suggestion.name }}</span></div>
        <div class="ai__act">
          <button type="button" class="ai__pri" :disabled="saving" @click="emit('accept')">换成「{{ detail.cause_suggestion.name }}」</button>
          <button type="button" class="ai__sec" :disabled="saving" @click="emit('ignore')">先不换</button>
        </div>
      </div>
    </div>

    <!-- ③ 错因轨迹：横向「从哪儿到哪儿」，点节点看当时的情况 -->
    <div v-if="nodes.length > 1" class="tr">
      <div class="tr__hd">错因轨迹</div>
      <div class="tr__path">
        <template v-for="(n, i) in nodes" :key="i">
          <i v-if="i" class="tr__link" />
          <button type="button" class="tr__node" :class="{ 'is-now': i === nodes.length - 1, 'is-sel': i === sel }" :style="{ '--c': color }" @click="sel = i">
            <span class="tr__pill" :title="n.name">{{ n.name }}</span>
            <span class="tr__date">{{ n.date }}{{ i === nodes.length - 1 ? ' · 现在' : '' }}</span>
          </button>
        </template>
      </div>
      <div v-if="nodes[sel]" class="tr__detail">
        <b>{{ nodes[sel].full }}</b> {{ nodes[sel].who }}<template v-if="nodes[sel].from">：{{ nodes[sel].from }} → {{ nodes[sel].name }}</template>
        <template v-if="nodes[sel].note"><br />{{ nodes[sel].note }}</template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import dayjs from 'dayjs'
import CauseSelect from './CauseSelect.vue'
import { causeBody, choiceFrom, emptyChoice, type CauseChoice } from './causeChoice'
import { POWER_ICONS, POWER_NAMES, powerColor } from '@/views/wrong-book/constants'
import type { WrongItemDetail } from '@/api/wrongBook'

/** 错题详情里的「错因」：诊断卡（含义 + 对应能力 + 来源）、换一个（卡片式选择）、AI 建议、错因轨迹。数据与保存动作由父组件负责 */
const props = defineProps<{ detail: WrongItemDetail; saving?: boolean }>()
const emit = defineEmits<{ (e: 'save', body: ReturnType<typeof causeBody>): void; (e: 'accept'): void; (e: 'ignore'): void }>()

const editing = ref(false)
const draft = ref<CauseChoice>(emptyChoice())
const sel = ref(0)

const current = computed(() => props.detail.cause_options.find((o) => o.code === props.detail.error_cause?.code))
const name = computed(() => props.detail.error_cause?.name || props.detail.error_cause_text || '')
const color = computed(() => powerColor(props.detail.error_cause?.power))
const mean = computed(() => current.value?.desc || '')
const source = computed(() => (props.detail.error_cause_source === 'ai' ? (props.detail.error_cause_reason ? `AI 判断 · ${props.detail.error_cause_reason}` : 'AI 判断') : '你选择的'))

const TRIGGER = { entry: '录入时', student_edit: '你修改了', ai_training: 'AI 判断', ai_review: '复习后 AI 修正', suggest_accept: '你采纳了 AI 建议' } as const
/** 轨迹：按时间从早到晚，每次变更一个节点；第一条变更之前的旧值（如有）补成起点 */
const nodes = computed(() => {
  const logs = [...(props.detail.cause_logs ?? [])].reverse()
  return logs.map((l) => ({
    name: l.new_name || (l.cause_text ? `「${l.cause_text}」` : '待判断'), from: l.old_name,
    date: dayjs(l.created_at).format('MM-DD'), full: dayjs(l.created_at).format('MM-DD HH:mm'), who: TRIGGER[l.trigger],
    note: l.cause_text && l.new_name ? `你写的：${l.cause_text}` : l.reason || '',
  }))
})

function cancel() { editing.value = false; draft.value = choiceFrom(props.detail) }
// 换题 / 保存后刷新：回到展示态，草稿跟着详情走，轨迹默认选中「现在」
watch(() => props.detail, (d) => { draft.value = choiceFrom(d); editing.value = false; sel.value = Math.max(0, (d.cause_logs?.length ?? 1) - 1) }, { immediate: true })
</script>

<style scoped>
.dx { display: flex; flex-direction: column; gap: 12px; }
.dx__hd { display: flex; align-items: center; justify-content: space-between; }
.dx__hd h4 { margin: 0; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-3); }
.dx__edit { display: inline-flex; align-items: center; gap: 4px; padding: 2px 4px; border: 0; background: transparent; font: inherit; font-size: 12.5px; color: var(--indigo); cursor: pointer; }
.dx__edit:hover { text-decoration: underline; }

.dxc { position: relative; padding: 16px 18px 14px 20px; border: 1px solid var(--border); border-radius: 10px; background: var(--bg-card, transparent); overflow: hidden; }
.dxc::before { content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--c, var(--text-3)); }
.dxc::after { content: ''; position: absolute; right: -40px; top: -40px; width: 110px; height: 110px; border-radius: 50%; background: color-mix(in srgb, var(--c, var(--text-3)) 8%, transparent); pointer-events: none; }
.dxc__top, .dxc__mean, .dxc__meta { position: relative; z-index: 1; }
.dxc__top { display: flex; align-items: center; gap: 10px; }
.dxc__ic { flex-shrink: 0; color: var(--c, var(--text-3)); }
.dxc__name { font-size: 20px; font-weight: 700; line-height: 1.3; letter-spacing: 0.01em; color: var(--text-1); }
.dxc__name.is-empty { font-size: 17px; font-weight: 600; color: var(--text-3); }
.dxc__mean { margin: 8px 0 0; font-size: 13.5px; line-height: 1.75; color: var(--text-2); }
.dxc__mean--me { margin-top: 4px; color: var(--text-3); font-size: 12.5px; }
.dxc__meta { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--border); font-size: 12.5px; color: var(--text-3); }
.dxc__meta b { font-weight: 500; color: var(--c, var(--text-2)); }
.dxc__meta .dxc__src { color: var(--text-2); }

.ai { display: flex; gap: 12px; padding: 14px 16px; border: 1px solid color-mix(in srgb, var(--indigo) 28%, transparent); border-radius: 10px; background: linear-gradient(135deg, color-mix(in srgb, var(--indigo) 8%, transparent), color-mix(in srgb, var(--indigo) 2%, transparent)); }
.ai__av { flex-shrink: 0; display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; color: #fff; background: linear-gradient(135deg, var(--indigo), #8b5cf6); }
.ai__body { flex: 1; min-width: 0; }
.ai__say { font-size: 13.5px; line-height: 1.7; color: var(--text-1); }
.ai__swap { display: flex; align-items: center; gap: 8px; margin: 8px 0 10px; font-size: 13px; }
.ai__to { color: var(--text-3); }
.ai__chip { padding: 3px 10px; border-radius: 9999px; border: 1px solid var(--border-strong, var(--border)); color: var(--text-2); }
.ai__chip.is-new { border-color: var(--indigo); color: var(--indigo); font-weight: 600; background: color-mix(in srgb, var(--indigo) 10%, transparent); }
.ai__act { display: flex; gap: 8px; }
.ai__pri { height: 30px; padding: 0 16px; border: 0; border-radius: 6px; background: var(--indigo); font: inherit; font-size: 13px; font-weight: 500; color: #fff; cursor: pointer; }
.ai__sec { height: 30px; padding: 0 12px; border: 1px solid var(--border-strong, var(--border)); border-radius: 6px; background: transparent; font: inherit; font-size: 13px; color: var(--text-2); cursor: pointer; }
.ai__pri:disabled, .ai__sec:disabled { opacity: .5; cursor: not-allowed; }

.tr__hd { margin-bottom: 8px; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-3); }
.tr__path { display: flex; align-items: flex-start; overflow-x: auto; padding: 2px 0 6px; }
.tr__node { --c: var(--text-3); flex-shrink: 0; display: flex; flex-direction: column; align-items: center; gap: 4px; min-width: 76px; padding: 0; border: 0; background: transparent; font: inherit; cursor: pointer; }
.tr__pill { max-width: 110px; padding: 4px 12px; border-radius: 9999px; border: 1px solid var(--border-strong, var(--border)); font-size: 12.5px; color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; background: var(--bg-card, transparent); }
.tr__node.is-now .tr__pill { border-color: var(--c); background: color-mix(in srgb, var(--c) 12%, transparent); color: var(--c); font-weight: 600; }
.tr__node.is-sel .tr__pill { box-shadow: 0 0 0 3px color-mix(in srgb, var(--c) 20%, transparent); }
.tr__date { font-size: 11px; color: var(--text-3); font-family: 'JetBrains Mono', monospace; }
.tr__link { position: relative; flex: 0 0 22px; align-self: flex-start; height: 1px; margin-top: 14px; background: var(--border-strong, var(--border)); }
.tr__link::after { content: ''; position: absolute; right: 0; top: -3px; border: 3.5px solid transparent; border-left: 5px solid var(--border-strong, #cbd5e1); border-right: 0; }
.tr__detail { margin-top: 6px; padding: 8px 12px; border-radius: 8px; font-size: 12.5px; line-height: 1.7; color: var(--text-2); background: var(--bg-muted, rgba(100, 116, 139, 0.08)); }
.tr__detail b { color: var(--text-1); font-weight: 600; }
</style>
