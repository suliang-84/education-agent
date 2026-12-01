<template>
  <div class="page-root" v-loading="loading">
    <div class="form-topbar">
      <el-button @click="$router.push('/users?tab=students')">← 返回</el-button>
      <div style="flex:1" />
      <el-button @click="handleSave" :loading="saving">
        <SvgIcon v-if="!saving" name="save" :size="14" style="margin-right:4px" />
        保存信息
      </el-button>
    </div>

    <div class="qpage surface">
      <header class="qh">
        <div class="qh__top">
          <svg class="qh__ic" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M4 5.5h16v10.5H10.5L6.5 19.5V16H4z"/><path d="M4 5.5h16v10.5H10.5L6.5 19.5V16H4zM8 10h8M8 13h5"/></svg>
          <h3 class="qh__title">AI 助教提示词摘要</h3>
          <div v-if="student" class="qh__right"><span class="qh__hint">{{ student.nickname }}（ID {{ route.params.id }}）</span></div>
        </div>
        <p class="qh__sub">助教聊天时会参考「个人洞察」和「学习信息」两段摘要；洞察可以手动修改，学习信息由系统自动更新。</p>
      </header>

      <div class="qform">
        <div class="qgrid">
          <!-- 个人洞察摘要（可编辑）-->
          <section class="qcard qcard--answer" style="--qc: var(--indigo)">
            <header class="qcard__hd">
              <svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0112 7.2a4.3 4.3 0 017.5 2.6C19.5 15.4 12 20 12 20z"/><path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0112 7.2a4.3 4.3 0 017.5 2.6C19.5 15.4 12 20 12 20z"/></svg>
              <div class="qcard__t"><h4>个人洞察摘要</h4><span class="qcard__sub">可编辑</span></div>
            </header>
            <el-input v-model="editableInsight" class="q-stem-input" type="textarea" :autosize="{ minRows: 8, maxRows: 18 }" placeholder="一段概括这位学生特点的文字：兴趣爱好、学习 / 类比偏好、近期状态等。AI 助教聊天累积后会自动更新这段文字，你也可以直接修改，修改后点右上角「保存信息」；助教聊天时会参考它..." />
          </section>

          <!-- 学习信息摘要（只读）-->
          <section class="qcard qcard--solution" style="--qc: var(--teal)">
            <header class="qcard__hd">
              <svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M4 5.5C6.5 4.5 9.5 4.5 12 6c2.5-1.5 5.5-1.5 8-.5V19c-2.5-1-5.5-1-8 .5-2.5-1.5-5.5-1.5-8-.5z"/><path d="M4 5.5C6.5 4.5 9.5 4.5 12 6c2.5-1.5 5.5-1.5 8-.5V19c-2.5-1-5.5-1-8 .5-2.5-1.5-5.5-1.5-8-.5zM12 6v13.5"/></svg>
              <div class="qcard__t"><h4>学习信息摘要</h4><span class="qcard__sub">只读</span></div>
              <span class="qcard__hint">训练结束、五力测试完成后异步更新</span>
            </header>
            <div v-if="summary" class="qread">{{ summary.learning_summary }}</div>
            <div v-else class="qempty">暂无学习信息摘要</div>
          </section>

          <!-- 完整 System Prompt 预览 -->
          <section class="qcard qcard--full" style="--qc: var(--purple)">
            <header class="qcard__hd">
              <svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M3.5 5h17v14h-17z"/><path d="M3.5 5h17v14h-17zM8 10l-2.5 2L8 14M16 10l2.5 2-2.5 2M13 9l-2 6"/></svg>
              <div class="qcard__t"><h4>完整 System Prompt 预览</h4><span class="qcard__sub">当前实际用于 AI 助教的提示词</span></div>
              <button v-if="summary" type="button" class="qcard__link qcard__act" @click="copyPrompt"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7.5a2 2 0 002 2h2.5"/></svg>{{ copied ? '已复制' : '复制' }}</button>
            </header>
            <pre v-if="summary" class="qmono">{{ summary.full_prompt_preview }}</pre>
            <div v-else class="qempty">暂无 Prompt 内容</div>
          </section>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { studentApi } from '@/api'
import type { StudentDetail, StudentAiPromptSummary } from '@/types'
import '@/styles/docPage.scss'

const route = useRoute()

const loading      = ref(false)
const saving       = ref(false)

const student        = ref<StudentDetail | null>(null)
const summary        = ref<StudentAiPromptSummary | null>(null)

const editableInsight  = ref('')
const copied = ref(false)
async function copyPrompt() {
  try { await navigator.clipboard.writeText(summary.value?.full_prompt_preview ?? ''); copied.value = true; setTimeout(() => (copied.value = false), 1500) }
  catch { ElMessage.warning('复制失败，请手动选中复制') }
}

async function loadAll() {
  loading.value = true
  try {
    const [s, sum] = await Promise.all([
      studentApi.getOne(Number(route.params.id)),
      studentApi.getAiPromptSummary(Number(route.params.id)),
    ])
    student.value        = s
    summary.value        = sum
    editableInsight.value = sum.personal_insight
  } finally { loading.value = false }
}

async function loadSummary() {
  const sum = await studentApi.getAiPromptSummary(Number(route.params.id))
  summary.value = sum
  editableInsight.value = sum.personal_insight
}

async function handleSave() {
  if (saving.value || loading.value) return
  saving.value = true
  try {
    await studentApi.updateAiPromptSummary(Number(route.params.id), {
      personal_insight: editableInsight.value,
    })
    await loadSummary()
    ElMessage.success('个人洞察摘要已保存')
  } finally { saving.value = false }
}

onMounted(loadAll)
</script>

<style lang="scss" scoped>
// ── 顶部操作栏（与训练题审核页一致）────────────────────────
.page-root {
  scrollbar-width: none;
  &::-webkit-scrollbar { display: none; }
}

.form-topbar {
  display: flex;
  align-items: center;
  gap: 10px;
}

// ── 摘要卡片区块 ─────────────────────────────────────────────
.section-block {
  padding: 5px 15px 15px;
  margin-bottom: 10px;
  border-radius: 4px !important;
  box-shadow: none !important;
  border: 1px solid rgba(96, 141, 248, 0.15) !important;

}

.block-hd__left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.block-badge {
  font-size: 11.5px;
  font-weight: 500;
  padding: 2px 9px;
  border-radius: var(--r-pill);
  border: 1px solid;

  &--auto     { background: var(--indigo-light); color: var(--indigo); border-color: var(--indigo-border); }
  &--editable { background: var(--green-dim);    color: var(--green);  border-color: var(--green-border); }
}

.block-note {
  font-size: 12px;
  color: var(--text-3);
}

.empty-tip {
  font-size: 13px;
  color: var(--text-3);
  padding: 12px 0;
}

// ── Prompt 预览 ───────────────────────────────────────────────
.prompt-preview {
  background: #1E2030;
  border-radius: 4px;
  padding: 16px 18px;
  font-family: var(--font-mono);
  font-size: 12.5px;
  color: #A9B1D6;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;

  // 亮色主题：浅灰底 + 深色字（同其它页面的只读文本框），不再是深色块
  [data-theme="light"] & {
    background: var(--bg-muted);
    color: var(--text-1);
  }
}
</style>
