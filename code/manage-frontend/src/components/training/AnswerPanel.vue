<template>
  <div class="ap" :class="{ 'is-readonly': readonly }">
    <!-- 选择类：单选 / 多选 / 判断 -->
    <div v-if="mode === 'single' || mode === 'multi'" class="ap__opts">
      <button v-for="o in options" :key="o.key" type="button" class="ap__opt" :class="{ 'is-on': isOn(o.key) }" :disabled="readonly" @click="pick(o.key)">
        <span class="ap__key" :class="{ 'is-multi': mode === 'multi' }">{{ o.key }}</span>
        <span class="ap__txt">{{ o.text }}</span>
      </button>
    </div>
    <div v-else-if="mode === 'tf'" class="ap__tf">
      <button v-for="t in TF_OPTIONS" :key="t" type="button" class="ap__opt ap__opt--tf" :class="{ 'is-on': isOn(t) }" :disabled="readonly" @click="pick(t)">
        <span class="ap__txt">{{ t }}</span>
      </button>
    </div>

    <!-- 填空：按空数逐行 -->
    <div v-else-if="mode === 'fill'" class="ap__blanks">
      <label v-for="(b, i) in modelValue.blanks" :key="i" class="ap__blank">
        <span class="ap__bno wb-mono">{{ i + 1 }}</span>
        <el-input :model-value="b" :disabled="readonly" placeholder="填写答案" @focus="onFocus($event, 'blank-' + i)" @input="(v: string) => setBlank(i, v)" />
      </label>
    </div>

    <!-- 应用题：解题过程 + 最终答案 -->
    <div v-else-if="mode === 'application'" class="ap__app">
      <div class="wb-field"><label>解题过程</label>
        <el-input :model-value="modelValue.text" type="textarea" :rows="6" resize="none" maxlength="3000" show-word-limit :disabled="readonly" placeholder="写出你的思路和步骤，解析会更有针对性"
          @focus="onFocus($event, 'text')" @input="(v: string) => patch({ text: v })" />
      </div>
      <div class="wb-field"><label>最终答案</label>
        <el-input :model-value="modelValue.final" :disabled="readonly" placeholder="填写最终答案" @focus="onFocus($event, 'final')" @input="(v: string) => patch({ final: v })" />
      </div>
    </div>

    <!-- 其它：多行文本 -->
    <el-input v-else :model-value="modelValue.text" type="textarea" :rows="7" resize="none" maxlength="3000" show-word-limit :disabled="readonly" :placeholder="placeholder"
      @focus="onFocus($event, 'text')" @input="(v: string) => patch({ text: v })" />

    <!-- 数学符号快捷条（手机以外也方便：键盘打不出的 ×、√、²、≤ 等） -->
    <div v-if="showSymbols" class="ap__sym">
      <span class="ap__symt">符号</span>
      <button v-for="s in MATH_SYMBOLS" :key="s" type="button" class="ap__symb" @mousedown.prevent @click="insertSymbol(s)">{{ s }}</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import type { TrainingQuestion } from '@/api/learning'
import { MATH_SYMBOLS, TF_OPTIONS, answerMode, type AnswerState } from '@/utils/trainingAnswer'
import '@/views/wrong-book/wrongBook.css'

const props = defineProps<{ question: TrainingQuestion; modelValue: AnswerState; readonly?: boolean }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: AnswerState): void }>()

const mode = computed(() => answerMode(props.question))
const qType = computed(() => String(props.question.question_type || '').toUpperCase())
const options = computed(() => props.question.options ?? [])
const patch = (p: Partial<AnswerState>) => emit('update:modelValue', { ...props.modelValue, ...p })
const setBlank = (i: number, v: string) => patch({ blanks: props.modelValue.blanks.map((b, k) => (k === i ? v : b)) })
const isOn = (k: string) => props.modelValue.selected.includes(k)
function pick(k: string) {
  if (props.readonly) return
  if (mode.value === 'multi') { const set = new Set(props.modelValue.selected); set.has(k) ? set.delete(k) : set.add(k); patch({ selected: [...set] }) }
  else patch({ selected: [k] })
}

