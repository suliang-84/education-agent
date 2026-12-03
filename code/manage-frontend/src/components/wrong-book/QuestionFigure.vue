<template>
  <div v-if="show" class="qfig" :class="`is-${figure!.status}`">
    <template v-if="figure!.status === 'ok' && figure!.url">
      <el-image class="qfig__img" :src="figure!.url" :preview-src-list="[figure!.url]" preview-teleported fit="contain" alt="题图（示意）" />
      <div class="wb-muted qfig__cap">示意图，以原图为准</div>
    </template>
    <div v-else-if="figure!.status === 'pending'" class="wb-muted qfig__wait"><span class="wb-spin" /> 题图生成中…</div>
    <div v-else class="wb-row wb-wrap qfig__fail">
      <span class="wb-muted">这张图暂未能还原，请查看原图</span>
      <button v-if="redrawable" type="button" class="wb-link" @click="emit('redraw')">{{ figure!.status === 'none' ? '生成示意图' : '重新生成' }}</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { QuestionFigure } from '@/api/wrongBook'

/** 题目配图：AI 重画成系统风格的示意图（和「我的试卷」同一套）。
 *  ok 显示图；pending 显示生成中；failed / none 只在 redrawable（录入核对页）或没有隐藏时提示，复习 / 详情里失败就不占位，原图在旁边 */
const props = defineProps<{ figure?: QuestionFigure | null; redrawable?: boolean; hideFailed?: boolean }>()
const emit = defineEmits<{ (e: 'redraw'): void }>()
const show = computed(() => !!props.figure && !(props.hideFailed && (props.figure.status === 'failed' || props.figure.status === 'none')))
</script>

<style scoped>
.qfig { margin: 10px 0; padding: 10px 12px; border-radius: 10px; background: var(--bg-muted); border: 1px solid var(--border); }
.qfig__img { display: block; max-width: 100%; border-radius: 6px; background: var(--bg-surface); }
.qfig__img :deep(img) { max-height: 220px; width: auto; max-width: 100%; }
.qfig__cap, .qfig__wait { margin-top: 6px; font-size: 12px; }
.qfig__wait { margin-top: 0; display: flex; align-items: center; gap: 6px; }
.qfig__fail { gap: 12px; font-size: 13px; }
</style>
