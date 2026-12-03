<template>
  <div class="page-root">
    <div class="form-topbar">
      <el-button @click="$router.push('/questions/entry')">← 返回</el-button>
      <div style="flex:1" />
      <el-button @click="handleSave('draft')" :loading="loading">
        <SvgIcon v-if="!loading" name="save" :size="14" style="margin-right:4px" />
        保存草稿
      </el-button>
      <button class="btn-pink" type="button" @click="handleSave('analyze')" :disabled="loading">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="margin-right:4px">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z"/>
        </svg>
        保存并立即分析
      </button>
    </div>


    <div class="qpage surface">
      <header class="qh">
        <div class="qh__top">
          <svg class="qh__ic" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M10.5 4l1.9 5.1L17.5 11l-5.1 1.9L10.5 18l-1.9-5.1L3.5 11l5.1-1.9z"/><path d="M10.5 4l1.9 5.1L17.5 11l-5.1 1.9L10.5 18l-1.9-5.1L3.5 11l5.1-1.9zM18 3.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7zM18.5 15.5l.6 1.5 1.5.6-1.5.6-.6 1.5-.6-1.5-1.5-.6 1.5-.6z"/></svg>
          <h3 class="qh__title">{{ isEdit ? '编辑题目' : '录入题目' }}</h3>
          <div class="qh__right"><span class="qh__hint">只需录入题干，题型、答案、五力等由大模型自动分析</span></div>
        </div>
      </header>

      <el-form ref="formRef" :model="form" :rules="rules" label-width="0" v-loading="loading" class="qform">
        <div class="qgrid">

          <!-- ── 题目内容（支持上传图片识别）── -->
          <section class="qcard qcard--full" style="--qc: var(--indigo)">
            <header class="qcard__hd">
              <svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M15 4l5 5L9.5 19.5 4 20l.5-5.5z"/><path d="M15 4l5 5L9.5 19.5 4 20l.5-5.5zM12.5 6.5l5 5M13 20.5h7.5"/></svg>
              <div class="qcard__t"><h4>题目内容</h4><span class="qcard__sub">包含题目情境、已知条件和设问</span></div>
              <el-upload class="qcard__act" action="#" :auto-upload="false" :show-file-list="false" :limit="1" accept="image/jpeg,image/png,image/webp" :on-change="handleImageChange">
                <button type="button" class="qcard__link" :disabled="recognizing"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8.5h3l1.5-2.5h7L17 8.5h3V19H4z"/><circle cx="12" cy="13.5" r="3.2"/></svg>{{ recognizing ? '识别中...' : '上传图片识别题目' }}</button>
              </el-upload>
            </header>
            <el-form-item prop="stem" class="qstem-item">
              <el-input
                v-model="form.stem"
                class="stem-input q-stem-input"
                type="textarea"
                :autosize="{ minRows: 8, maxRows: 18 }"
                placeholder="请输入完整的题目，包含题目情境、已知条件和设问...&#10;&#10;示例：&#10;几个人一起买一件东西。如果每人出400钱，会多出3400钱；如果每人出300钱，会多出100钱。请建立人数与总价之间的方程关系。"
                show-word-limit
                maxlength="1000"
              />
            </el-form-item>
            <div v-if="figure" class="qfigure">
              <QuestionFigure :figure="figure" />
              <button v-if="figure.status === 'ok' && !isEdit" type="button" class="qcard__link" @click="removeFigure">去掉配图</button>
            </div>
          </section>

          <!-- ── 大模型将自动分析 ── -->
          <section class="qcard qcard--full qana" style="--qc: var(--purple)">
            <header class="qcard__hd">
              <svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M10.5 4l1.9 5.1L17.5 11l-5.1 1.9L10.5 18l-1.9-5.1L3.5 11l5.1-1.9z"/><path d="M10.5 4l1.9 5.1L17.5 11l-5.1 1.9L10.5 18l-1.9-5.1L3.5 11l5.1-1.9zM18 3.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7zM18.5 15.5l.6 1.5 1.5.6-1.5.6-.6 1.5-.6-1.5-1.5-.6 1.5-.6z"/></svg>
              <div class="qcard__t"><h4>大模型将自动分析</h4><span class="qcard__sub">保存并分析后，下面这些内容都会自动生成</span></div>
            </header>
            <ul class="qana__list">
              <li><svg class="qana__ic" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 3.5l8.5 4.5-8.5 4.5L3.5 8z"/><path d="M12 3.5l8.5 4.5-8.5 4.5L3.5 8zM3.5 12.2L12 16.7l8.5-4.5M3.5 16.2L12 20.7l8.5-4.5"/></svg><div><b>五级归属体系</b><span>科目 · 年级 · 学期 · 单元 · 知识点</span></div></li>
              <li><svg class="qana__ic" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M6.5 3.5h11A1.5 1.5 0 0119 5v14a1.5 1.5 0 01-1.5 1.5h-11A1.5 1.5 0 015 19V5a1.5 1.5 0 011.5-1.5z"/><path d="M6.5 3.5h11A1.5 1.5 0 0119 5v14a1.5 1.5 0 01-1.5 1.5h-11A1.5 1.5 0 015 19V5a1.5 1.5 0 011.5-1.5z"/><circle fill="currentColor" stroke="none" cx="9" cy="8.5" r="1.6"/><circle cx="9" cy="12.5" r="1.6"/><circle cx="9" cy="16.5" r="1.6"/><path d="M12.5 8.5H16M12.5 12.5H16M12.5 16.5H15"/></svg><div><b>题型 · 难度 · 答案</b><span>单选 / 多选 / 填空 / 判断 / 应用题，结构化答案与参考解析</span></div></li>
              <li><svg class="qana__ic" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l8.6 6.3-3.3 10.2H6.7L3.4 9.3z"/><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 8l4.2 3-1.6 5H9.4l-1.6-5z"/><path d="M12 8l4.2 3-1.6 5H9.4l-1.6-5zM12 3v5M20.6 9.3L16.2 11M17.3 19.5l-2.7-3.5M6.7 19.5L9.4 16M3.4 9.3L7.8 11"/></svg><div><b>五力权重分析</b><span>各维度权重（合计 10 分）和训练思路</span></div></li>
              <li><svg class="qana__ic" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 3.8l9 15.6H3z"/><path d="M12 3.8l9 15.6H3zM12 10v4.4M12 16.9v.3"/></svg><div><b>典型错误</b><span>学生常见的失分点</span></div></li>
            </ul>
            <p class="qana__tip">分析完成后，所有字段都可以在「审核结果」页面手动修改，确认无误再发布。</p>
          </section>

        </div>
      </el-form>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import type { FormInstance, FormRules } from 'element-plus'