const placeholder = computed(() => {
  switch (qType.value) {
    case 'SINGLE_CHOICE': return '请输入你选择的选项字母，例如：B'
    case 'MULTIPLE_CHOICE': return '请输入所有正确选项的字母，例如：AC（顺序不限）'
    case 'FILL_BLANK': return '如果有多个空，请按顺序作答，空与空之间用逗号或分号分隔'
    default: return '在此输入你的解题过程和答案…'
  }
})

// ── 符号快捷条：把符号插到最近聚焦的输入框的光标处 ──
const showSymbols = computed(() => {
  if (props.readonly) return false
  if (mode.value === 'fill' || mode.value === 'application') return true
  return mode.value === 'text' && !['SINGLE_CHOICE', 'MULTIPLE_CHOICE'].includes(qType.value)
})
type Field = HTMLInputElement | HTMLTextAreaElement
const last = ref<{ el: Field; key: string } | null>(null)
function onFocus(e: Event, key: string) { last.value = { el: e.target as Field, key } }
function valueOf(key: string): string {
  if (key === 'text') return props.modelValue.text
  if (key === 'final') return props.modelValue.final
  return props.modelValue.blanks[Number(key.split('-')[1])] ?? ''
}
function setValue(key: string, v: string) {
  if (key === 'text') patch({ text: v }); else if (key === 'final') patch({ final: v }); else setBlank(Number(key.split('-')[1]), v)
}
function insertSymbol(sym: string) {
  const t = last.value ?? { el: null as unknown as Field, key: mode.value === 'fill' ? 'blank-0' : 'text' }
  const v = valueOf(t.key)
  const pos = t.el && typeof t.el.selectionStart === 'number' ? t.el.selectionStart : v.length
  setValue(t.key, v.slice(0, pos) + sym + v.slice(pos))
  nextTick(() => { if (t.el) { t.el.focus(); t.el.setSelectionRange(pos + sym.length, pos + sym.length) } })
}
</script>

<style scoped>
.ap__opts { display: grid; gap: 8px; }
.ap__tf { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.ap__opt { display: flex; align-items: center; gap: 12px; padding: 11px 14px; border: 1px solid var(--border-hover); border-radius: 4px; background: var(--bg-surface); font: inherit; font-size: 14px; line-height: 1.6; color: var(--text-1); text-align: left; cursor: pointer; transition: border-color 0.15s, background 0.15s; }
.ap__opt:hover:not(:disabled) { border-color: var(--indigo); }
.ap__opt.is-on { border-color: var(--indigo); background: color-mix(in srgb, var(--indigo) 8%, transparent); }
.ap__opt:disabled { cursor: default; }
.ap__opt--tf { justify-content: center; font-weight: 600; }
.ap__key { flex-shrink: 0; display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%; border: 1.5px solid var(--border-strong); font-size: 12.5px; font-weight: 700; color: var(--text-2); }
.ap__key.is-multi { border-radius: 4px; }
.is-on .ap__key { color: #fff; border-color: var(--indigo); background: var(--indigo); }
.ap__txt { min-width: 0; word-break: break-word; }
.ap__blanks { display: grid; gap: 10px; }
.ap__blank { display: flex; align-items: center; gap: 10px; }
.ap__bno { flex-shrink: 0; display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%; font-size: 12px; color: var(--text-2); background: color-mix(in srgb, var(--text-3) 14%, transparent); }
.ap__app { display: grid; gap: 14px; }
.ap__sym { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 12px; padding-top: 12px; border-top: 1px dashed var(--border-hover); }
.ap__symt { margin-right: 4px; font-size: 12px; color: var(--text-3); }
.ap__symb { min-width: 30px; height: 28px; padding: 0 6px; border: 1px solid var(--border-hover); border-radius: 4px; background: var(--bg-surface); font: inherit; font-size: 14px; color: var(--text-1); cursor: pointer; }
.ap__symb:hover { border-color: var(--indigo); color: var(--indigo); }
</style>
