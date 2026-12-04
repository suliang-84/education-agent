<template>
  <nav class="rs" aria-label="答题卡">
    <div class="rs__cells">
      <button
        v-for="(s, i) in statuses" :key="i" type="button" class="rs__c" :class="[`is-${s}`, { 'is-cur': i === current }]"
        :aria-current="i === current ? 'step' : undefined" :aria-label="`第 ${i + 1} 题，${STATUS_TEXT[s]}`" :title="`第 ${i + 1} 题 · ${STATUS_TEXT[s]}`"
        @click="emit('jump', i)"
      >{{ i + 1 }}</button>
    </div>
    <div class="rs__legend">
      <span class="rs__lg is-correct">答对</span>
      <span class="rs__lg is-wrong">{{ wrongLabel }}</span>
      <span class="rs__lg is-pending">未做</span>
    </div>
  </nav>
</template>

<script setup lang="ts">
import { computed } from 'vue'
/** 今日复习的答题卡（训练答题页也用：wrongLabel / wrongTip 可改「答错」）：每题一格，颜色表示状态，当前题加描边，点任意一格跳到那道题（做完的可以回看结果） */
export type SheetStatus = 'pending' | 'correct' | 'wrong' | 'skipped'
const props = withDefaults(defineProps<{ statuses: SheetStatus[]; current: number; wrongLabel?: string; wrongTip?: string }>(), { wrongLabel: '需再练', wrongTip: '需要再练（回到第 1 轮）' })
const emit = defineEmits<{ (e: 'jump', index: number): void }>()
const STATUS_TEXT = computed<Record<SheetStatus, string>>(() => ({ pending: '还没做', correct: '答对了', wrong: props.wrongTip, skipped: '已在别处复习过' }))
</script>

<style scoped>
.rs { display: flex; align-items: center; gap: 14px; width: 100%; }
.rs__cells { display: flex; flex-wrap: wrap; gap: 6px; flex: 1; min-width: 0; }
.rs__c {
  min-width: 32px; height: 32px; padding: 0 6px; border-radius: 4px; font: inherit; font-size: 13px; font-weight: 600; font-variant-numeric: tabular-nums; cursor: pointer;
  color: var(--text-2); background: var(--bg-surface); border: 1px solid color-mix(in srgb, var(--text-3) 45%, transparent);
  transition: border-color 0.15s, background 0.15s, transform 0.15s;
}
.rs__c:hover { border-color: var(--indigo); color: var(--indigo); transform: translateY(-1px); }
.rs__c:focus-visible { outline: 2px solid var(--indigo); outline-offset: 2px; }
.rs__c.is-correct { color: var(--green); background: color-mix(in srgb, var(--green) 16%, transparent); border-color: color-mix(in srgb, var(--green) 60%, transparent); }
.rs__c.is-wrong { color: var(--amber); background: color-mix(in srgb, var(--amber) 16%, transparent); border-color: color-mix(in srgb, var(--amber) 60%, transparent); }
.rs__c.is-skipped { color: var(--text-3); background: var(--bg-muted); border-style: dashed; }
/* 当前题：粗描边 + 外圈，和状态颜色叠加也能一眼认出来 */
.rs__c.is-cur { border-color: var(--indigo); box-shadow: 0 0 0 2px color-mix(in srgb, var(--indigo) 35%, transparent); font-weight: 800; }
.rs__c.is-pending.is-cur { color: var(--indigo); background: color-mix(in srgb, var(--indigo) 12%, transparent); }

.rs__legend { display: flex; gap: 12px; flex-shrink: 0; font-size: 12px; color: var(--text-2); }
.rs__lg { display: inline-flex; align-items: center; gap: 5px; }
.rs__lg::before { content: ''; width: 10px; height: 10px; border-radius: 3px; border: 1px solid color-mix(in srgb, var(--text-3) 45%, transparent); background: var(--bg-surface); }
.rs__lg.is-correct::before { background: color-mix(in srgb, var(--green) 30%, transparent); border-color: var(--green); }
.rs__lg.is-wrong::before { background: color-mix(in srgb, var(--amber) 30%, transparent); border-color: var(--amber); }
@media (max-width: 860px) { .rs__legend { display: none; } }
</style>