import type { UploadFile } from 'element-plus'
import { ElMessage } from 'element-plus'
import { questionApi } from '@/api'
import QuestionFigure from '@/components/wrong-book/QuestionFigure.vue'
import type { QuestionFigure as QuestionFigureT } from '@/api/wrongBook'
import '@/views/wrong-book/wrongBook.css'
import '@/styles/docPage.scss'

const router = useRouter()
const route = useRoute()
const formRef = ref<FormInstance>()
const loading = ref(false)
const recognizing = ref(false)

const figure = ref<QuestionFigureT | null>(null)
const figurePath = ref<{ path: string; kind: string | null } | null>(null)

async function handleImageChange(uploadFile: UploadFile) {
  const file = uploadFile.raw
  if (!file) return
  recognizing.value = true
  const withFigure = !isEdit.value                    // 编辑接口不带配图，只有新增时才生成
  if (withFigure) { figure.value = { status: 'pending', url: null }; figurePath.value = null }
  // 文字识别和配图重画并行：文字先填进去，配图稍后补上
  const figureTask = withFigure ? questionApi.recognizeFigure(file, form.stem).then((r) => {
    if (r.status === 'ok' && r.figure_path) { figure.value = { status: 'ok', url: r.url }; figurePath.value = { path: r.figure_path, kind: r.kind ?? null } }
    else figure.value = r.status === 'failed' ? { status: 'failed', url: null } : null          // 没有配图 / 后台关闭：不占位
  }).catch(() => { figure.value = { status: 'failed', url: null } }) : Promise.resolve()
  try {
    const res = await questionApi.recognizeImage(file)
    form.stem = res.stem
    ElMessage.success('图片识别成功，已填入题目')
  } catch {
    ElMessage.error('图片识别失败，请手动输入题目')
  } finally {
    recognizing.value = false
  }
  await figureTask
}

function removeFigure() { figure.value = null; figurePath.value = null }

function handleImageRemove() {
  // 移除图片时不清空题目（已识别的内容保留）
}

const questionId = computed(() => route.params.id ? Number(route.params.id) : null)
const isEdit = computed(() => !!questionId.value)

const form = reactive({ stem: '' })

const rules: FormRules = {
  stem: [{ required: true, message: '请输入题目内容', trigger: 'blur' }],
}

onMounted(async () => {
  if (!isEdit.value) return
  loading.value = true
  try {
    const data = await questionApi.getOne(questionId.value!)
    form.stem = data.stem
    if (data.figure_url) figure.value = { status: 'ok', url: data.figure_url }
  } catch {
    ElMessage.error('题目信息加载失败')
  } finally {
    loading.value = false
  }
})

async function handleSave(mode: 'draft' | 'analyze') {
  await formRef.value?.validate()
  loading.value = true
  try {
    let id: number
    if (isEdit.value) {
      await questionApi.update(questionId.value!, { stem: form.stem })
      id = questionId.value!
      ElMessage.success(mode === 'analyze' ? '题目已更新，大模型分析任务已提交，约 10~30 秒完成' : '草稿已更新')
    } else {
      const created = await questionApi.create({ stem: form.stem, figure_path: figurePath.value?.path ?? null, figure_kind: figurePath.value?.kind ?? null })
      id = created.question_id
      ElMessage.success(mode === 'analyze' ? '题目已保存，大模型分析任务已提交，约 10~30 秒完成' : '草稿已保存')
    }
    if (mode === 'analyze') {
      await questionApi.analyze(id)
    }
    router.push('/questions/entry')
  } finally { loading.value = false }
}
</script>

