<template>
  <AppDrawer :model-value="modelValue" size="640px" title="新建我的实验" icon="add" @update:model-value="emit('update:modelValue', $event)">
    <div class="lf">
      <section class="lf__sec">
        <h4>基本信息</h4>
        <div class="lf__grid">
          <div class="wb-field"><label><b class="wb-req">*</b>名称</label>
            <el-input v-model="form.name" maxlength="60" show-word-limit placeholder="例如：弹簧振子的周期" />
          </div>
          <div class="wb-field"><label><b class="wb-req">*</b>学科</label>
            <WbSeg v-model="form.subject" :options="Object.entries(SUBJECT_LABEL).map(([value, label]) => ({ label, value: value as LabSubject }))" />
          </div>
          <div class="wb-field lf__full"><label>一句话简介</label>
            <el-input v-model="form.summary" type="textarea" :rows="2" resize="none" maxlength="120" show-word-limit placeholder="这个实验做什么" />
          </div>
        </div>
      </section>

      <section class="lf__ai">
        <SvgIcon name="sparkle" :size="18" />
        <div>
          <b>创建后进入「AI 创建」</b>
          <p>用对话描述你想要的实验，AI 生成后右边实时预览、可以继续改。做出来的实验只有你自己能看到和使用。</p>
        </div>
      </section>
    </div>

    <template #footer>
      <div class="lf__foot">
        <el-button @click="emit('update:modelValue', false)">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!form.name.trim()" @click="save"><template #icon><SvgIcon name="save" :size="14" /></template>创建并 AI 生成</el-button>
      </div>
    </template>
  </AppDrawer>
</template>

<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import AppDrawer from '@/components/AppDrawer.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import { labMineApi } from '@/api/lab'
import type { LabSubject } from '@/api/labManage'
import { SUBJECT_LABEL } from './registry'
import '@/views/wrong-book/wrongBook.css'

/** 学生新建自己的实验：侧滑窗（和管理员的「新增实验」同一套），创建后进入 AI 创建页 */
const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void; (e: 'created', id: number): void }>()

const saving = ref(false)
const form = reactive<{ name: string; subject: LabSubject; summary: string }>({ name: '', subject: 'physics', summary: '' })
watch(() => props.modelValue, (open) => { if (open) Object.assign(form, { name: '', subject: 'physics', summary: '' }) })

async function save() {
  if (!form.name.trim()) return
  saving.value = true
  try {
    const { id } = await labMineApi.create({ name: form.name.trim(), subject: form.subject, grade: null, summary: form.summary.trim() })
    emit('created', id)
  } catch { /* 请求拦截器已提示（如数量已达上限） */ } finally { saving.value = false }
}
</script>

<style scoped>
.lf { display: flex; flex-direction: column; gap: 18px; }
.lf__sec h4 { margin: 0 0 10px; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-3); }
.lf__grid { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 12px 14px; }
.lf__full { grid-column: 1 / -1; }
.lf__ai { display: flex; gap: 12px; padding: 14px 16px; border: 1px solid color-mix(in srgb, var(--indigo) 28%, transparent); border-radius: 8px; background: linear-gradient(135deg, color-mix(in srgb, var(--indigo) 8%, transparent), color-mix(in srgb, var(--indigo) 2%, transparent)); }
.lf__ai > :deep(.svg-icon) { flex-shrink: 0; margin-top: 2px; color: var(--indigo); }
.lf__ai b { font-size: 14px; color: var(--text-1); }
.lf__ai p { margin: 4px 0 0; font-size: 12.5px; line-height: 1.7; color: var(--text-2); }
.lf__foot { display: flex; justify-content: flex-end; gap: 15px; }
</style>
