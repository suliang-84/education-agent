<template>
  <AppDrawer :model-value="modelValue" size="480px" title="补充年级和学期" icon="profile" :close-on-click-modal="!required" :show-close="!required" @update:model-value="onToggle">
    <div class="gs">
      <p class="gs__tip">训练题按你<b>当前的年级和学期</b>来抽取。选好后会保存到你的资料里，以后不用再选。</p>
      <div class="wb-field"><label><b class="wb-req">*</b>年级</label>
        <WbSeg v-model="pickGrade" :options="gradeOptions.map((o) => ({ label: o.name, value: o.code }))" />
      </div>
      <div class="wb-field"><label><b class="wb-req">*</b>学期</label>
        <WbSeg v-model="pickSemester" :options="semesterOptions.map((o) => ({ label: o.name, value: o.code }))" />
      </div>
      <p v-if="error" class="gs__err">{{ error }}</p>
    </div>
    <template #footer>
      <div class="gs__foot">
        <el-button @click="cancel">{{ required ? '返回' : '取消' }}</el-button>
        <el-button type="primary" :loading="saving" @click="save"><SvgIcon name="save" :size="14" style="margin-right: 6px" />保存</el-button>
      </div>
    </template>
  </AppDrawer>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import AppDrawer from '@/components/AppDrawer.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import { profileApi, type GradeOption } from '@/api/learning'
import '@/views/wrong-book/wrongBook.css'

/** 补充 / 修改年级学期（训练、收藏夹、随机 / 智能训练共用）。required：缺资料时必须选，只能「返回」 */
const props = defineProps<{ modelValue: boolean; required?: boolean; gradeOptions: GradeOption[]; semesterOptions: GradeOption[]; grade?: string; semester?: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void; (e: 'saved'): void; (e: 'cancel'): void }>()

const pickGrade = ref(''), pickSemester = ref(''), error = ref(''), saving = ref(false)
watch(() => props.modelValue, (v) => { if (v) { pickGrade.value = props.grade ?? ''; pickSemester.value = props.semester ?? ''; error.value = '' } }, { immediate: true })

function cancel() { emit('update:modelValue', false); emit('cancel') }
function onToggle(v: boolean) { if (!v) cancel() }
async function save() {
  if (!pickGrade.value || !pickSemester.value) { error.value = !pickGrade.value ? '请选择年级' : '请选择学期'; return }
  saving.value = true
  try {
    await profileApi.updateMe({ grade: pickGrade.value, semester: pickSemester.value })
    emit('update:modelValue', false)
    emit('saved')
  } catch { error.value = '保存失败，请重试' } finally { saving.value = false }
}
</script>

<style scoped>
.gs { display: flex; flex-direction: column; gap: 18px; }
.gs__tip { margin: 0; font-size: 13px; line-height: 1.7; color: var(--text-2); }
.gs__tip b { color: var(--text-1); }
.gs__err { margin: 0; font-size: 12.5px; color: var(--red); }
.gs__foot { display: flex; justify-content: flex-end; gap: 15px; }
</style>
