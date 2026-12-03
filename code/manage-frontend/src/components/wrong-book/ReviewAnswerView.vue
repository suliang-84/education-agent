<template>
  <div>
    <AiSolutionCard v-if="view.ai_solution" :solution="view.ai_solution" />
    <template v-else>
      <div v-if="view.correct_answer" class="ra-ans"><span>参考答案</span>{{ view.correct_answer }}</div>
      <div v-if="view.solution_text" class="ra-ans ra-sol"><span>解析</span>{{ view.solution_text }}</div>
      <div v-if="!view.correct_answer && !view.solution_text" class="ra-ans ra-ans--muted">这道题没有保存参考答案，可以在「我的错题本」里查看详情。</div>
    </template>
  </div>
</template>

<script setup lang="ts">
import AiSolutionCard from '@/components/AiSolutionCard.vue'
import type { ReviewAnswerView } from '@/api/wrongBook'

/** 今日复习里「查看答案」之后展示的内容：有解析走 AI 解答卡片，只有答案就显示一行参考答案 */
defineProps<{ view: ReviewAnswerView }>()
</script>

<style scoped>
.ra-ans { padding: 10px 12px; border-radius: 4px; font-size: 14px; color: var(--text-1); white-space: pre-wrap; background: var(--ans-bg, var(--bg-muted)); border: 1px solid color-mix(in srgb, var(--text-3) 30%, transparent); }
.ra-ans span { margin-right: 8px; font-size: 12px; font-weight: 600; color: var(--text-2); }
.ra-ans + .ra-ans { margin-top: 8px; }
.ra-sol { line-height: 1.75; background: color-mix(in srgb, var(--indigo) 9%, var(--ans-bg, transparent)); border-left: 3px solid var(--indigo); }
.ra-sol span { display: block; margin: 0 0 4px; }
.ra-ans--muted { color: var(--text-3); font-size: 13px; }
</style>
