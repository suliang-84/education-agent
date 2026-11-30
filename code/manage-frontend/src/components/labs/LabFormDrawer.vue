<template>
  <AppDrawer :model-value="modelValue" size="640px" :title="isEdit ? '编辑实验' : '新增实验'" :icon="isEdit ? 'edit' : 'add'" @update:model-value="emit('update:modelValue', $event)">
    <div v-loading="loading" class="lf">
      <section class="lf__sec">
        <h4>基本信息</h4>
        <div class="lf__grid">
          <div class="wb-field lf__full"><label><b class="wb-req">*</b>名称</label>
            <el-input v-model="form.name" maxlength="60" show-word-limit placeholder="例如：弹簧振子" />
          </div>
          <div class="wb-field"><label><b class="wb-req">*</b>学科</label>
            <WbSeg v-model="form.subject" :options="Object.entries(SUBJECT_LABEL).map(([value, label]) => ({ label, value: value as LabSubject }))" />
          </div>
          <div class="wb-field"><label>适用年级</label>
            <el-select v-model="form.grade" clearable allow-create filterable placeholder="选择或输入" style="width: 100%">
              <el-option v-for="g in GRADES" :key="g" :label="g" :value="g" />
            </el-select>
          </div>
          <div class="wb-field lf__full"><label>一句话简介</label>
            <el-input v-model="form.summary" maxlength="120" show-word-limit placeholder="学生一眼看懂这个实验做什么" />
          </div>
          <div class="wb-field"><label>排序值</label>
            <el-input-number v-model="form.sort_order" :min="0" :max="100000" :step="10" controls-position="right" style="width: 100%" />
            <span class="lf__tip">数字越小越靠前</span>
          </div>
        </div>
      </section>

      <section v-if="!isEdit && !showSpec" class="lf__ai">
        <SvgIcon name="sparkle" :size="18" />
        <div>
          <b>保存后进入「AI 创建」</b>
          <p>用对话描述你想要的实验，AI 生成规格，右边实时预览、继续改稿。</p>
          <button type="button" class="lf__link" @click="showSpec = true">我已经有规格 JSON，直接导入</button>
        </div>
      </section>

      <section v-else class="lf__sec">
        <div class="lf__spec-h">
          <h4>{{ isEdit ? '实验规格（修改后保存为新版本）' : '导入已有规格' }}</h4>
          <el-dropdown v-if="!isEdit" trigger="click" @command="loadSample">
            <button type="button" class="lf__link">载入示例 ▾</button>
            <template #dropdown><el-dropdown-menu><el-dropdown-item v-for="s in LAB_SPECS" :key="s.meta.code" :command="s.meta.code">{{ s.meta.name }}</el-dropdown-item></el-dropdown-menu></template>
          </el-dropdown>
        </div>
        <el-input v-model="specText" type="textarea" :rows="11" resize="none" class="lf__spec" :placeholder="'粘贴实验规格 JSON（schema_version 1.x）。\n规格怎么写见设计书 §14；AI 创建功能上线后会自动生成。'" @input="result = null" />
        <div class="lf__chk">
          <el-button size="small" :disabled="!specText.trim()" @click="runCheck"><template #icon><SvgIcon name="check_circle" :size="13" /></template>自检</el-button>
          <span v-if="result" class="lf__res" :class="result.ok ? 'is-ok' : 'is-bad'">{{ result.ok ? '自检通过：结构、表达式、数值稳定性都没问题' : `自检未通过，共 ${result.issues.length} 个问题（仍可保存为草稿，但不能提交审核）` }}</span>
        </div>
        <ul v-if="result && !result.ok" class="lf__issues">
          <li v-for="(i, k) in result.issues.slice(0, 8)" :key="k"><code>{{ i.path || '（整体）' }}</code>{{ i.message }}</li>
          <li v-if="result.issues.length > 8" class="wb-muted">还有 {{ result.issues.length - 8 }} 个问题未显示</li>
        </ul>
        <div v-if="isEdit && specChanged" class="wb-field lf__note"><label>这次改了什么（选填）</label>
          <el-input v-model="changeNote" maxlength="200" show-word-limit placeholder="例如：弹簧加粗，增加速度箭头" />
        </div>
      </section>
    </div>

    <template #footer>
      <div class="lf__foot">
        <el-button @click="emit('update:modelValue', false)">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save"><template #icon><SvgIcon name="save" :size="14" /></template>{{ isEdit ? '保存' : specText.trim() ? '保存为草稿' : '保存并用 AI 创建' }}</el-button>
      </div>
    </template>
  </AppDrawer>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import AppDrawer from '@/components/AppDrawer.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import { labManageApi, type CheckReport, type LabSubject } from '@/api/labManage'
