<script setup lang="ts">
// 统一的侧滑窗：标题左侧带图标，内边距与标题间距全局一致（样式见 style.scss 的 .app-drawer）。
// 用法同 el-drawer：<AppDrawer v-model="open" title="错题详情" icon="wb_doc" size="640px">…</AppDrawer>
defineOptions({ inheritAttrs: false })
defineProps<{ modelValue: boolean; title: string; icon: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()
</script>

<template>
  <el-drawer
    v-bind="$attrs"
    :model-value="modelValue"
    class="app-drawer"
    modal-class="app-drawer-mask"
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
  >
    <template #header>
      <span class="app-drawer__title">
        <SvgIcon :name="icon" :size="22" class="app-drawer__icon" />
        <span>{{ title }}</span>
      </span>
    </template>
    <slot />
    <template v-if="$slots.footer" #footer><slot name="footer" /></template>
  </el-drawer>
</template>
