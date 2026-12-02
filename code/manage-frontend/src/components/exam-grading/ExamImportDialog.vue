<template>
  <el-dialog :model-value="modelValue" title="全部错题入本" width="560px" align-center @update:model-value="(v: boolean) => emit('update:modelValue', v)">
    <el-alert v-if="failed.length" type="warning" :closable="false" show-icon class="eid__fail"
              :title="`有 ${failed.length} 题没入成功，可以直接再点一次「确认入本」重试`">
      <div v-for="f in failed" :key="f.question_id" class="eid__failrow">第 {{ seqOf(f.question_id) }} 题：{{ f.reason }}</div>
    </el-alert>
    <p class="wb-sub eid__lead">下面这些题会加入错题本，之后按间隔复习。不需要的可以取消勾选。</p>
    <el-empty v-if="!candidates.length" description="没有需要入本的题" :image-size="48" />
    <div v-else class="eid__list">
      <el-checkbox :model-value="allChecked" :indeterminate="indeterminate" @change="toggleAll">全选（{{ checked.length }}/{{ candidates.length }}）</el-checkbox>
      <el-checkbox-group v-model="checked" class="eid__group">
        <el-checkbox v-for="q in candidates" :key="q.id" :value="q.id" class="eid__row">
          <span class="wb-mono eid__no">第 {{ labels?.[q.id] ?? q.seq_no }} 题</span>
          <ExamResultTag :result="q.result" />
          <span class="eid__stem">{{ q.stem_text.slice(0, 30) }}{{ q.stem_text.length > 30 ? '…' : '' }}</span>
        </el-checkbox>
      </el-checkbox-group>
    </div>
    <template #footer>
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :disabled="!checked.length" :loading="loading" @click="emit('confirm', checked)">确认入本（{{ checked.length }} 题）</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ExamResultTag from './ExamResultTag.vue'
import type { ExamQuestion } from '@/types/examGrading'
import '@/views/wrong-book/wrongBook.css'

/** 「全部错题入本」确认框：列出可入本的题（默认全选，可取消勾选）；失败的题列在上方，候选列表刷新后仍在，可直接再点确认重试 */
const props = defineProps<{ modelValue: boolean; candidates: ExamQuestion[]; loading?: boolean; failed: { question_id: string; reason: string }[]; labels?: Record<string, string> }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void; (e: 'confirm', ids: string[]): void }>()

const checked = ref<string[]>([])
watch(() => [props.modelValue, props.candidates], () => {          // 每次打开或候选变化：默认全选
  if (props.modelValue) checked.value = props.candidates.map((q) => q.id)
}, { immediate: true })

const allChecked = computed(() => !!props.candidates.length && checked.value.length === props.candidates.length)
const indeterminate = computed(() => checked.value.length > 0 && !allChecked.value)
function toggleAll(v: unknown) { checked.value = v ? props.candidates.map((q) => q.id) : [] }
const seqOf = (id: string) => { const q = props.candidates.find((x) => x.id === id); return q ? (props.labels?.[q.id] ?? q.seq_no) : '?' }
</script>

<style scoped>
.eid__fail { margin-bottom: 12px; }
.eid__failrow { font-size: 12.5px; line-height: 1.6; }
.eid__lead { margin: 0 0 10px; font-size: 13px; }
.eid__list { display: flex; flex-direction: column; gap: 6px; max-height: 340px; overflow-y: auto; }
.eid__group { display: flex; flex-direction: column; gap: 2px; }
.eid__row { height: auto; margin-right: 0; padding: 4px 0; }
.eid__no { margin-right: 8px; }
.eid__stem { margin-left: 8px; color: var(--text-2); }
</style>