import { selfCheck } from './engine/selfcheck'
import type { LabSpec } from './engine'
import { LAB_SPECS, SUBJECT_LABEL } from './registry'
import { GRADES } from './labStatus'
import '@/views/wrong-book/wrongBook.css'

/** 新增 / 编辑实验：基本信息 + 规格（JSON）。保存前在前端跑框架自检，检查报告随版本一起存档（提交审核的前提）。
 *  编辑时改了规格 = 保存为新版本，旧版本保留；只改基本信息不产生新版本。 */
const props = defineProps<{ modelValue: boolean; labId: number | null }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void; (e: 'saved', id: number | null, goAi?: boolean): void }>()

const isEdit = computed(() => props.labId !== null)
const loading = ref(false)
const saving = ref(false)
const form = reactive<{ name: string; subject: LabSubject; grade: string | null; summary: string; sort_order: number }>({ name: '', subject: 'physics', grade: null, summary: '', sort_order: 100 })
const specText = ref('')
const originalSpec = ref('')
const changeNote = ref('')
const result = ref<CheckReport | null>(null)
const showSpec = ref(false)
let original = { name: '', subject: 'physics' as LabSubject, grade: null as string | null, summary: '', sort_order: 100 }

const normalized = (t: string) => { try { return JSON.stringify(JSON.parse(t)) } catch { return t } }
const specChanged = computed(() => normalized(specText.value) !== originalSpec.value)

watch(() => props.modelValue, async (open) => {
  if (!open) return
  result.value = null; changeNote.value = ''; showSpec.value = false
  if (!isEdit.value) {
    Object.assign(form, { name: '', subject: 'physics', grade: null, summary: '', sort_order: 100 }); specText.value = ''; originalSpec.value = ''
    return
  }
  loading.value = true
  try {
    const d = await labManageApi.detail(props.labId!)
    Object.assign(form, { name: d.name, subject: d.subject, grade: d.grade, summary: d.summary, sort_order: d.sort_order })
    original = { name: d.name, subject: d.subject, grade: d.grade, summary: d.summary, sort_order: d.sort_order }
    if (d.current_version_id) {
      const v = await labManageApi.version(d.id, d.current_version_id)
      specText.value = JSON.stringify(v.spec, null, 2); originalSpec.value = JSON.stringify(v.spec)
    }
  } catch { emit('update:modelValue', false) } finally { loading.value = false }
})

function parseSpec(): LabSpec | null {
  try { return JSON.parse(specText.value) as LabSpec } catch {
    result.value = { ok: false, issues: [{ path: '', message: 'JSON 格式错误，请检查括号和逗号' }] }
    return null
  }
}
function runCheck(): CheckReport | null {
  const s = parseSpec(); if (!s) return null
  const r = selfCheck(s)
  result.value = { ok: r.ok, issues: r.issues }
  return result.value
}
function loadSample(code: string) {
  const s = LAB_SPECS.find((x) => x.meta.code === code); if (!s) return
  const copy = JSON.parse(JSON.stringify(s)) as LabSpec
  copy.meta.code = `${code}-${Math.random().toString(36).slice(2, 5)}`      // 示例的标识已被内置实验占用，换一个新的
  specText.value = JSON.stringify(copy, null, 2); form.name ||= `${s.meta.name}（副本）`; form.subject = s.meta.subject; form.grade ||= s.meta.grade ?? null
  result.value = null
}

