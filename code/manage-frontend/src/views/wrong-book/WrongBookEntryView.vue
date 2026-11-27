<template>
  <div class="page-root">
    <StudentPickerBar @change="reload" />

    <div class="entry">
      <!-- 左：录入表单（题目区吃掉剩余高度；两个文字框默认 3 行、随内容增高） -->
      <div class="surface wb-pad entry__form">
        <div class="wb-row wb-wrap" style="margin-bottom: 14px">
          <WbTitle icon="camera">录入错题</WbTitle>
          <span v-if="overview" class="wb-muted wb-sp" style="font-size: 12px">
            今日已识别 <b class="wb-mono" style="color: var(--text-1)">{{ overview.daily_recognition_limit - overview.daily_recognition_left }}/{{ overview.daily_recognition_limit }}</b> · 手输不占次数
          </span>
        </div>

        <el-alert v-if="overview && !overview.external_enabled" type="warning" :closable="false" show-icon title="暂未开放错题录入" />

        <template v-else>
          <div class="entry__row">
            <div class="wb-field entry__subject"><label>学科</label>
              <WbSeg v-model="form.subject_code" :options="SUBJECTS.map((s) => ({ label: s.name, value: s.code }))" fill />
            </div>
            <div class="wb-field entry__source"><label>来源（选填）</label>
              <el-autocomplete v-model="form.source_note" :fetch-suggestions="suggestSource" :maxlength="SOURCE_MAX" clearable trigger-on-focus
                               placeholder="选择或直接输入，如：期中试卷" style="width: 100%" />
            </div>
          </div>

          <!-- 题目：上传图片 / 手输题干 -->
          <div class="wb-field entry__stem">
            <label>题目</label>
            <WbSeg v-model="mode" :options="[{ label: '上传图片', value: 'photo' }, { label: '手输题干', value: 'text' }]" />
            <el-upload v-if="mode === 'photo'" v-model:file-list="files" drag multiple :limit="4" accept="image/jpeg,image/png,image/webp"
                       :auto-upload="false" list-type="picture" :on-exceed="() => ElMessage.warning('一次最多 4 张')" :before-upload="() => false" class="entry__upload">
              <SvgIcon name="upload" :size="26" class="entry__upload-icon" />
              <div class="entry__upload-t">拖入图片，或 <em>点击上传</em></div>
              <div class="entry__upload-s">一张图一道题，最多 4 张，每张不超过 6MB。图片里请避开姓名等个人信息。</div>
            </el-upload>
            <div v-else class="entry__fill">
              <el-input v-model="form.stem_text" type="textarea" :rows="3" maxlength="5000" show-word-limit resize="none" placeholder="输入题干，公式可用 LaTeX，如 $x^2+1$" />
            </div>
          </div>

          <div class="wb-field entry__auto"><label>我的错误解答（选填，写了 AI 能指出错在哪一步）</label>
            <el-input v-model="form.student_answer" type="textarea" :autosize="{ minRows: 3 }" maxlength="5000" resize="none" placeholder="把你当时是怎么做的写下来" />
          </div>
          <div class="wb-field entry__auto"><label>我卡在哪一步（选填）</label>
            <el-input v-model="form.student_note" type="textarea" :autosize="{ minRows: 3 }" maxlength="200" resize="none" placeholder="如：不知道括号要不要都乘" />
          </div>

          <!-- 小提示在左，提交按钮在它右侧，同一行 -->
          <div class="entry__foot">
            <div class="wb-callout" style="--c: var(--indigo)">
              <b>小提示</b><span>写字清楚、光线均匀识别更准；识别不准也没关系，下一步可以直接改。</span>
            </div>
            <el-button type="primary" :loading="submitting" :disabled="!canSubmit" @click="submit"><SvgIcon name="wb_send" :size="14" style="margin-right: 6px" />提交分析</el-button>
          </div>
        </template>
      </div>

      <!-- 右：我录入的题（没有进行中 / 待确认 / 失败的题时整块不展示；左侧表单仍保持原来的宽度和位置，不铺满） -->
      <div v-if="list.length" class="surface wb-pad">
        <div class="wb-row">
          <WbTitle icon="wb_doc">我录入的题</WbTitle>
          <WbTabs v-model="listFilter" class="wb-sp" :options="FILTERS" />
        </div>
        <div v-if="!shownList.length" class="wb-muted recent__none">没有符合条件的题</div>
        <div v-else class="recent">
          <div v-for="it in shownList" :key="it.id" class="recent__row" @click="open(it.id)">
            <WbTag :color="STATUS_COLOR[it.status]" dot>
              <span v-if="it.status === 'parsing' || it.status === 'analyzing'" class="wb-spin" />{{ STATUS_TEXT[it.status] }}
            </WbTag>
            <span class="recent__subject">{{ it.subject }}</span>
            <span class="recent__stem">{{ it.stem || '（正在识别题干…）' }}</span>
            <WbTag v-if="it.needs_attention && it.status === 'to_confirm'" color="var(--amber)">需核对</WbTag>
            <span v-if="it.fail_reason" class="recent__fail" :title="it.fail_reason">{{ it.fail_reason }}</span>
            <button v-if="it.status === 'failed'" type="button" class="wb-link" @click.stop="retry(it.id)">重试</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type UploadUserFile } from 'element-plus'
