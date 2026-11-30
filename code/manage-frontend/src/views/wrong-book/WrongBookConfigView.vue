<template>
  <div class="page-root wb-stack" v-loading="loading">
    <div class="wb-row wb-wrap" style="flex-shrink: 0">
      <div>
        <WbTitle icon="config" page>错题本配置</WbTitle>
        <div class="wb-page-sub">调整掌握标准、复习节奏和录入额度。保存后只对之后的作答生效，已有错题不会重算。</div>
      </div>
      <div class="wb-row wb-sp">
        <el-button :disabled="!canEdit || saving" @click="resetDefaults"><template #icon><SvgIcon name="reset_default" :size="14" /></template>恢复默认值</el-button>
        <el-button type="primary" :disabled="!canEdit || !dirty || !!problem" :loading="saving" @click="save"><template #icon><SvgIcon name="save" :size="14" /></template>保存</el-button>
      </div>
    </div>

    <div v-if="!canEdit && !loading" class="wb-callout" style="--c: var(--amber)"><b>只读</b><span>配置只有超级管理员可以修改，你可以查看当前的取值。</span></div>
    <div v-if="problem" class="wb-callout" style="--c: var(--red)"><b>需要调整</b><span>{{ problem }}</span></div>

    <template v-if="form">
      <section class="surface wb-pad cfg">
        <WbTitle icon="check_circle">掌握标准</WbTitle>
        <el-form label-width="170px" class="cfg__form" @submit.prevent>
          <el-form-item label="已攻克阈值">
            <el-input-number v-model="thresholdPct" :min="60" :max="95" :step="5" :disabled="!canEdit" />
            <span class="cfg__unit">%</span>
            <span class="cfg__hint">掌握概率达到它，这道题算「已攻克」。60% ~ 95%，默认 {{ pct(view?.defaults.threshold) }}%</span>
          </el-form-item>
        </el-form>
      </section>

      <section class="surface wb-pad cfg">
        <WbTitle icon="slot_review">复习节奏</WbTitle>
        <el-form label-width="170px" class="cfg__form" @submit.prevent>
          <el-form-item label="复习间隔（天）">
            <div class="cfg__rounds">
              <label v-for="(_, i) in form.intervals" :key="i" class="cfg__round">
                <span>第 <b class="wb-mono">{{ i + 1 }}</b> 轮</span>
                <el-input-number v-model="form.intervals[i]" :min="1" :max="365" :step="1" size="small" controls-position="right" :disabled="!canEdit" />
              </label>
            </div>
            <div class="cfg__hint cfg__hint--block">做对且已到期进入下一轮，第 {{ form.intervals.length }} 轮做对后移出复习队列；做错或不会回到第 1 轮。必须逐轮递增，默认 {{ view?.defaults.intervals.join(' / ') }} 天。轮数固定为 {{ view?.rounds }} 轮。</div>
          </el-form-item>
          <el-form-item label="每日复习上限">
            <el-input-number v-model="form.daily_review_cap" :min="1" :max="200" :step="5" :disabled="!canEdit" />
            <span class="cfg__unit">道</span>
            <span class="cfg__hint">今日复习最多出多少道，超出的顺延到之后，避免一次攒太多。1 ~ 200，默认 {{ view?.defaults.daily_review_cap }}</span>
          </el-form-item>
        </el-form>
      </section>

      <section class="surface wb-pad cfg">
        <WbTitle icon="camera">拍照 / 手输录入</WbTitle>
        <el-form label-width="170px" class="cfg__form" @submit.prevent>
          <el-form-item label="外部录入开关">
            <el-switch v-model="form.external_enabled" :disabled="!canEdit" />
            <span class="cfg__hint">关闭后学生、家长不能再录入新的错题（已有的不受影响），方便灰度和控制成本</span>
          </el-form-item>
          <el-form-item label="每学生每日识别上限">
            <el-input-number v-model="form.daily_recognition_cap" :min="1" :max="500" :step="5" :disabled="!canEdit" />
            <span class="cfg__unit">次</span>
            <span class="cfg__hint">每个学生每天最多识别几次，1 ~ 500，默认 {{ view?.defaults.daily_recognition_cap }}</span>
          </el-form-item>
          <el-form-item label="识别置信度阈值">
            <el-input-number v-model="confidencePct" :min="30" :max="95" :step="5" :disabled="!canEdit" />
            <span class="cfg__unit">%</span>
            <span class="cfg__hint">识别结果的把握低于它，确认入本时标橙提醒核对。30% ~ 95%，默认 {{ pct(view?.defaults.confidence_threshold) }}%</span>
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
import { wrongBookConfigApi, type WrongBookConfig, type WrongBookConfigView } from '@/api/wrongBookConfig'
import { useAuthStore } from '@/stores/auth'
import './wrongBook.css'

const auth = useAuthStore()
const canEdit = computed(() => auth.isSuperAdmin)
const loading = ref(true)
const saving = ref(false)
const view = ref<WrongBookConfigView | null>(null)
const form = ref<WrongBookConfig | null>(null)
const saved = ref('')   // 已保存值的序列化，用来判断有没有改动

const pct = (v?: number) => Math.round((v ?? 0) * 100)
/** 阈值在界面上按百分数填，接口里是 0 ~ 1 的小数 */
const thresholdPct = computed({ get: () => pct(form.value?.threshold), set: (v: number) => { if (form.value) form.value.threshold = Math.round(v) / 100 } })
const confidencePct = computed({ get: () => pct(form.value?.confidence_threshold), set: (v: number) => { if (form.value) form.value.confidence_threshold = Math.round(v) / 100 } })

const dirty = computed(() => !!form.value && JSON.stringify(form.value) !== saved.value)
/** 复习间隔必须逐轮递增，填错时在顶部提示，保存按钮置灰 */
const problem = computed(() => {
  const iv = form.value?.intervals
  if (!iv) return ''
  const bad = iv.findIndex((d, i) => i > 0 && d <= iv[i - 1])
  return bad > 0 ? `复习间隔需要逐轮递增：第 ${bad + 1} 轮（${iv[bad]} 天）要大于第 ${bad} 轮（${iv[bad - 1]} 天）` : ''
})

function apply(cfg: WrongBookConfig) {
  form.value = JSON.parse(JSON.stringify(cfg))
  saved.value = JSON.stringify(cfg)
}

async function load() {
  loading.value = true
  try {
    view.value = await wrongBookConfigApi.get()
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
    apply(await wrongBookConfigApi.save(form.value))
    ElMessage.success('已保存，之后的作答和录入按新配置执行')
  } catch { /* 拦截器已提示 */ } finally { saving.value = false }
}

onMounted(load)
</script>

<style scoped>
.cfg { display: flex; flex-direction: column; gap: 12px; }
.cfg__form :deep(.el-form-item) { margin-bottom: 14px; }
.cfg__form :deep(.el-form-item__label) { font-size: 13px; color: var(--text-1); }
.cfg__unit { margin-left: 8px; font-size: 13px; color: var(--text-2); }
.cfg__hint { margin-left: 12px; font-size: 12px; color: var(--text-3); }
.cfg__hint--block { display: block; width: 100%; margin: 8px 0 0; line-height: 1.6; }
.cfg__rounds { display: flex; flex-wrap: wrap; gap: 10px 14px; width: 100%; }
.cfg__round { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--text-2); }
.cfg__round :deep(.el-input-number) { width: 110px; }
</style>
