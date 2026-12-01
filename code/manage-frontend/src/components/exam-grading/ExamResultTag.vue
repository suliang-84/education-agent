<template>
  <span v-if="result" class="ert">
    <WbTag :color="RESULT_META[result].color" class="ert__tag">
      <SvgIcon :name="RESULT_META[result].icon" :size="13" />{{ RESULT_META[result].text }}
    </WbTag>
    <em v-if="student" class="ert__mine" :title="aiResult ? `AI 原判定：${RESULT_META[aiResult].text}` : '我改判的'">我改判</em>
  </span>
</template>

<script setup lang="ts">
import WbTag from '@/components/wrong-book/WbTag.vue'
import type { QuestionResult } from '@/types/examGrading'
import { RESULT_META } from '@/views/exam-grading/constants'

/** 单题判定标签：图标 + 文字 + 颜色（不能只靠颜色区分）；学生改判过时旁边加小字「我改判」，悬停显示 AI 原判定。result 为空（未批改）不渲染 */
defineProps<{ result: QuestionResult | null; student?: boolean; aiResult?: QuestionResult | null }>()
</script>

<style scoped>
.ert { display: inline-flex; align-items: center; gap: 6px; }
.ert__tag { gap: 4px; }
.ert__mine { font-style: normal; font-size: 11.5px; color: var(--text-3); cursor: help; }
</style>
