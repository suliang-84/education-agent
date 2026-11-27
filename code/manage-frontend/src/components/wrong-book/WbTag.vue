<template>
  <span class="wb-tag" :class="{ 'wb-tag--dot': dot, 'wb-tag--plain': !color }" :style="color ? { '--c': color } : undefined"><slot /></span>
</template>

<script setup lang="ts">
/** 错题本标签：与系统 el-tag 同规格（22px 胶囊、1.5px 描边、语义色淡底），颜色由调用方给出（语义色 / 五力色） */
defineProps<{ color?: string; dot?: boolean }>()
</script>

<style scoped>
.wb-tag {
  --c: var(--text-2);
  display: inline-flex; align-items: center; gap: 5px; height: 22px; padding: 0 10px; border-radius: 9999px;
  font-size: 12px; font-weight: 500; line-height: 1; white-space: nowrap;
  color: var(--c);
  background: color-mix(in srgb, var(--c) 12%, transparent);
  border: 1.5px solid color-mix(in srgb, var(--c) 26%, transparent);
}
.wb-tag--plain { background: var(--border); border-color: var(--border-hover); }
.wb-tag--dot::before { content: ''; width: 6px; height: 6px; border-radius: 50%; background: var(--c); }
</style>
