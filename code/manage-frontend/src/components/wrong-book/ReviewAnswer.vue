<template>
  <div class="ra">
    <!-- 单选 / 多选 -->
    <div v-if="item.answer_mode === 'single' || item.answer_mode === 'multiple'" class="ra__opts" :class="`ra__opts--${item.answer_mode}`">
      <button v-for="o in item.options ?? []" :key="o.key" type="button" class="ra__opt" :class="{ on: picked.includes(o.key) }" :disabled="disabled" @click="pick(o.key)">
        <span class="ra__k">{{ o.key }}</span><span class="ra__t">{{ o.text }}</span>
      </button>
      <div v-if="item.answer_mode === 'multiple'" class="wb-muted ra__hint">多选题，选出所有正确的选项</div>
    </div>

    <!-- 判断 -->
    <div v-else-if="item.answer_mode === 'judge'" class="ra__judge">
      <button v-for="o in JUDGE" :key="o.value" type="button" class="ra__opt ra__opt--c" :class="{ on: picked[0] === o.value }" :disabled="disabled" @click="pick(o.value)">
        <span class="ra__k">{{ o.icon }}</span><span class="ra__t">{{ o.label }}</span>
      </button>
    </div>

    <!-- 填空：按空数给输入框 -->
    <div v-else-if="item.answer_mode === 'blank'" class="ra__blanks">
      <label v-for="(_, i) in blanks" :key="i" class="ra__blank">
        <span class="wb-muted">{{ blanks.length > 1 ? `第 ${i + 1} 空` : '答案' }}</span>
        <el-input v-model="blanks[i]" :disabled="disabled" placeholder="填写答案" @input="emitValue" />
      </label>
    </div>

    <!-- 应用题 / 拍照题 / 选项拆不出来 -->
    <el-input v-else v-model="text" type="textarea" :rows="5" :disabled="disabled" :maxlength="2000" show-word-limit placeholder="写下你的解题过程和答案" @input="emitValue" />
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { ReviewItem, ReviewSubmitBody } from '@/api/wrongBook'

/** 今日复习的答题区。父组件用 :key="item.id" 保证换题时重置；没填内容时对外给 null（提交按钮据此置灰） */
const props = defineProps<{ item: Pick<ReviewItem, 'answer_mode' | 'options' | 'blank_count'>; disabled?: boolean }>()
const emit = defineEmits<{ (e: 'change', body: ReviewSubmitBody | null): void }>()

const JUDGE = [{ value: '对', label: '对', icon: '√' }, { value: '错', label: '错', icon: '×' }]
const picked = ref<string[]>([])
const blanks = ref<string[]>(Array.from({ length: props.item.answer_mode === 'blank' ? Math.max(1, props.item.blank_count ?? 1) : 0 }, () => ''))
const text = ref('')

function pick(key: string) {
  if (props.item.answer_mode === 'multiple') picked.value = picked.value.includes(key) ? picked.value.filter((k) => k !== key) : [...picked.value, key].sort()
  else picked.value = [key]
  emitValue()
}

function emitValue() {
  const m = props.item.answer_mode
  if (m === 'blank') return emit('change', blanks.value.some((b) => b.trim()) ? { student_answers: blanks.value.map((b) => b.trim()) } : null)
  if (m === 'text') return emit('change', text.value.trim() ? { student_answer: text.value.trim() } : null)
  emit('change', picked.value.length ? { student_answer: picked.value.join('') } : null)
}
</script>

<style scoped>
.ra { margin-top: 14px; --line: color-mix(in srgb, var(--text-3) 45%, transparent); }
.ra__opts { display: flex; flex-direction: column; gap: 10px; }
.ra__judge { display: flex; gap: 12px; }
/* 选项：独立的一块——有底色、可见的边框、足够的间距；底色由外层用 --opt-bg 指定（放在深色卡片里时用更亮的底，让选项浮起来） */
.ra__opt { display: flex; align-items: flex-start; gap: 12px; padding: 11px 14px; border-radius: 6px; font: inherit; font-size: 14.5px; line-height: 1.6; text-align: left; cursor: pointer;
  color: var(--text-1); background: var(--opt-bg, color-mix(in srgb, var(--text-3) 8%, transparent)); border: 1px solid var(--line); transition: background 0.15s, border-color 0.15s, box-shadow 0.15s; }
.ra__opt--c { align-items: center; flex: 1; justify-content: center; padding: 12px; font-weight: 600; }
.ra__opt:hover:not(:disabled) { border-color: var(--indigo); background: color-mix(in srgb, var(--indigo) 7%, var(--opt-bg, transparent)); }
.ra__opt:focus-visible { outline: 2px solid var(--indigo); outline-offset: 2px; }
.ra__opt.on { border-color: var(--indigo); box-shadow: 0 0 0 1px var(--indigo); background: color-mix(in srgb, var(--indigo) 14%, var(--opt-bg, transparent)); }
.ra__opt:disabled { cursor: not-allowed; opacity: 0.7; }
.ra__k { flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px; margin-top: 1px; border-radius: 50%; font-size: 12.5px; font-weight: 700; color: var(--text-2); border: 1.5px solid var(--line); background: transparent; }
.ra__opts--multiple .ra__k { border-radius: 4px; }      /* 多选用方块、单选用圆，一眼分清 */
.ra__opt.on .ra__k { color: #fff; background: var(--indigo); border-color: var(--indigo); }
.ra__t { min-width: 0; word-break: break-word; white-space: pre-wrap; }
.ra__hint { font-size: 12px; }
.ra__blanks { display: flex; flex-direction: column; gap: 10px; }
.ra__blank { display: flex; align-items: center; gap: 10px; }
.ra__blank > span { flex-shrink: 0; width: 48px; font-size: 13px; }
</style>
