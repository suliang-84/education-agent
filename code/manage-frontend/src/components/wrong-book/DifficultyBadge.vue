<template>
  <span v-if="difficulty" class="diff-badge" :class="`diff--${difficulty}`">{{ DIFFICULTIES[difficulty] || difficulty }}</span>
</template>

<script setup lang="ts">
import { DIFFICULTIES } from '@/views/wrong-book/constants'

/** 难度徽标：与「训练题管理」列表里的难度完全一致（22px、11px 圆角、固定 60px 宽；基础黄绿 / 进阶橙黄 / 挑战红） */
defineProps<{ difficulty: string | null | undefined }>()
</script>

<style scoped>
.diff-badge { display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; width: 60px; height: 22px; border-radius: 11px; font-size: 12px; font-weight: 500; }
.diff--basic { background: #e8f5d0; color: #4a7c10; }
.diff--advanced { background: #fff0d6; color: #b45309; }
.diff--challenge { background: #ffe0e0; color: #dc2626; }
</style>