import StudentPickerBar from '@/components/StudentPickerBar.vue'
import WbTitle from '@/components/wrong-book/WbTitle.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import WbTabs from '@/components/wrong-book/WbTabs.vue'
import { wrongBookApi, type ExternalListItem, type Overview } from '@/api/wrongBook'
import { useActingStudentStore } from '@/stores/actingStudent'
import { SOURCE_MAX, SOURCE_OPTIONS, SUBJECTS, STATUS_COLOR, STATUS_TEXT } from './constants'
import './wrongBook.css'

const router = useRouter()
const acting = useActingStudentStore()

const mode = ref<'photo' | 'text'>('photo')
const files = ref<UploadUserFile[]>([])
const form = reactive({ subject_code: 'MATH', source_note: '', stem_text: '', student_answer: '', student_note: '' })
const submitting = ref(false)
const overview = ref<Overview | null>(null)
const list = ref<ExternalListItem[]>([])

// 右侧列表过滤：全部 / 进行中（识别中 + 分析中）/ 待确认 / 失败
type ListFilter = 'all' | 'busy' | 'to_confirm' | 'failed'
const FILTERS: { label: string; value: ListFilter }[] = [
  { label: '全部', value: 'all' }, { label: '进行中', value: 'busy' }, { label: '待确认', value: 'to_confirm' }, { label: '失败', value: 'failed' },
]
const listFilter = ref<ListFilter>('all')
const shownList = computed(() => list.value.filter((i) => {
  if (listFilter.value === 'all') return true
  if (listFilter.value === 'busy') return i.status === 'parsing' || i.status === 'analyzing'
  return i.status === listFilter.value
}))
let timer: ReturnType<typeof setInterval> | undefined

const canSubmit = computed(() => !!acting.currentId && (mode.value === 'photo' ? files.value.length > 0 : form.stem_text.trim().length > 0))

/** 来源：聚焦即弹出常用来源，输入时按关键字过滤；也可以直接输入别的 */
function suggestSource(q: string, cb: (list: { value: string }[]) => void) {
  const kw = (q || '').trim()
  cb(SOURCE_OPTIONS.filter((o) => !kw || o.includes(kw)).map((value) => ({ value })))
}

async function loadList() {
  if (!acting.currentId) return
  list.value = (await wrongBookApi.listExternal(acting.studentParam)).items
  // 有识别中的就每 3 秒刷新，全部完成后停止
  const busy = list.value.some((i) => i.status === 'parsing' || i.status === 'analyzing')
  if (busy && !timer) timer = setInterval(loadList, 3000)
  if (!busy && timer) { clearInterval(timer); timer = undefined }
}

async function reload() {
  if (!acting.currentId) return
  overview.value = await wrongBookApi.overview({ student_id: acting.studentParam })
  await loadList()
}

async function submit() {
  submitting.value = true
  const ids: string[] = []
  try {
    const base = (): FormData => {
      const fd = new FormData()
      fd.append('subject_code', form.subject_code)
      if (acting.studentParam) fd.append('student_id', String(acting.studentParam))
      if ((form.source_note || '').trim()) fd.append('source_note', form.source_note.trim())
      if (form.student_answer.trim()) fd.append('student_answer', form.student_answer.trim())
      if (form.student_note.trim()) fd.append('student_note', form.student_note.trim())
      return fd
    }
    if (mode.value === 'photo') {
      for (const f of files.value) {
        if (!f.raw) continue
        const fd = base()
        fd.append('image', f.raw)
        ids.push((await wrongBookApi.createExternal(fd)).item_id)
      }
    } else {
      const fd = base()
      fd.append('stem_text', form.stem_text.trim())
      ids.push((await wrongBookApi.createExternal(fd)).item_id)
    }
  } catch { /* 拦截器已提示；已成功的会出现在右侧列表 */ } finally { submitting.value = false }

  if (!ids.length) return
  if (ids.length === 1) { router.push(`/wrong-book/entry/${ids[0]}`); return }
  ElMessage.success(`已提交 ${ids.length} 道题，分析完成后在右侧列表里核对`)
  files.value = []
  await reload()
}

