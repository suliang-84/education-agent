<template>
  <div class="epg" :class="`epg--${variant}`">
    <div v-for="p in pages" :key="p.page_no" class="epg__item" :class="[`is-${p.recognize_status}`, { 'is-active': p.page_no === activeNo }]">
      <button type="button" class="epg__img" :aria-label="`第 ${p.page_no} 页，${pageLabel(p)}`" @click="emit('select', p.page_no)">
        <img v-if="p.image_url" :src="p.image_url" :alt="`第 ${p.page_no} 页`" draggable="false" />
        <span v-else class="epg__noimg">无图</span>

        <span class="epg__no wb-mono" :title="p.upload_no !== p.page_no ? `按试卷页码调整：上传时是第 ${p.upload_no} 张` : undefined">{{ p.page_no }}</span>
        <!-- 状态标识：识别中是转圈，已识别 / 失败是图标，等待中是灰点；紧凑模式只留图标 -->
        <span class="epg__badge" :style="{ '--c': PAGE_STATUS[p.recognize_status].color }" :title="pageLabel(p)">
          <span v-if="p.recognize_status === 'running'" class="wb-spin epg__spin" />
          <SvgIcon v-else-if="PAGE_STATUS[p.recognize_status].icon" :name="PAGE_STATUS[p.recognize_status].icon!" :size="13" />
          <i v-else class="epg__dot" />
          <span v-if="variant === 'grid'" class="epg__badge-t">{{ PAGE_STATUS[p.recognize_status].text }}</span>
        </span>

        <!-- 进度条：等待中为空，识别中是流动条（单页识别没有精确进度），已识别 / 失败为满格 -->
        <span class="epg__bar" :style="{ '--c': PAGE_STATUS[p.recognize_status].color }"><i /></span>
      </button>

      <div class="epg__meta">
        <span v-if="p.recognize_status === 'failed'" class="epg__fail" :title="p.fail_detail ?? ''">{{ p.fail_detail || FAIL_TEXT[(p.fail_reason ?? 'other') as FailReason] }}</span>
        <span v-else-if="variant === 'grid'" class="epg__lbl" :style="{ color: PAGE_STATUS[p.recognize_status].color }">{{ pageLabel(p) }}</span>
        <span v-if="p.upload_no !== p.page_no" class="epg__moved" :title="`按试卷上印的页码调整了顺序：上传时是第 ${p.upload_no} 张`">原第 {{ p.upload_no }} 张</span>
        <button v-if="p.recognize_status === 'failed' && canRetry" type="button" class="wb-link epg__retry" @click="emit('retry', p.page_no)">重试这一页</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { FailReason, PaperPage } from '@/types/examGrading'
import { FAIL_TEXT, PAGE_STATUS } from '@/views/exam-grading/constants'
import { pageLabel } from '@/views/exam-grading/examLogic'
import '@/views/wrong-book/wrongBook.css'

/**
 * 试卷各页的缩略图：每张图上有页码、状态标识（等待中 / 识别中 / 已识别 / 识别失败）和底部的进度条；
 * 失败的页下方显示原因和「重试这一页」。grid：识别中的大图排列；strip：校对时放在大图下方的紧凑缩略图条。
 * 点击缩略图 emit select（页号），重试 emit retry（页号）。
 */
withDefaults(defineProps<{ pages: PaperPage[]; activeNo?: number | null; variant?: 'grid' | 'strip'; canRetry?: boolean }>(), { variant: 'grid', activeNo: null, canRetry: true })
const emit = defineEmits<{ (e: 'select', no: number): void; (e: 'retry', no: number): void }>()
</script>

<style scoped>
.epg { display: grid; gap: 12px; }
.epg--grid { grid-template-columns: repeat(auto-fill, minmax(168px, 1fr)); }
.epg--strip { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 4px; }
.epg__item { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.epg--strip .epg__item { flex: 0 0 96px; }

.epg__img { position: relative; display: block; width: 100%; aspect-ratio: 3 / 4; padding: 0; overflow: hidden; cursor: pointer; font: inherit;
  border-radius: 4px; border: 1px solid var(--border); background: var(--bg-muted, transparent); }
.epg__img img { width: 100%; height: 100%; object-fit: cover; display: block; }
.epg__noimg { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: 12px; color: var(--text-3); }
.epg__item.is-active .epg__img { border-color: var(--indigo); box-shadow: 0 0 0 2px var(--indigo-border); }
.epg__item.is-failed .epg__img { border-color: var(--red); }
.epg__item.is-pending .epg__img img { opacity: 0.55; }

.epg__no { position: absolute; left: 6px; top: 6px; min-width: 20px; height: 20px; padding: 0 5px; display: inline-flex; align-items: center; justify-content: center;
  border-radius: 10px; font-size: 12px; font-weight: 600; color: white; background: rgba(0, 0, 0, 0.55); }
.epg__badge { position: absolute; right: 6px; top: 6px; display: inline-flex; align-items: center; gap: 4px; height: 22px; padding: 0 7px; border-radius: 11px;
  font-size: 12px; font-weight: 600; color: var(--c); background: var(--bg-surface); border: 1.5px solid color-mix(in srgb, var(--c) 40%, transparent); }
.epg--strip .epg__badge { padding: 0 4px; height: 20px; }
.epg__spin { width: 11px; height: 11px; }
.epg__dot { width: 7px; height: 7px; border-radius: 50%; background: var(--c); }

.epg__bar { position: absolute; left: 0; right: 0; bottom: 0; height: 5px; overflow: hidden; background: rgba(0, 0, 0, 0.35); }
.epg__bar > i { display: block; height: 100%; width: 0; background: var(--c); }
.is-done .epg__bar > i, .is-failed .epg__bar > i { width: 100%; }
.is-running .epg__bar > i { width: 40%; animation: epg-slide 1.2s ease-in-out infinite; }
@keyframes epg-slide { 0% { transform: translateX(-100%); } 100% { transform: translateX(250%); } }
@media (prefers-reduced-motion: reduce) { .is-running .epg__bar > i { animation: none; width: 100%; opacity: 0.6; } }

.epg__meta { min-height: 18px; display: flex; flex-direction: column; gap: 2px; font-size: 12px; line-height: 1.4; }
.epg__lbl { font-weight: 600; }
.epg__fail { color: var(--red); overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.epg__moved { align-self: flex-start; padding: 0 6px; border-radius: 9px; font-size: 11.5px; color: var(--indigo); background: var(--indigo-dim); border: 1px solid var(--indigo-border); white-space: nowrap; }
.epg__retry { align-self: flex-start; padding: 0; height: auto; font-size: 12px; }
</style>
