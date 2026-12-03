<template>
  <div class="page-root">
    <StudentPickerBar @change="reload" />

    <div class="entry">
      <!-- 左：录入表单（题目区吃掉剩余高度；两个文字框默认 3 行、随内容增高） -->
      <div class="surface wb-pad entry__form">
        <div class="wb-row wb-wrap" style="margin-bottom: 14px">
          <WbTitle icon="camera">录入错题</WbTitle>
          <span v-if="overview" class="wb-muted wb-sp" style="font-size: 12px">
            今日已识别 <b class="wb-mono" style="color: var(--text-1)">{{ overview.daily_recognition_limit - overview.daily_recognition_left }}/{{ overview.daily_recognition_limit }}</b>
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

          <!-- 题目图片：点击 / 拖入添加，缩略图网格（同我的试卷上传） -->
          <div class="wb-field entry__pics">
            <label>题目图片　<span class="wb-muted">一张图一道题，最多 {{ MAX_PICS }} 张</span></label>
            <div class="zone" :class="{ 'is-over': fileOver, 'is-empty': !items.length }" @dragover.prevent="fileOver = true" @dragleave.self="fileOver = false" @drop.prevent="onDropFiles">
              <button v-if="!items.length" type="button" class="zone__empty" :disabled="submitting" @click="pick?.click()">
                <SvgIcon name="upload" :size="26" class="zone__icon" />
                <span class="zone__t">拖入图片，或 <em>点击上传</em></span>
                <span class="zone__s">一张图一道题，最多 {{ MAX_PICS }} 张，支持 JPG / PNG / HEIC，提交前自动压缩。图片里请避开姓名等个人信息。</span>
              </button>

              <div v-else class="zone__grid">
                <div v-for="(it, i) in items" :key="it.uid" class="thumb">
                  <img :src="it.url" :alt="`第 ${i + 1} 张`" draggable="false" @click="preview = i" />
                  <span class="thumb__no wb-mono">{{ i + 1 }}</span>
                  <button v-if="!submitting" type="button" class="thumb__del" :aria-label="`删除第 ${i + 1} 张`" @click.stop="remove(i)">
                    <SvgIcon name="delete" :size="13" />
                  </button>
                </div>
                <button v-if="items.length < MAX_PICS" type="button" class="thumb thumb--add" :disabled="submitting" @click="pick?.click()">
                  <SvgIcon name="add" :size="22" class="zone__icon" />
                  <span class="zone__t">继续添加</span>
                </button>
              </div>
            </div>
            <input ref="pick" type="file" multiple accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif" class="entry__file" @change="onPick" />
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
            <button v-if="it.status === 'to_confirm' || it.status === 'failed'" type="button" class="wb-link recent__del" :aria-label="`删除这道题`" title="删除" @click.stop="removeItem(it)">
              <SvgIcon name="delete" :size="14" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <el-image-viewer v-if="preview !== null" :url-list="items.map((i) => i.url)" :initial-index="preview" teleported @close="preview = null" />
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import StudentPickerBar from '@/components/StudentPickerBar.vue'
import WbTitle from '@/components/wrong-book/WbTitle.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import WbTabs from '@/components/wrong-book/WbTabs.vue'
import { wrongBookApi, type ExternalListItem, type Overview } from '@/api/wrongBook'
import { useActingStudentStore } from '@/stores/actingStudent'
import { SOURCE_MAX, SOURCE_OPTIONS, SUBJECTS, STATUS_COLOR, STATUS_TEXT } from './constants'
import { pickImages } from '@/views/exam-grading/examLogic'
import { UPLOAD_DEFAULTS } from '@/views/exam-grading/constants'
import { compressImage } from '@/utils/compressImage'
import './wrongBook.css'

const router = useRouter()
const acting = useActingStudentStore()

const MAX_PICS = 8, MAX_MB = UPLOAD_DEFAULTS.maxRawMb          // 压缩前的原图上限；提交前会自动压缩，不再受后端 6MB 限制
interface PicItem { uid: number; file: File; url: string }
const items = ref<PicItem[]>([])
const preview = ref<number | null>(null)
const pick = ref<HTMLInputElement | null>(null)
const fileOver = ref(false)
let seq = 0
const form = reactive({ subject_code: 'MATH', source_note: '' })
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

const canSubmit = computed(() => !!acting.currentId && items.value.length > 0)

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
      return fd
    }
    // 先全部压缩好再上传，某张读不了就整体停下，不会提交一半
    const imgs: File[] = []
    for (let i = 0; i < items.value.length; i++) {
      try { imgs.push(await compressImage(items.value[i].file, UPLOAD_DEFAULTS.maxEdge, UPLOAD_DEFAULTS.quality)) } catch (e) {
        ElMessage.error(`第 ${i + 1} 张（${items.value[i].file.name}）：${(e as Error).message}`)
        return
      }
    }
    for (const img of imgs) {
      const fd = base()
      fd.append('image', img)
      ids.push((await wrongBookApi.createExternal(fd)).item_id)
    }
  } catch { /* 拦截器已提示；已成功的会出现在右侧列表 */ } finally { submitting.value = false }

  if (!ids.length) return
  if (ids.length === 1) { router.push(`/wrong-book/entry/${ids[0]}`); return }
  ElMessage.success(`已提交 ${ids.length} 道题，分析完成后在右侧列表里核对`)
  items.value.forEach((i) => URL.revokeObjectURL(i.url))
  items.value = []
  await reload()
}

