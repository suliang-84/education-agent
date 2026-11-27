<template>
  <div class="wb-tabs" role="tablist">
    <button v-for="o in options" :key="String(o.value)" type="button" role="tab" class="wb-tabs__btn" :class="{ 'is-active': o.value === modelValue }"
            :aria-selected="o.value === modelValue" @click="emit('update:modelValue', o.value)">{{ o.label }}</button>
  </div>
</template>

<script setup lang="ts" generic="T extends string | number">
/** 文字标签切换：无外框；选中项亮白（浅色主题为深色）加粗，下方一小段居中的发光下划线，未选中项暗淡 */
defineProps<{ modelValue: T; options: { label: string; value: T }[] }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: T): void }>()
</script>

<style scoped>
.wb-tabs { display: inline-flex; align-items: center; gap: 22px; flex-shrink: 0; }
.wb-tabs__btn { position: relative; height: 28px; padding: 0 2px 6px; border: 0; background: transparent; font: inherit; font-size: 14px; line-height: 20px;
  color: var(--text-3); cursor: pointer; white-space: nowrap; transition: color 0.2s; }
.wb-tabs__btn:hover { color: var(--text-1); }
.wb-tabs__btn.is-active { color: var(--text-1); font-weight: 700; }
/* 发光下划线：两端渐隐的主色短条 */
.wb-tabs__btn::after { content: ''; position: absolute; left: 50%; bottom: 0; width: 28px; height: 3px; margin-left: -14px; border-radius: 2px;
  background: linear-gradient(90deg, transparent, var(--wb-tab-line) 30%, var(--wb-tab-line) 70%, transparent); box-shadow: 0 0 10px var(--wb-tab-glow);
  opacity: 0; transform: scaleX(0.4); transition: opacity 0.2s, transform 0.2s; }
.wb-tabs__btn.is-active::after { opacity: 1; transform: scaleX(1); }
</style>

<style>
html[data-theme='dark'] { --wb-tab-line: #b6bdf5; --wb-tab-glow: rgba(154, 164, 239, 0.55); }
html[data-theme='light'] { --wb-tab-line: #5e8df9; --wb-tab-glow: rgba(94, 141, 249, 0.40); }
</style>