function open(id: string) { router.push(`/wrong-book/entry/${id}`) }

async function retry(id: string) {
  await wrongBookApi.retryExternal(id, acting.studentParam)
  ElMessage.success('已重新提交识别')
  await loadList()
}

onMounted(reload)
onBeforeUnmount(() => timer && clearInterval(timer))
</script>

<style scoped>
/* 两栏：拉伸到同高，高度正好铺满页面（不超出，不出现整页滚动）；窗口太矮时录入卡片内部滚动 */
.entry { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(300px, 1fr); gap: 10px; align-items: stretch; }
.entry__form { display: flex; flex-direction: column; min-height: 0; overflow-y: auto; }
.entry__row { display: flex; gap: 18px; flex-wrap: wrap; align-items: flex-start; }
.entry__subject { flex: 1; min-width: 240px; }
.entry__source { flex: 1; min-width: 200px; }

/* 题目：吃掉剩余高度 */
.entry__stem { display: flex; flex-direction: column; flex: 1 1 0; min-height: 168px; margin-top: 14px; }   /* 168 = 标签 + 切换条 + 间距 + 上传区最小高度，再矮就由卡片内部滚动 */
.entry__stem > .wb-seg { align-self: flex-start; }
.entry__stem > label { flex-shrink: 0; }
/* 上传区：随剩余高度伸缩（不再写死 240px）；已选图片的缩略图列表出现时，整块在这里滚动 */
.entry__upload { flex: 1; display: flex; flex-direction: column; margin-top: 10px; min-height: 0; overflow-y: auto; }
.entry__upload :deep(.el-upload) { display: flex; flex: 1 1 0; width: 100%; min-height: 96px; container-type: size; container-name: drop; }
.entry__upload :deep(.el-upload-dragger) {
  flex: 1; width: 100%; height: 100%; min-height: 0; padding: 8px 20px; display: flex; flex-direction: column; align-items: center; justify-content: center; overflow: hidden;
  border-radius: 4px; border: 1px dashed var(--indigo-border); background: var(--indigo-dim);
}
.entry__upload :deep(.el-upload-dragger.is-dragover) { border-color: var(--indigo); background: color-mix(in srgb, var(--indigo) 16%, transparent); }
.entry__upload :deep(.el-upload-list) { margin-top: 10px; }
.entry__upload-icon { width: 56px !important; height: 56px !important; padding: 14px; margin-bottom: 12px; border-radius: 4px; color: var(--indigo);
  background: var(--indigo-dim); border: 1px solid var(--indigo-border); box-sizing: border-box; }
.entry__upload-t { font-weight: 600; color: var(--text-1); }
.entry__upload-t em { font-style: normal; color: var(--indigo); }
.entry__upload-s { margin-top: 3px; font-size: 12.5px; line-height: 1.5; color: var(--text-3); text-align: center; }
/* 上传区变矮时先收起图标，保证标题和提示文字始终完整显示、不被遮住 */
@container drop (max-height: 200px) { .entry__upload-icon { display: none; } }
@container drop (max-height: 130px) { .entry__upload-s { margin-top: 0; font-size: 12px; } }
.entry__fill { flex: 1; min-height: 73px; margin-top: 10px; display: flex; }
.entry__fill :deep(.el-textarea) { flex: 1; height: 100%; }
.entry__fill :deep(.el-textarea__inner) { height: 100% !important; min-height: 73px; }

/* 文字框：默认 3 行，随内容增高，不抢剩余空间 */
.entry__auto { flex: 0 0 auto; margin-top: 14px; }
.entry__foot { display: flex; align-items: center; gap: 10px; flex-shrink: 0; margin-top: 18px; }
/* 小提示与按钮同高（30px）：单行显示，放不下时省略 */
.entry__foot .wb-callout { flex: 1; min-width: 0; height: 30px; padding: 0 12px; align-items: center; line-height: 1; }
.entry__foot .wb-callout > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.entry__foot .el-button { flex-shrink: 0; }

/* 右：最近录入 */
.recent { margin-top: 6px; }
.recent__none { padding: 18px 0 6px; text-align: center; font-size: 13px; }
.recent__row { display: flex; align-items: center; gap: 10px; min-height: 40px; border-top: 1px solid var(--border); cursor: pointer; }
.recent__row:first-child { border-top: 0; }
.recent__row:hover { background: color-mix(in srgb, var(--indigo) 5%, transparent); }
.recent__subject { flex-shrink: 0; font-size: 12.5px; color: var(--text-2); }
.recent__stem { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-1); }
.recent__fail { max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; color: var(--red); }

@media (max-width: 1100px) { .entry { grid-template-columns: 1fr; flex: 1 0 auto; } .entry__form { overflow: visible; } }
</style>
