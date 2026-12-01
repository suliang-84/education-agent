<template>
  <div class="page-root">

    <!-- ── 顶部操作栏 ── -->
    <div class="form-topbar">
      <el-button @click="router.push('/cognitive-test')">← 返回</el-button>
      <div style="flex:1" />
      <!-- 新建 / 已停用：保存题目 + 保存并启用 -->
      <template v-if="!isEdit || currentStatus === 'archived'">
        <el-button @click="handleSave('save')" :loading="saving">
          <SvgIcon v-if="!saving" name="save" :size="14" style="margin-right:4px" />
          保存题目
        </el-button>
        <button class="btn-pink" type="button" @click="handleSave('enable')" :disabled="saving || loading">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="margin-right:4px">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12.75L11.25 15 15 9.75M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
          </svg>
          保存并启用
        </button>
      </template>
      <!-- 已启用：保存修改（自动生效）-->
      <template v-else>
        <el-button type="primary" @click="handleSave('save')" :loading="saving">保存题目</el-button>
      </template>
    </div>

    <div v-loading="loading" class="qpage surface">

      <!-- 页头：标题 + 状态；已启用 / 启用数量的提醒做成一行文字，不再是带边框的横幅 -->
      <header class="qh">
        <div class="qh__top">
          <svg class="qh__ic" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle fill="currentColor" fill-opacity="0.22" stroke="none" cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.6"/><circle fill="currentColor" stroke="none" cx="12" cy="12" r="1.5"/><path d="M12 1.8v3M12 19.2v3M1.8 12h3M19.2 12h3"/></svg>
          <h3 class="qh__title">{{ pageTitle }}</h3>
          <div v-if="isEdit" class="qh__right">
            <span class="qstatus" :class="currentStatus === 'published' ? 'is-published' : ''">{{ currentStatus === 'published' ? '已启用' : '已停用' }}</span>
          </div>
        </div>
        <p class="qh__sub">{{ pageSubtitle }}</p>
        <p v-if="currentStatus === 'published'" class="qh__note qh__note--warn"><svg class="qh__nic" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 3.8l9 15.6H3z"/><path d="M12 3.8l9 15.6H3zM12 10v4.4M12 16.9v.3"/></svg>此题目已启用，修改将<b>立即影响新测试会话</b>，历史成绩不受影响。</p>
        <p v-else-if="(!isEdit || currentStatus === 'archived') && publishedCount < 10" class="qh__note"><svg class="qh__nic" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 3.8l9 15.6H3z"/><path d="M12 3.8l9 15.6H3zM12 10v4.4M12 16.9v.3"/></svg>当前已启用 <b class="num">{{ publishedCount }}</b> 道，还需启用 <b class="num">{{ 10 - publishedCount }}</b> 道，测试功能方可对学生开放。</p>
      </header>

      <div class="qform">
        <div class="qgrid">

          <!-- ── 题目内容 ── -->
          <el-form ref="stemFormRef" :model="form" :rules="rules" label-width="0" class="qcard qcard--stem" style="--qc: var(--indigo)">
            <header class="qcard__hd">
              <svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M15 4l5 5L9.5 19.5 4 20l.5-5.5z"/><path d="M15 4l5 5L9.5 19.5 4 20l.5-5.5zM12.5 6.5l5 5M13 20.5h7.5"/></svg>
              <div class="qcard__t"><h4>题目内容</h4><span class="qcard__sub">展示给学生，支持 Markdown / LaTeX</span></div>
            </header>
            <el-form-item prop="stem" class="qstem-item qfill">
              <el-input v-model="form.stem" class="q-stem-input" type="textarea" rows="7" placeholder="请输入题目，描述具体情境和问题..." show-word-limit maxlength="800" />
            </el-form-item>
          </el-form>

          <!-- ── 基础信息 ── -->
          <el-form ref="formRef" :model="form" :rules="rules" label-position="top" class="qcard qcard--path" style="--qc: var(--teal)">
            <header class="qcard__hd">
              <svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><circle fill="currentColor" fill-opacity="0.22" stroke="none" cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 7.8v.2"/></svg>
              <div class="qcard__t"><h4>基础信息</h4></div>
            </header>
            <el-form-item label="参考时间" prop="reference_time_sec">
              <div class="qunit"><el-input-number v-model="form.reference_time_sec" :min="30" :max="600" :step="15" /><span>秒</span></div>
            </el-form-item>
            <el-form-item label="题目描述" class="qstem-item qfill">
              <el-input v-model="form.description" type="textarea" rows="3" placeholder="管理员内部元数据，不展示给学生。如：测量学生在面对冲突证据时的洞察力倾向" maxlength="200" show-word-limit />
            </el-form-item>
          </el-form>

          <!-- ── 答案配置：每一行是一个选项，右边是五力权重和合计 ── -->
          <section class="qcard qcard--full" style="--qc: var(--green)">
            <header class="qcard__hd">
              <svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M6.5 3.5h11A1.5 1.5 0 0119 5v14a1.5 1.5 0 01-1.5 1.5h-11A1.5 1.5 0 015 19V5a1.5 1.5 0 011.5-1.5z"/><path d="M6.5 3.5h11A1.5 1.5 0 0119 5v14a1.5 1.5 0 01-1.5 1.5h-11A1.5 1.5 0 015 19V5a1.5 1.5 0 011.5-1.5z"/><circle fill="currentColor" stroke="none" cx="9" cy="8.5" r="1.6"/><circle cx="9" cy="12.5" r="1.6"/><circle cx="9" cy="16.5" r="1.6"/><path d="M12.5 8.5H16M12.5 12.5H16M12.5 16.5H15"/></svg>
              <div class="qcard__t"><h4>答案配置</h4><span class="qcard__sub">每个答案对应学生的一种认知倾向，通过五力权重评估认知特征；选项编号自动生成，2～8 个</span></div>
              <span class="qcard__hint">每行合计需为 10（整数）</span>
            </header>

            <div class="qans">
              <div class="qans__row qans__row--head">
                <span /><span>答案文本</span>
                <span v-for="p in powers" :key="p" class="qans__pw"><i :style="{ background: `var(--power-${p.toLowerCase()})` }" />{{ FivePowerLabels[p as FivePower] }}</span>
                <span class="qans__sum">合计</span><span />
              </div>
              <div v-for="(answer, idx) in form.answers" :key="idx" class="qans__row" :class="{ 'is-bad': !isWeightValid(idx) }">
                <span class="qans__key">{{ String.fromCharCode(65 + idx) }}</span>
                <el-input v-model="answer.text" placeholder="输入该选项的答案文本..." maxlength="200" />
                <el-input-number v-for="p in powers" :key="p" v-model="answer.force_weights[p as FivePower]" :min="0" :max="10" :step="1" :precision="0" controls-position="right" size="small" class="qans__in" />
                <span class="qans__sum" :class="isWeightValid(idx) ? 'is-ok' : 'is-bad'">{{ answerWeightSum(idx) }} / 10</span>
                <span class="qans__act">
                  <button type="button" title="在下方插入一个答案" :disabled="form.answers.length >= 8" @click="form.answers.splice(idx + 1, 0, makeAnswer())"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg></button>
                  <button type="button" class="is-danger" title="删除这个答案" :disabled="form.answers.length <= 2" @click="removeAnswer(idx)"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l.8 12.5h9.4L17.5 7M10 11v5M14 11v5"/></svg></button>
                </span>
              </div>
            </div>
            <p class="qans__foot">当前 <b class="num">{{ form.answers.length }}</b> 个答案（最少 2 个，最多 8 个）</p>
          </section>

        </div>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { FormInstance, FormRules } from 'element-plus'
