<template>
  <div class="eas">
    <div class="eas__t">答题卡</div>
    <div v-for="g in groups" :key="g.title ?? '_none'" class="eas__group">
      <div v-if="g.title" class="eas__sec">{{ g.title }}<span class="wb-muted">（{{ g.items.length }}）</span></div>
      <div class="eas__grid">
      <button v-for="q in g.items" :key="q.id" type="button" class="eas__cell" :class="{ 'is-active': q.id === activeId }"
              :style="{ '--c': q.result ? RESULT_META[q.result].color : 'var(--text-3)' }" :title="q.result ? `第 ${labels?.[q.id] ?? q.seq_no} 题：${RESULT_META[q.result].text}` : `第 ${labels?.[q.id] ?? q.seq_no} 题`"
              @click="emit('select', q)">
        <span class="wb-mono">{{ labels?.[q.id] ?? q.seq_no }}</span>
        <SvgIcon v-if="q.result" :name="RESULT_META[q.result].icon" :size="10" class="eas__mark" />
      </button>
      </div>
    </div>
    <div v-if="graded" class="eas__legend">
      <span v-for="(m, k) in RESULT_META" :key="k" :style="{ '--c': m.color }"><SvgIcon :name="m.icon" :size="11" />{{ m.text }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { ExamQuestion } from '@/types/examGrading'
import { groupBySection } from '@/views/exam-grading/examLogic'
import { RESULT_META } from '@/views/exam-grading/constants'
import '@/views/wrong-book/wrongBook.css'

/** 答题卡：按题号排的格子，颜色 + 角标图标区分判定（不只靠颜色），点击跳到对应题；activeId 是当前可视的题 */
const props = defineProps<{ questions: ExamQuestion[]; activeId: string | null; graded?: boolean; labels?: Record<string, string> }>()
/** 按大题（选择题 / 填空题 / 解答题…）分组，和右侧题目列表的分组一致 */
const groups = computed(() => groupBySection(props.questions))
const emit = defineEmits<{ (e: 'select', q: ExamQuestion): void }>()
</script>

<style scoped>
.eas__t { margin-bottom: 8px; font-size: 13px; font-weight: 700; color: var(--text-1); }
.eas__group + .eas__group { margin-top: 12px; }
.eas__sec { margin-bottom: 6px; font-size: 12.5px; font-weight: 600; color: var(--text-2); }
.eas__grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(34px, 1fr)); gap: 6px; }
.eas__cell { position: relative; height: 32px; padding: 0; font: inherit; font-size: 12.5px; cursor: pointer; color: var(--c); border-radius: 4px;
  border: 1.5px solid color-mix(in srgb, var(--c) 32%, transparent); background: color-mix(in srgb, var(--c) 10%, transparent); }
.eas__cell:hover { border-color: var(--c); }
.eas__cell.is-active { border-color: var(--c); box-shadow: 0 0 0 2px color-mix(in srgb, var(--c) 28%, transparent); font-weight: 700; }
.eas__mark { position: absolute; right: 1px; top: 1px; }
.eas__legend { display: flex; flex-wrap: wrap; gap: 6px 12px; margin-top: 12px; font-size: 12px; color: var(--text-2); }
.eas__legend > span { display: inline-flex; align-items: center; gap: 4px; }
.eas__legend > span :deep(svg) { color: var(--c); }
</style>
