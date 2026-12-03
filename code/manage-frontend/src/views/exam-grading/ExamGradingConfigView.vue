<template>
  <div class="page-root wb-stack" v-loading="loading">
    <div class="wb-row wb-wrap" style="flex-shrink: 0">
      <div>
        <div class="wb-page-sub" style="margin-top: 0">调整学生上传试卷的限额和 AI 批改参数。保存后立即生效，已经在处理中的试卷不受影响。</div>
      </div>
      <div class="wb-row wb-sp">
        <el-button :disabled="!canEdit || saving" @click="resetDefaults"><template #icon><SvgIcon name="reset_default" :size="14" /></template>恢复默认值</el-button>
        <el-button type="primary" :disabled="!canEdit || !dirty" :loading="saving" @click="save"><template #icon><SvgIcon name="save" :size="14" /></template>保存</el-button>
      </div>
    </div>

    <div v-if="!canEdit && !loading" class="wb-callout" style="--c: var(--amber)"><b>只读</b><span>配置只有超级管理员可以修改，你可以查看当前的取值。</span></div>

    <template v-if="form">
      <section class="surface wb-pad cfg">
        <WbTitle icon="upload">上传与限额</WbTitle>
        <el-form label-width="170px" class="cfg__form" @submit.prevent>
          <el-form-item label="试卷批改开关">
            <el-switch v-model="form.enabled" :disabled="!canEdit" />
            <span class="cfg__hint">关闭后学生不能再上传新试卷（已有试卷仍可查看），方便灰度和控制成本</span>
          </el-form-item>
          <el-form-item label="每人每日上传份数">
            <el-input-number v-model="form.daily_upload_limit" :min="1" :max="50" :step="1" :disabled="!canEdit" />
            <span class="cfg__unit">份</span>
            <span class="cfg__hint">按北京时间自然日计算，删除的试卷也计入。1 ~ 50，默认 {{ view?.defaults.daily_upload_limit }}</span>
          </el-form-item>
          <el-form-item label="单份试卷最多页数">
            <el-input-number v-model="form.max_pages" :min="1" :max="20" :step="1" :disabled="!canEdit" />
            <span class="cfg__unit">页</span>
            <span class="cfg__hint">每页一张图片。1 ~ 20，默认 {{ view?.defaults.max_pages }}</span>
          </el-form-item>
          <el-form-item label="单张图片大小上限">
            <el-input-number v-model="form.max_image_mb" :min="1" :max="20" :step="1" :disabled="!canEdit" />
            <span class="cfg__unit">MB</span>
            <span class="cfg__hint">学生端会先压缩再上传，这里限制的是压缩后的大小。1 ~ 20，默认 {{ view?.defaults.max_image_mb }}</span>
          </el-form-item>
          <el-form-item label="单份试卷最多题数">
            <el-input-number v-model="form.max_questions" :min="10" :max="200" :step="10" :disabled="!canEdit" />
            <span class="cfg__unit">题</span>
            <span class="cfg__hint">识别出的题目超过它会被截断。10 ~ 200，默认 {{ view?.defaults.max_questions }}</span>
          </el-form-item>
        </el-form>
      </section>

      <section class="surface wb-pad cfg">
        <WbTitle icon="analyse">AI 批改</WbTitle>
        <el-form label-width="170px" class="cfg__form" @submit.prevent>
          <el-form-item label="每题 AI 重判次数">
            <el-input-number v-model="form.rejudge_limit" :min="0" :max="10" :step="1" :disabled="!canEdit" />
            <span class="cfg__unit">次</span>
            <span class="cfg__hint">学生带补充说明请 AI 重判的次数，0 表示不允许重判。0 ~ 10，默认 {{ view?.defaults.rejudge_limit }}</span>
          </el-form-item>
          <el-form-item label="低把握阈值">
            <el-input-number v-model="attentionPct" :min="50" :max="95" :step="5" :disabled="!canEdit" />
            <span class="cfg__unit">%</span>
            <span class="cfg__hint">识别把握低于它标「建议核对」；判分把握低于它判为「无法判定」，由学生自评。50% ~ 95%，默认 {{ pct(view?.defaults.attention_threshold) }}%</span>
          </el-form-item>
          <el-form-item label="带图判题">
            <el-switch v-model="form.figure_grading" :disabled="!canEdit" />
            <span class="cfg__hint">开启后，含「如图」的题会连同该页原图一起交给视觉模型判分；关闭则这类题标「无法判定」，由学生对照参考答案自评。几何卷里含图题可能占一半以上。开启会让判分更慢（含图的页约 20~60 秒）、更费 token；画图 / 作图题模型看不到学生画的内容，不会判对</span>
          </el-form-item>
          <el-form-item label="题图重画">
            <el-switch v-model="form.figure_redraw" :disabled="!canEdit" />
            <span class="cfg__hint">开启后，识别完成会在后台把含图题的图（几何图、简单电路图）重画成系统统一风格，AI 对比原图校验通过才展示，否则显示「暂未能还原」并提供原图入口；判分仍用原图。每张图最多约 8 次模型调用、1~4 分钟，较费 token，放行率约 3~4 成（几何卷实测，放行不了的显示「暂未能还原」）。关闭后新试卷不再生成，已生成的图照常显示</span>
          </el-form-item>
          <el-form-item label="识别时启用长思考">
            <el-switch v-model="form.recognize_thinking" :disabled="!canEdit" />
            <span class="cfg__hint">建议保持开启。真实试卷实测：关闭后识别快约 4 倍、更省 token，但会把手写的「&lt;」读成「&gt;」、把缺损的「÷」读成「-」，导致误判对错。只影响识别，不影响判分</span>
          </el-form-item>
        </el-form>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import WbTitle from '@/components/wrong-book/WbTitle.vue'