import { ElMessage, ElMessageBox } from 'element-plus'
import { cognitiveApi } from '@/api'
import type { FivePower } from '@/types'
import { FivePowerLabels } from '@/types'
import '@/styles/docPage.scss'

const route  = useRoute()
const router = useRouter()
const formRef     = ref<FormInstance>()
const stemFormRef = ref<FormInstance>()
const loading = ref(false)
const saving  = ref(false)
const publishedCount = ref(0)

const isEdit        = computed(() => !!route.params.id)
const currentStatus = ref<'published' | 'archived' | null>(null)
const powers        = ['INSIGHT', 'CONSTRUCT', 'DEDUCE', 'ADAPT', 'MIGRATE'] as const

// ── 页头动态文案 ──────────────────────────────────────────────
const pageTitle = computed(() => {
  if (!isEdit.value) return '新增测试题目'
  if (currentStatus.value === 'published') return '编辑已启用题目'
  return '编辑已停用题目'
})

const pageSubtitle = computed(() => {
  if (!isEdit.value) return '创建五力认知测试题，保存后为已停用状态，启用后才参与测试'
  if (currentStatus.value === 'published') return `题目 #${route.params.id} · 已启用，修改立即对新测试会话生效`
  return `题目 #${route.params.id} · 已停用，修改完成后可启用，不影响历史成绩`
})