function addFiles(fs: File[]) {
  const r = pickImages(items.value.length, fs, MAX_PICS, MAX_MB)
  if (r.notImage) ElMessage.warning(`有 ${r.notImage} 个文件不是图片，已忽略`)
  if (r.tooBig) ElMessage.warning(`有 ${r.tooBig} 张图片超过 ${MAX_MB}MB，已忽略`)
  if (r.overflow) ElMessage.warning(`一次最多 ${MAX_PICS} 张，多出的 ${r.overflow} 张已忽略`)
  for (const f of r.accepted) items.value.push({ uid: ++seq, file: f, url: URL.createObjectURL(f) })
}
function onPick(e: Event) {
  const input = e.target as HTMLInputElement
  addFiles(Array.from(input.files ?? []))
  input.value = ''
}
function onDropFiles(e: DragEvent) {
  fileOver.value = false
  if (submitting.value) return
  addFiles(Array.from(e.dataTransfer?.files ?? []))
}
function remove(i: number) {
  URL.revokeObjectURL(items.value[i].url)
  items.value.splice(i, 1)
}

function open(id: string) { router.push(`/wrong-book/entry/${id}`) }

async function retry(id: string) {
  await wrongBookApi.retryExternal(id, acting.studentParam)
  ElMessage.success('已重新提交识别')
  await loadList()
}

/** 删除待确认 / 失败的题（等同「暂不入本」：条目不再出现，不影响错题本） */
async function removeItem(it: ExternalListItem) {
  try { await ElMessageBox.confirm('删除后这道题不会进入错题本，确定删除吗？', '删除这道题', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) } catch { return }
  try {
    await wrongBookApi.discardExternal(it.id, acting.studentParam)
    ElMessage.success('已删除')
    await loadList()
  } catch { /* 拦截器已提示 */ }
}

onMounted(reload)
onBeforeUnmount(() => { timer && clearInterval(timer); items.value.forEach((i) => URL.revokeObjectURL(i.url)) })
</script>

<style scoped>
/* 两栏：拉伸到同高，高度正好铺满页面（不超出，不出现整页滚动）；窗口太矮时录入卡片内部滚动 */
.entry { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(300px, 1fr); gap: 10px; align-items: stretch; }
.entry__form { display: flex; flex-direction: column; min-height: 0; overflow-y: auto; }
.entry__row { display: flex; gap: 18px; flex-wrap: wrap; align-items: flex-start; }
.entry__subject { flex: 1; min-width: 240px; }
.entry__source { flex: 1; min-width: 200px; }

/* 图片区：虚线框撑满剩余高度，空时是大的上传提示，有图时是缩略图网格（同我的试卷上传） */
.entry__pics { display: flex; flex-direction: column; flex: 1 1 0; min-height: 220px; margin-top: 14px; }
.entry__pics > label { flex-shrink: 0; }
.entry__file { display: none; }
.zone { flex: 1; min-height: 0; margin-top: 6px; overflow-y: auto; border-radius: 4px; border: 1px dashed var(--indigo-border); background: var(--indigo-dim); padding: 10px; }
.zone.is-over { border-color: var(--indigo); background: color-mix(in srgb, var(--indigo) 16%, transparent); }
.zone.is-empty { padding: 0; display: flex; }
.zone__empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 8px 20px; border: 0; background: transparent; font: inherit; cursor: pointer; color: var(--text-1); }
.zone__empty:disabled { cursor: not-allowed; opacity: 0.6; }
.zone__icon { width: 56px !important; height: 56px !important; padding: 14px; margin-bottom: 12px; border-radius: 4px; color: var(--indigo);
  background: var(--indigo-dim); border: 1px solid var(--indigo-border); box-sizing: border-box; }
.zone__t { font-weight: 600; color: var(--text-1); }
.zone__t em { font-style: normal; color: var(--indigo); }
.zone__s { margin-top: 3px; font-size: 12.5px; line-height: 1.5; color: var(--text-3); text-align: center; }
.zone__grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(112px, 1fr)); gap: 10px; }
.thumb { position: relative; aspect-ratio: 3 / 4; border-radius: 4px; overflow: hidden; border: 1px solid var(--border); background: var(--bg-surface); }
.thumb img { width: 100%; height: 100%; object-fit: cover; display: block; cursor: zoom-in; }
.thumb__no { position: absolute; left: 6px; top: 6px; min-width: 20px; height: 20px; padding: 0 5px; display: inline-flex; align-items: center; justify-content: center;
  border-radius: 10px; font-size: 12px; font-weight: 600; color: #fff; background: rgba(0, 0, 0, 0.55); }
.thumb__del { position: absolute; right: 6px; top: 6px; width: 22px; height: 22px; display: inline-flex; align-items: center; justify-content: center; padding: 0;
  border: 0; border-radius: 4px; cursor: pointer; color: #fff; background: rgba(0, 0, 0, 0.55); }
.thumb__del:hover { background: var(--red); }
.thumb--add { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; padding: 8px; font: inherit; cursor: pointer; border: 1px dashed var(--indigo-border); background: transparent; }
.thumb--add:hover:not(:disabled) { border-color: var(--indigo); }
.thumb--add:disabled { cursor: not-allowed; opacity: 0.6; }
.thumb--add .zone__icon { width: 36px !important; height: 36px !important; padding: 8px; margin-bottom: 2px; }
.thumb--add .zone__t { font-size: 12.5px; }

/* 文字框：默认 3 行，随内容增高，不抢剩余空间 */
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
.recent__del { flex-shrink: 0; display: inline-flex; align-items: center; margin-right: 6px; color: var(--text-3); }
.recent__del:hover { color: var(--red); }
.recent__fail { max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; color: var(--red); }

@media (max-width: 1100px) { .entry { grid-template-columns: 1fr; flex: 1 0 auto; } .entry__form { overflow: visible; } }
</style>
