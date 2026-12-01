<template>
  <div class="eiv" tabindex="0" @keydown.left.prevent="go(-1)" @keydown.right.prevent="go(1)">
    <div class="eiv__bar">
      <button type="button" class="eiv__btn" :disabled="!canPrev" aria-label="上一页" @click="go(-1)">‹</button>
      <span class="wb-mono eiv__page">第 {{ currentIndex + 1 }} / {{ pages.length }} 页</span>
      <button type="button" class="eiv__btn" :disabled="!canNext" aria-label="下一页" @click="go(1)">›</button>
      <span class="eiv__sp" />
      <button type="button" class="eiv__btn" aria-label="缩小" @click="zoomBy(-0.25)">－</button>
      <span class="wb-mono eiv__zoom">{{ Math.round(scale * 100) }}%</span>
      <button type="button" class="eiv__btn" aria-label="放大" @click="zoomBy(0.25)">＋</button>
      <button type="button" class="eiv__btn eiv__btn--text" @click="reset">复位</button>
    </div>

    <div class="eiv__stage" :class="{ 'is-dragging': dragging }" @wheel.prevent="onWheel" @pointerdown="onDown" @pointermove="onMove"
         @pointerup="onUp" @pointercancel="onUp" @dblclick="reset">
      <div v-if="!current?.image_url || failed" class="eiv__empty">
        <p>{{ failed ? '图片已过期或加载失败' : '没有页图' }}</p>
        <el-button size="small" @click="emit('refresh')">刷新图片</el-button>
      </div>
      <img v-else :key="current.page_no" :src="current.image_url" :alt="`第 ${current.page_no} 页`" draggable="false" class="eiv__img"
           :style="{ transform: `translate(${tx}px, ${ty}px) scale(${scale})` }" @error="failed = true" @load="failed = false" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { PaperPage } from '@/types/examGrading'
import { clampZoom, stepPage } from '@/views/exam-grading/examLogic'
import '@/views/wrong-book/wrongBook.css'

/**
 * 试卷页图查看：翻页（‹ › / 键盘 ← →）、缩放（滚轮 / 按钮，50%~300%）、拖动平移、双击复位。
 * 页图是 30 分钟有效的签名链接，过期后加载失败，提示并 emit refresh 让父页面重新拉详情。
 * modelValue 是页号 page_no（不一定从 1 连续），父页面可据此把原图定位到某道题所在页。
 */
const props = defineProps<{ pages: PaperPage[]; modelValue: number }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: number): void; (e: 'refresh'): void }>()

const pageNos = computed(() => props.pages.map((p) => p.page_no))
const currentIndex = computed(() => Math.max(0, pageNos.value.indexOf(props.modelValue)))
const current = computed(() => props.pages[currentIndex.value])
const canPrev = computed(() => currentIndex.value > 0)
const canNext = computed(() => currentIndex.value < props.pages.length - 1)

const scale = ref(1)
const tx = ref(0)
const ty = ref(0)
const failed = ref(false)
const dragging = ref(false)
let last: { x: number; y: number } | null = null

function reset() { scale.value = 1; tx.value = 0; ty.value = 0 }
function zoomBy(d: number) { scale.value = clampZoom(scale.value + d) }
function onWheel(e: WheelEvent) { zoomBy(e.deltaY < 0 ? 0.1 : -0.1) }
function go(dir: 1 | -1) {
  const next = stepPage(pageNos.value, props.modelValue, dir)
  if (next !== props.modelValue) emit('update:modelValue', next)
}

function onDown(e: PointerEvent) {
  dragging.value = true
  last = { x: e.clientX, y: e.clientY }
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function onMove(e: PointerEvent) {
  if (!dragging.value || !last) return
  tx.value += e.clientX - last.x
  ty.value += e.clientY - last.y
  last = { x: e.clientX, y: e.clientY }
}
function onUp() { dragging.value = false; last = null }

// 换页或图片链接刷新后复位，并清掉「加载失败」状态
watch(() => [props.modelValue, current.value?.image_url], () => { reset(); failed.value = false })
</script>

<style scoped>
.eiv { display: flex; flex-direction: column; height: 100%; min-height: 0; outline: none; }
.eiv__bar { display: flex; align-items: center; gap: 6px; padding: 0 0 8px; flex-shrink: 0; }
.eiv__sp { flex: 1; }
.eiv__page, .eiv__zoom { font-size: 12.5px; color: var(--text-2); min-width: 64px; text-align: center; }
.eiv__btn { min-width: 26px; height: 26px; padding: 0 6px; border: 1px solid var(--border); border-radius: 4px; background: transparent; color: var(--text-1); font: inherit; cursor: pointer; }
.eiv__btn:hover:not(:disabled) { border-color: var(--indigo); color: var(--indigo); }
.eiv__btn:disabled { opacity: 0.4; cursor: not-allowed; }
.eiv__btn--text { font-size: 12.5px; }
.eiv__stage { position: relative; flex: 1; min-height: 240px; overflow: hidden; border: 1px solid var(--border); border-radius: 4px; background: var(--bg-muted, transparent);
  cursor: grab; touch-action: none; display: flex; align-items: center; justify-content: center; }
.eiv__stage.is-dragging { cursor: grabbing; }
.eiv__img { max-width: 100%; max-height: 100%; object-fit: contain; user-select: none; transform-origin: center; }
.eiv__empty { text-align: center; color: var(--text-3); font-size: 13px; }
.eiv__empty p { margin: 0 0 8px; }
</style>