async function save() {
  if (!form.name.trim()) return void ElMessage.warning('请填写实验名称')
  saving.value = true
  try {
    if (!isEdit.value) {
      if (!specText.value.trim()) {       // 没有规格：只建基本信息，进入 AI 创建页生成
        const { id } = await labManageApi.create({ name: form.name.trim(), subject: form.subject, grade: form.grade, summary: form.summary.trim(), sort_order: form.sort_order })
        ElMessage.success('已创建，接下来用 AI 生成实验')
        emit('saved', id, true)
        return
      }
      const report = runCheck(); if (!report) return
      const { id } = await labManageApi.create({ name: form.name.trim(), subject: form.subject, grade: form.grade, summary: form.summary.trim(), sort_order: form.sort_order, spec: parseSpec()!, check_report: report })
      ElMessage.success(report.ok ? '已保存为草稿，自检通过，可以提交审核' : '已保存为草稿，自检未通过，修好后才能提交审核')
      emit('saved', id)
      return
    }
    const patch: Record<string, unknown> = {}
    for (const k of ['name', 'subject', 'grade', 'summary', 'sort_order'] as const) if (form[k] !== original[k]) patch[k] = form[k]
    if (Object.keys(patch).length) await labManageApi.patch(props.labId!, patch)
    if (specChanged.value) {
      const report = runCheck(); if (!report) return
      await labManageApi.addVersion(props.labId!, { spec: parseSpec()!, check_report: report, change_note: changeNote.value.trim() || undefined })
      ElMessage.success('已保存为新版本')
    } else ElMessage.success('已保存')
    emit('saved', props.labId)
  } catch { /* 请求拦截器已提示 */ } finally { saving.value = false }
}
</script>

<style scoped>
.lf { display: flex; flex-direction: column; gap: 18px; }
.lf__sec h4 { margin: 0 0 10px; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-3); }
.lf__grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 14px; }
.lf__full { grid-column: 1 / -1; }
.lf__ai { display: flex; gap: 12px; padding: 14px 16px; border: 1px solid color-mix(in srgb, var(--indigo) 28%, transparent); border-radius: 8px; background: linear-gradient(135deg, color-mix(in srgb, var(--indigo) 8%, transparent), color-mix(in srgb, var(--indigo) 2%, transparent)); }
.lf__ai > :deep(.svg-icon) { flex-shrink: 0; margin-top: 2px; color: var(--indigo); }
.lf__ai b { font-size: 14px; color: var(--text-1); }
.lf__ai p { margin: 4px 0 8px; font-size: 12.5px; line-height: 1.7; color: var(--text-2); }
.lf__tip { display: block; margin-top: 4px; font-size: 12px; color: var(--text-3); }
.lf__spec-h { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.lf__spec-h h4 { margin: 0; }
.lf__link { padding: 0; border: 0; background: transparent; font: inherit; font-size: 12.5px; color: var(--indigo); cursor: pointer; }
.lf__link:hover { text-decoration: underline; }
.lf__spec :deep(textarea) { font-family: 'JetBrains Mono', 'SF Mono', Consolas, monospace; font-size: 12px; line-height: 1.6; }
.lf__chk { display: flex; align-items: center; gap: 12px; margin-top: 10px; flex-wrap: wrap; }
.lf__res { font-size: 12.5px; font-weight: 500; }
.lf__res.is-ok { color: var(--green); }
.lf__res.is-bad { color: var(--red); }
.lf__issues { margin: 10px 0 0; padding: 8px 12px; list-style: none; display: grid; gap: 4px; border-left: 3px solid var(--red); border-radius: 4px; font-size: 12.5px; line-height: 1.6; color: var(--text-1); background: color-mix(in srgb, var(--red) 8%, transparent); }
.lf__issues code { margin-right: 8px; padding: 1px 6px; border-radius: 4px; font-size: 11.5px; color: var(--red); background: color-mix(in srgb, var(--red) 10%, transparent); }
.lf__note { margin-top: 12px; }
.lf__foot { display: flex; justify-content: flex-end; gap: 10px; }
</style>
