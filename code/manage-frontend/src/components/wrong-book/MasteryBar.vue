<template>
  <div class="mbar" :class="level" :style="{ height: height + 'px' }"><i :style="{ width: pct + '%' }" /></div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

/** 掌握度条：< 40% 橙→琥珀，40~79% 琥珀→青，≥ 80% 青→绿（颜色全部取系统语义色令牌） */
const props = withDefaults(defineProps<{ value: number; height?: number }>(), { height: 6 })
const pct = computed(() => Math.max(0, Math.min(100, Math.round(props.value * 100))))
const level = computed(() => (pct.value >= 80 ? 'hi' : pct.value >= 40 ? 'mid' : 'lo'))
</script>

<style scoped>
.mbar { flex: 1; min-width: 40px; border-radius: 3px; overflow: hidden; background: color-mix(in srgb, var(--text-3) 24%, transparent); }
.mbar i { display: block; height: 100%; border-radius: 3px; transition: width 0.9s ease; }
.lo i { background: linear-gradient(90deg, var(--red), var(--amber)); }
.mid i { background: linear-gradient(90deg, var(--amber), var(--teal)); }
.hi i { background: linear-gradient(90deg, var(--teal), var(--green)); }
</style>
