<template>
  <div class="wb-seg" :class="{ 'wb-seg--fill': fill }" role="tablist">
    <button v-for="o in options" :key="String(o.value)" type="button" role="tab" class="wb-seg__btn" :class="{ on: o.value === modelValue }"
            :aria-selected="o.value === modelValue" @click="emit('update:modelValue', o.value)">{{ o.label }}</button>
  </div>
</template>

<script setup lang="ts" generic="T extends string | number">
/** 分段选择：30px / 4px / 13px；选中态用系统主按钮渐变（深色 #eef0ff→#9aa4ef + 深字，浅色 #7aa2ff→#5e8df9 + 白字） */
defineProps<{ modelValue: T; options: { label: string; value: T }[]; fill?: boolean }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: T): void }>()
</script>

<style scoped>
.wb-seg { flex-shrink: 0; display: inline-flex; overflow: hidden;   /* flex-shrink: 0：放在纵向 flex 容器里时不能被压扁（overflow: hidden 会让它的自动最小高度变成 0） */
   border: 1px solid var(--wb-seg-border); border-radius: 4px; background: var(--wb-seg-bg); }
.wb-seg--fill { display: flex; }
.wb-seg__btn { position: relative; height: 28px; padding: 0 14px; border: 0; background: transparent; color: var(--text-2); font: inherit; font-size: 13px; cursor: pointer; white-space: nowrap; }
.wb-seg--fill .wb-seg__btn { flex: 1; }
/* 按钮之间的分隔线用伪元素画（不用 border：border 会画在选中按钮的渐变背景上，显出一条白竖线）；选中按钮两侧不画 */
.wb-seg__btn + .wb-seg__btn::before { content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 1px; background: var(--wb-seg-border); }
.wb-seg__btn.on::before, .wb-seg__btn.on + .wb-seg__btn::before { display: none; }
.wb-seg__btn:hover { color: var(--indigo); }
.wb-seg__btn.on { font-weight: 600; color: var(--wb-pri-text); background: var(--wb-pri-bg); box-shadow: var(--wb-pri-shadow); }
.wb-seg__btn.on:hover { color: var(--wb-pri-text); }
</style>

<style>
html[data-theme='dark'] {
  --wb-seg-bg: rgba(255, 255, 255, 0.06); --wb-seg-border: rgba(255, 255, 255, 0.12);
  --wb-pri-bg: linear-gradient(to right, #eef0ff 0%, #b6bdf5 45%, #9aa4ef 100%); --wb-pri-text: #1a2a3a; --wb-pri-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.3);
}
html[data-theme='light'] {
  --wb-seg-bg: #ffffff; --wb-seg-border: rgba(79, 70, 229, 0.16);
  --wb-pri-bg: linear-gradient(135deg, #7aa2ff, #5e8df9); --wb-pri-text: #ffffff; --wb-pri-shadow: 0 4px 14px rgba(94, 141, 249, 0.32);
}
</style>