// ── 新建一个默认答案（均等权重）──────────────────────────────
function makeAnswer(text = '') {
  return {
    text,
    force_weights: { INSIGHT: 2, CONSTRUCT: 2, DEDUCE: 2, ADAPT: 2, MIGRATE: 2 } as Record<FivePower, number>,
  }
}

// ── 表单状态 ─────────────────────────────────────────────────
const form = reactive({
  description: '',
  stem: '',
  reference_time_sec: 90,
  answers: [makeAnswer(), makeAnswer(), makeAnswer(), makeAnswer()] as Array<{
    text: string
    force_weights: Record<FivePower, number>
  }>,
})

const rules: FormRules = {
  stem:               [{ required: true, message: '请输入题目内容', trigger: 'blur' }],
  reference_time_sec: [{ required: true, message: '请填写参考时间', trigger: 'change' }],
}

// ── 权重验证辅助 ─────────────────────────────────────────────
function answerWeightSum(idx: number) {
  return Object.values(form.answers[idx].force_weights).reduce((s, v) => s + v, 0)
}

function isWeightValid(idx: number) {
  return answerWeightSum(idx) === 10
}

const allWeightsValid = computed(() => form.answers.every((_, i) => isWeightValid(i)))

// ── 答案增删 ─────────────────────────────────────────────────
function addAnswer() {
  if (form.answers.length >= 8) return
  form.answers.push(makeAnswer())
}

function removeAnswer(idx: number) {
  if (form.answers.length <= 2) return
  form.answers.splice(idx, 1)
}

// ── 初始化 ───────────────────────────────────────────────────
onMounted(async () => {
  loading.value = true
  try {
    const res = await cognitiveApi.getList()
    publishedCount.value = res.published_count

    if (isEdit.value) {
      const q = res.list.find(q => q.id === Number(route.params.id))
      if (q) {
        currentStatus.value     = q.status
        form.description        = q.description ?? ''
        form.stem               = q.stem
        form.reference_time_sec = q.reference_time_sec
        form.answers = q.answers.map(a => ({
          text: a.text,
          force_weights: { ...a.force_weights } as Record<FivePower, number>,
        }))
      }
    }
  } finally {
    loading.value = false
  }
})

