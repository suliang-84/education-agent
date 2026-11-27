<template>
  <span class="ladder" :class="{ over: overdue }" :title="title">
    <i v-for="k in 6" :key="k" :class="cls(k)" />
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'

/** 复习阶梯：1/2/4/7/15/30 天六轮。已完成的轮次为绿，当前轮次为琥珀（逾期为橙），其余灰；已掌握则全绿 */
const props = defineProps<{ stage: number; mastered?: boolean; overdue?: boolean }>()
const cls = (k: number) => (props.mastered || k < props.stage ? 'f' : k === props.stage ? 'c' : '')
const title = computed(() => (props.mastered ? '已完成全部复习轮次' : `第 ${props.stage} 轮 / 共 6 轮`))
</script>

<style scoped>
.ladder { display: inline-flex; align-items: center; gap: 3px; }
.ladder i { width: 13px; height: 4px; border-radius: 2px; background: color-mix(in srgb, var(--text-3) 32%, transparent); }
.ladder i.f { background: var(--green); }
.ladder i.c { background: var(--amber); box-shadow: 0 0 0 2px color-mix(in srgb, var(--amber) 26%, transparent); }
.ladder.over i.c { background: var(--red); box-shadow: 0 0 0 2px color-mix(in srgb, var(--red) 26%, transparent); }
</style>