import { examGradingConfigApi, type ExamGradingConfig, type ExamGradingConfigView } from '@/api/examGradingConfig'
import { useAuthStore } from '@/stores/auth'
import '@/views/wrong-book/wrongBook.css'

const auth = useAuthStore()
const canEdit = computed(() => auth.isSuperAdmin)
const loading = ref(true)
const saving = ref(false)
const view = ref<ExamGradingConfigView | null>(null)
const form = ref<ExamGradingConfig | null>(null)
const saved = ref('')   // 已保存值的序列化，用来判断有没有改动

const pct = (v?: number) => Math.round((v ?? 0) * 100)
/** 阈值在界面上按百分数填，接口里是 0 ~ 1 的小数 */
const attentionPct = computed({ get: () => pct(form.value?.attention_threshold), set: (v: number) => { if (form.value) form.value.attention_threshold = Math.round(v) / 100 } })
const dirty = computed(() => !!form.value && JSON.stringify(form.value) !== saved.value)

function apply(cfg: ExamGradingConfig) {
  form.value = JSON.parse(JSON.stringify(cfg))
  saved.value = JSON.stringify(cfg)
}

async function load() {
  loading.value = true
  try {
    view.value = await examGradingConfigApi.get()
    apply(view.value.config)
  } finally { loading.value = false }
}

/** 只恢复页面上的数值，点「保存」后才生效 */
function resetDefaults() {
  if (!view.value) return
  form.value = JSON.parse(JSON.stringify(view.value.defaults))
}

async function save() {
  if (!form.value) return
  saving.value = true
  try {
    apply(await examGradingConfigApi.save(form.value))
    ElMessage.success('已保存，之后的上传和批改按新配置执行')
  } catch { /* 拦截器已提示 */ } finally { saving.value = false }
}

onMounted(load)
</script>

<style scoped>
.cfg { display: flex; flex-direction: column; gap: 12px; }
.cfg__form :deep(.el-form-item) { margin-bottom: 14px; }
.cfg__form :deep(.el-form-item__label) { font-size: 13px; color: var(--text-1); }
.cfg__unit { margin-left: 8px; font-size: 13px; color: var(--text-2); }
.cfg__hint { margin-left: 12px; font-size: 12px; line-height: 1.6; color: var(--text-3); }
</style>
