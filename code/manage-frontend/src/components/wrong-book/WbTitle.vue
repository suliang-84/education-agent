<template>
  <component :is="page ? 'h1' : 'h2'" class="wb-title" :class="{ 'wb-title--page': page }">
    <SvgIcon :name="icon" :size="page ? 18 : 15" class="wb-title__icon" /><slot />
  </component>
</template>

<script setup lang="ts">
/** 标题：左侧单色线性图标（15px，页面主标题 18px，跟随主色，右侧留 6px），与系统其它标题一致 */
defineProps<{ icon: string; page?: boolean }>()
</script>

<style scoped>
.wb-title { display: flex; align-items: center; margin: 0; font-size: 14px; font-weight: 700; color: var(--text-1); }
.wb-title--page { font-size: 20px; letter-spacing: -0.025em; }
.wb-title__icon { flex-shrink: 0; margin-right: 6px; color: var(--indigo); }
.wb-title--page .wb-title__icon { margin-right: 8px; }
</style>