// ── 保存 ─────────────────────────────────────────────────────
async function handleSave(action: 'save' | 'enable') {
  const [v1, v2] = await Promise.all([
    formRef.value?.validate().catch(() => false),
    stemFormRef.value?.validate().catch(() => false),
  ])
  if (!v1 || !v2) return

  if (form.answers.length < 2) {
    ElMessage.warning('至少需要 2 个答案')
    return
  }
  if (form.answers.some(a => !a.text.trim())) {
    ElMessage.warning('存在答案文本为空，请填写后再保存')
    return
  }

  // 所有保存动作都校验权重（后端强制要求五项之和 = 10）
  if (!allWeightsValid.value) {
    const invalid = form.answers
      .map((_, i) => ({ idx: i, sum: answerWeightSum(i) }))
      .filter(({ sum }) => sum !== 10)
    const msg = invalid.map(({ idx, sum }) =>
      `答案 ${String.fromCharCode(65 + idx)}：合计 ${sum} 分（需为 10 分）`
    ).join('；')
    ElMessage.warning(`五力权重不合法，请调整后再保存 — ${msg}`)
    return
  }

  if (action === 'enable') {
    const willEnable = publishedCount.value < 10 && publishedCount.value + 1 >= 10
    await ElMessageBox.confirm(
      `启用后该题将加入测试题池。当前已启用 ${publishedCount.value} 道，启用后将达 ${publishedCount.value + 1} 道。` +
      (willEnable ? '\n\n🎉 启用后将达到10道，测试功能将自动对学生开放！' : '') +
      (isEdit.value ? '\n\n✅ 历史测试会话的评分结果不受影响——系统已为每次测试生成内容快照，历史成绩始终基于测试时的快照版本计算。' : ''),
      '确认启用此题目？',
      { confirmButtonText: '确认启用', cancelButtonText: '取消', type: 'info' }
    ).catch(() => { throw new Error('cancelled') })
  }

  saving.value = true
  try {
    const payload = {
      description: form.description || undefined,
      stem: form.stem,
      reference_time_sec: form.reference_time_sec,
      answers: form.answers.map(a => ({
        text: a.text.trim(),
        force_weights: { ...a.force_weights },
      })),
    }

    if (isEdit.value) {
      await cognitiveApi.update(Number(route.params.id), payload)
      if (action === 'enable') await cognitiveApi.publish(Number(route.params.id))
      ElMessage.success(action === 'enable' ? '修改已保存，题目已启用' : '修改已保存')
    } else {
      const created = await cognitiveApi.create(payload)
      if (action === 'enable') await cognitiveApi.publish(created.id)
      ElMessage.success(action === 'enable' ? '题目已创建并启用' : '题目已保存（已停用）')
    }

    router.push('/cognitive-test')
  } catch (e) {
    if ((e as Error).message !== 'cancelled') throw e
  } finally {
    saving.value = false
  }
}
</script>

<style lang="scss" scoped>
// ── 隐藏页面滚动条 ────────────────────────────────────────────
.page-root {
  scrollbar-width: none;
  &::-webkit-scrollbar { display: none; }
}

// ── 顶部操作栏 ───────────────────────────────────────────────
.form-topbar {
  display: flex;
  align-items: center;
  gap: 10px;
}

// ── 返回按钮 ─────────────────────────────────────────────────
// ── 表单分区 ─────────────────────────────────────────────────
.form-section {
  padding: 5px 15px 15px;
  margin-bottom: 10px;
  border-radius: 4px !important;
  box-shadow: none !important;
  border: 1px solid rgba(96, 141, 248, 0.15) !important;
}

.section-badge {
  font-size: 12px;
  color: var(--indigo);
  background: var(--indigo-light);
  padding: 3px 10px;
  border-radius: 4px;
  font-weight: 500;
}

.form-hint {
  font-size: 12px;
  color: var(--text-3);
  margin-top: 6px;
  line-height: 1.5;
}

// ── 已停用题目安全编辑提示 ───────────────────────────────────
.archive-notice {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 14px 18px;
  border-radius: var(--r-xl);
  background: var(--indigo-light);
  border: 1.5px solid var(--indigo-border);
  color: var(--indigo);

  &__title {
    font-size: 13.5px;
    font-weight: 600;
    margin-bottom: 4px;
  }

  &__body {
    font-size: 13px;
    line-height: 1.65;
    color: var(--text-2);

    strong { color: var(--text-1); font-weight: 600; }
  }
}

// ── 已启用题目修改提醒 ───────────────────────────────────────
.published-notice {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  border-radius: var(--r-xl);
  background: var(--amber-dim);
  border: 1.5px solid var(--amber-border);
  font-size: 13.5px;
  color: var(--amber);

  strong { font-weight: 600; color: var(--text-1); }
}