<style lang="scss" scoped>
.qfigure { display: flex; align-items: flex-start; gap: 12px; margin-top: 12px; > :first-child { flex: 0 1 auto; } .qcard__link { margin-top: 10px; flex-shrink: 0; } }
// ── 隐藏页面滚动条 ────────────────────────────────────────────
.page-root {
  scrollbar-width: none;
  &::-webkit-scrollbar { display: none; }
}

// ── 顶部操作栏（返回+操作按钮同行）────────────────────────────
.form-topbar {
  display: flex;
  align-items: center;
  gap: 10px;
}

// ── 返回按钮 ─────────────────────────────────────────────────
// ── 流程说明横幅 ─────────────────────────────────────────────
.flow-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 14px 20px;
  background: var(--indigo-light);
  border: 1.5px solid var(--indigo-border);
  border-radius: var(--r-xl);
  flex-wrap: wrap;
}

.flow-step {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-3);

  &--active {
    color: var(--indigo);
    font-weight: 600;

    .flow-step__num {
      background: var(--indigo);
      color: #fff;
    }
  }

  &__num {
    width: 22px;
    height: 22px;
    border-radius: 50%;
    background: var(--bg-muted);
    color: var(--text-3);
    font-size: 12px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
}

.flow-arrow {
  font-size: 14px;
  color: var(--indigo-border);
  font-weight: 600;
}

// ── 表单分区 ─────────────────────────────────────────────────
.ocr-btn.el-button {
  // 文字按钮去掉自带内边距，文字离卡片边缘的距离才准；悬停时不变底色
  margin-left: 0 !important;
  padding: 0 !important;
  height: auto !important;
  background: transparent !important;
  border-color: transparent !important;
  &:hover, &:focus, &:active { background: transparent !important; border-color: transparent !important; }
}

.form-section {
  padding: 5px 15px 15px;
  margin-bottom: 15px;
  border-radius: 4px;
}

// 题目盒子：flex 伸缩布局，自适应剩余高度
.stem-section {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  margin-bottom: 10px;

  :deep(.el-form-item__content) {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
  }

  :deep(.el-textarea),
  :deep(.el-textarea__inner) {
    flex: 1;
    min-height: 0;
    height: 100% !important;
    resize: none;
  }
}

.section-hint {
  font-size: 12.5px;
  color: var(--text-3);
  font-weight: 400;
}

// ── 大模型分析预览 ───────────────────────────────────────────
.analysis-preview {
  padding: 5px 15px 15px;
  margin-bottom: 0;
  border-radius: 4px !important;

}

.preview-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 14px;
  margin-bottom: 15px;

  @media (max-width: 640px) {
    grid-template-columns: 1fr;
  }
}

.preview-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  background: var(--bg-muted);
  border-radius: var(--r-xs);

  &__icon {
    color: var(--indigo);
    flex-shrink: 0;
    margin-top: 2px;
  }

  &__title {
    font-size: 13px;
    font-weight: 400;
    color: var(--text-1);
    margin-bottom: 2px;
  }

  &__desc {
    font-size: 12px;
    color: #9ca2af;
    line-height: 1.5;
  }
}

.recognizing-tip {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: var(--text-3);
}

.analyzing-spinner {
  display: inline-block;
  border: 1.5px solid var(--border-hover);
  border-top-color: var(--indigo);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin { to { transform: rotate(360deg); } }

.analysis-tip {
  font-size: 12.5px;
  color: var(--text-3);
  padding-top: 12px;
  border-top: 1px solid var(--border);
  line-height: 1.5;
}

// 深色主题：indigo 变为亮黄绿，图标上文字需改为深色
:global([data-theme="dark"]) .flow-step--active .flow-step__num {
  color: #0D0D0D;
}


// 深色主题：indigo 变为亮黄绿，图标上文字需改为深色
:global([data-theme="dark"]) .flow-step--active .flow-step__num {
  color: #0D0D0D;
}
</style>

<style>
/* 暗主题 form-section 全局覆盖（不加 scoped，确保选择器生效） */

[data-theme="dark"] .form-section .section-hint,
[data-theme="dark"] .analysis-preview .section-hint {
  color: var(--text-3) !important;
}

[data-theme="dark"] .analysis-tip {
  color: var(--text-3) !important;
  border-top-color: var(--border-hover) !important;
}

/* 背景同「保存草稿」按钮（无边框、无外发光）：渐变按按钮的宽度（约 90px）走完，其后保持末端色，不随盒子宽度拉伸 */
[data-theme="light"] .preview-item {
  background: linear-gradient(90deg, rgba(94, 141, 249, 0.20) 0, rgba(94, 141, 249, 0.05) 90px, rgba(94, 141, 249, 0.05)), #ffffff !important;
  border: none !important;
  box-shadow: none !important;
}

[data-theme="dark"] .preview-item {
  background: linear-gradient(90deg, rgba(120, 132, 214, 0.26) 0, rgba(120, 132, 214, 0.08) 90px, rgba(120, 132, 214, 0.08)) !important;
  border: none !important;
  box-shadow: none !important;
}
</style>
