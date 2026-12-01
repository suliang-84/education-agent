<template>
  <div class="fb">
    <!-- 进度：草稿 → 待审核 → 待启用 → 已启用；当前阶段高亮，已完成的打勾 -->
    <ol class="fb__stages" aria-label="实验流程">
      <li v-for="(s, i) in STAGES" :key="s.key" :class="{ done: i < idx || (i === idx && lab.status === 'published'), on: i === idx && lab.status !== 'published' }">
        <i>{{ i < idx || (i === idx && lab.status === 'published') ? '✓' : i + 1 }}</i>{{ s.text }}
      </li>
      <li v-if="lab.status === 'offline'" class="off"><i>!</i>已停用</li>
    </ol>
    <p v-if="rejected" class="fb__rej">上次审核被驳回{{ rejectNote ? `：${rejectNote}` : '' }}，修改后重新提交。</p>

    <div v-if="canOperate" class="fb__acts">
      <el-button :type="step.tone === 'primary' ? 'primary' : step.tone === 'warn' ? 'warning' : 'default'" :loading="busy || pending" :disabled="disabled" :title="step.tip" @click="run">
        {{ pending ? '自检中…' : step.label }}
      </el-button>
    </div>
    <LabReviewDrawer v-if="reviewRow" v-model="reviewOpen" :lab-id="lab.id" :version="reviewRow" @done="changed" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import LabReviewDrawer from './LabReviewDrawer.vue'
import { labManageApi, type LabDetail, type LabVersionRow } from '@/api/labManage'
import { useAuthStore } from '@/stores/auth'
import { nextStep, STAGES, stageIndex } from './labFlow'

/** 状态感知的流程操作条：不管在详情页还是 AI 创建页，顶部永远只显示「当前状态下该做的下一步」，就地完成，不用跳页 */
const props = defineProps<{ lab: LabDetail; /** 外部在忙（如 AI 正在生成 / 自检） */ pending?: boolean; disabled?: boolean }>()
const emit = defineEmits<{ (e: 'changed'): void; (e: 'ai'): void }>()
const auth = useAuthStore()
const busy = ref(false)
const reviewOpen = ref(false)

const idx = computed(() => stageIndex(props.lab.status))
const step = computed(() => nextStep(props.lab))
const canOperate = computed(() => auth.isSuperAdmin)
const cvRow = computed<LabVersionRow | null>(() => props.lab.versions.find((v) => v.id === props.lab.current_version_id) ?? null)
const reviewRow = computed(() => (cvRow.value?.review_status === 'pending' ? cvRow.value : null))
const rejected = computed(() => cvRow.value?.review_status === 'rejected')
const rejectNote = computed(() => cvRow.value?.review_note ?? '')

function changed() { emit('changed') }
async function act(fn: () => Promise<unknown>, ok: string) {
  busy.value = true
  try { await fn(); ElMessage.success(ok); emit('changed') } catch { /* 请求拦截器已提示 */ } finally { busy.value = false }
}
async function run() {
  const cv = props.lab.current_version
  switch (step.value.key) {
    case 'ai': emit('ai'); break
    case 'submit': if (cv) await act(() => labManageApi.submit(props.lab.id, cv.id), '已提交审核，等待审核'); break
    case 'review': reviewOpen.value = true; break
    case 'publish': if (cv) await act(() => labManageApi.publish(props.lab.id, cv.id), '已启用，学生端可见'); break
    case 'offline':
      try { await ElMessageBox.confirm('停用后学生端立即看不到这个实验，数据不会删除，可以随时重新启用。', '停用实验', { type: 'warning', confirmButtonText: '停用' }) } catch { return }
      await act(() => labManageApi.offline(props.lab.id), '已停用')
      break
  }
}
defineExpose({ openReview: () => { if (reviewRow.value) reviewOpen.value = true } })
</script>

<style scoped>
.fb { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 16px; }
.fb__stages { display: flex; align-items: center; gap: 4px; margin: 0; padding: 0; list-style: none; }
.fb__stages li { display: inline-flex; align-items: center; gap: 5px; padding: 0 4px; font-size: 12.5px; color: var(--text-3); white-space: nowrap; }
.fb__stages li + li::before { content: ''; width: 16px; height: 1px; margin-right: 4px; background: var(--border-hover, var(--border)); }
.fb__stages i { display: grid; place-items: center; width: 18px; height: 18px; border-radius: 50%; font-style: normal; font-size: 11px; font-weight: 700; background: color-mix(in srgb, var(--text-3) 22%, transparent); }
.fb__stages li.done { color: var(--text-2); }
.fb__stages li.done i { color: #fff; background: var(--green); }
.fb__stages li.on { font-weight: 600; color: var(--text-1); }
.fb__stages li.on i { color: #fff; background: var(--indigo); }
.fb__stages li.off { color: var(--text-2); }
.fb__stages li.off i { color: #fff; background: var(--text-3); }
.fb__rej { flex-basis: 100%; margin: 0; font-size: 12.5px; color: var(--red); }
.fb__acts { display: flex; gap: 8px; }
</style>
