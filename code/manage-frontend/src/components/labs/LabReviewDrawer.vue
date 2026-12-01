<template>
  <AppDrawer :model-value="modelValue" size="460px" :modal="false" :lock-scroll="false" :title="`审核 v${version?.version_no ?? ''}`" icon="wb_check_list" @update:model-value="emit('update:modelValue', $event)">
    <div v-if="version" class="rv">
      <p class="rv__lead">请一边操作左侧的实验预览，一边逐项确认。<b>全部勾选才能通过</b>；驳回必须写原因，原因会显示在版本记录里，方便据此修改。</p>

      <div class="rv__meta">
        <span>自检：<i :style="{ color: CHECK_COLOR[version.check_status] }">{{ CHECK_TEXT[version.check_status] }}</i></span>
        <span v-if="version.change_note">改动说明：{{ version.change_note }}</span>
      </div>

      <div class="rv__list">
        <el-checkbox v-for="(t, i) in REVIEW_CHECKLIST" :key="i" v-model="ticks[i]" class="rv__item">{{ t }}</el-checkbox>
      </div>
      <el-button link type="primary" @click="all">{{ allChecked ? '取消全选' : '全部勾选' }}</el-button>

      <div class="wb-field rv__note"><label>审核意见{{ rejecting ? '（驳回必填）' : '（选填）' }}</label>
        <el-input v-model="note" type="textarea" :rows="3" maxlength="500" show-word-limit resize="none" :placeholder="rejecting ? '写明哪里不对，例如：周期公式缺少 2π' : '通过时可以留一句备注'" />
      </div>
    </div>

    <template #footer>
      <div class="rv__foot">
        <el-button @click="emit('update:modelValue', false)">取消</el-button>
        <el-button type="danger" plain :loading="busy === 'reject'" :disabled="!!busy" @click="submit('reject')">驳回</el-button>
        <el-button :loading="busy === 'approve'" :disabled="!!busy || !allChecked" :title="allChecked ? '' : '审核清单需要全部勾选'" @click="submit('approve')">仅通过</el-button>
        <el-button type="primary" :loading="busy === 'publish'" :disabled="!!busy || !allChecked" :title="allChecked ? '通过后直接启用，学生端立即可见' : '审核清单需要全部勾选'" @click="submit('publish')">通过并启用</el-button>
      </div>
    </template>
  </AppDrawer>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import AppDrawer from '@/components/AppDrawer.vue'
import { labManageApi, type LabVersionRow } from '@/api/labManage'
import { CHECK_COLOR, CHECK_TEXT, REVIEW_CHECKLIST } from './labStatus'
import '@/views/wrong-book/wrongBook.css'

/** 审核一个待审核版本：7 项清单全部勾选才能通过；驳回必须填原因（12 §15.5） */
const props = defineProps<{ modelValue: boolean; labId: number; version: LabVersionRow | null }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void; (e: 'done'): void }>()

const ticks = ref<boolean[]>(REVIEW_CHECKLIST.map(() => false))
const note = ref('')
const busy = ref<'approve' | 'reject' | 'publish' | null>(null)
const allChecked = computed(() => ticks.value.every(Boolean))
const rejecting = ref(false)

watch(() => props.modelValue, (open) => { if (open) { ticks.value = REVIEW_CHECKLIST.map(() => false); note.value = ''; rejecting.value = false } })
const all = () => { const v = !allChecked.value; ticks.value = REVIEW_CHECKLIST.map(() => v) }

async function submit(mode: 'approve' | 'reject' | 'publish') {
  const decision = mode === 'reject' ? 'reject' : 'approve'
  if (decision === 'reject') {
    rejecting.value = true
    if (!note.value.trim()) return void ElMessage.warning('驳回需要填写原因')
  }
  if (!props.version) return
  busy.value = mode
  try {
    await labManageApi.review(props.labId, props.version.id, { decision, note: note.value.trim() || undefined, checked: ticks.value.filter(Boolean).length })
    if (mode === 'publish') await labManageApi.publish(props.labId, props.version.id)
    ElMessage.success(mode === 'publish' ? '审核通过并已启用，学生端可见' : decision === 'approve' ? '审核通过，可以启用了' : '已驳回')
    emit('done'); emit('update:modelValue', false)
  } catch { /* 请求拦截器已提示 */ } finally { busy.value = null }
}
</script>

<style scoped>
.rv { display: flex; flex-direction: column; gap: 12px; }
.rv__lead { margin: 0; font-size: 13px; line-height: 1.7; color: var(--text-2); }
.rv__lead b { color: var(--text-1); }
.rv__meta { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12.5px; color: var(--text-3); }
.rv__meta i { font-style: normal; font-weight: 600; }
.rv__list { display: flex; flex-direction: column; gap: 2px; padding: 8px 12px; border: 1px solid var(--border); border-radius: 6px; }
.rv__item { height: auto; min-height: 30px; margin-right: 0; white-space: normal; line-height: 1.6; }
.rv__item :deep(.el-checkbox__label) { white-space: normal; font-size: 13.5px; color: var(--text-1); }
.rv__foot { display: flex; justify-content: flex-end; gap: 15px; }
</style>