// ── 发布状态提示 ─────────────────────────────────────────────
.publish-tip {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  border-radius: var(--r-xl);
  border: 1.5px solid;
  font-size: 13.5px;

  &--warn {
    background: var(--amber-dim);
    border-color: var(--amber-border);
    color: var(--amber);
  }

  strong { font-family: var(--font-mono); font-weight: 700; }
}

// ── 答案区说明文字 ───────────────────────────────────────────
.answers-intro {
  font-size: 13px;
  color: var(--text-2);
  line-height: 1.7;
  margin-bottom: 10px;
  padding: 8px 10px;
  background: var(--bg-muted);
  border-radius: 4px;

  strong { color: var(--text-1); font-weight: 600; }
}

// ── 答案列表 ─────────────────────────────────────────────────
.answer-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 10px;
}

.answer-card {
  border: none;
  border-radius: var(--r-xs);
  overflow: hidden;

  // 校验不通过：无边框，用内描边提示
  &--invalid {
    box-shadow: inset 0 0 0 1px rgba(239, 68, 68, 0.40);
  }

  &__header {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 12px 14px 8px;
    background: transparent;

    // 图标按钮去除内边距和自动 margin，间距完全由 gap 控制
    .el-button {
      padding: 0 !important;
      min-width: unset !important;
      margin-left: 0 !important;
    }
  }

  &__weights {
    padding: 4px 14px 12px;
    background: transparent;
  }
}

// 背景同 .preview-item（QuestionFormView）：蓝色渐变（按约 90px 走完后保持末端色），无边框、无外发光
[data-theme="light"] .answer-card {
  background: linear-gradient(90deg, rgba(94, 141, 249, 0.20) 0, rgba(94, 141, 249, 0.05) 90px, rgba(94, 141, 249, 0.05)), #ffffff;
}

[data-theme="dark"] .answer-card {
  background: linear-gradient(90deg, rgba(94, 141, 249, 0.24) 0, rgba(94, 141, 249, 0.07) 90px, rgba(94, 141, 249, 0.07));
}

.answer-key-badge {
  width: 26px;
  height: 26px;
  border-radius: 4px;
  background: var(--color-primary);
  color: #fff;
  font-size: 13px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

[data-theme="dark"] .answer-key-badge {
  color: #0D0D0D;
}

.answer-text-wrap {
  flex: 1;
  min-width: 0;
}

// ── 权重配置行 ───────────────────────────────────────────────
.weights-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--text-2);
  display: block;
  margin-bottom: 8px;
}

.weights-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

:deep(.weight-item .el-input__inner) {
  text-align: left !important;
}

.weight-item {
  display: flex;
  flex-direction: column;
  gap: 5px;
  align-items: center;

  &__label {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 13px;
    font-weight: 500;
    color: var(--text-2);
    white-space: nowrap;
  }
}

.power-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;

  &--INSIGHT   { background: var(--power-insight); }
  &--CONSTRUCT { background: var(--power-construct); }
  &--DEDUCE    { background: var(--power-deduce); }
  &--ADAPT     { background: var(--power-adapt); }
  &--MIGRATE   { background: var(--power-migrate); }
}

.weight-sum {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 6px 12px;
  border-radius: var(--r-lg);
  min-width: 64px;
  font-size: 12px;

  &--ok {
    background: var(--green-dim);
    color: var(--green);
    border: 1px solid var(--green-border);
  }

  &--err {
    background: var(--red-dim);
    color: var(--red);
    border: 1px solid var(--red-border);
  }

  &__label {
    font-size: 10.5px;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    opacity: 0.7;
  }

  &__val {
    font-size: 15px;
    font-weight: 700;
    line-height: 1;
  }
}

// ── 答案区底部 ───────────────────────────────────────────────
.answers-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding-top: 14px;
  border-top: 1px solid var(--border);
}

.answers-count {
  font-size: 13px;
  color: var(--text-2);

  strong { color: var(--indigo); }
}

.weights-error {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 13px;
  color: var(--red);
  background: var(--red-dim);
  padding: 7px 12px;
  border-radius: var(--r-lg);
  border: 1px solid var(--red-border);
}
</style>


