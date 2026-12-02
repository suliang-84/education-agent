<template>
  <div class="page-root">
    <div class="entry">
      <!-- 左：上传表单（图片区吃掉剩余高度，同错题录入） -->
      <div class="surface wb-pad entry__form">
        <div class="wb-row wb-wrap" style="margin-bottom: 14px">
          <WbTitle icon="upload">上传试卷</WbTitle>
          <span class="wb-muted wb-sp" style="font-size: 12px">
            已选 <b class="wb-mono" style="color: var(--text-1)">{{ items.length }}/{{ UPLOAD_DEFAULTS.maxPages }}</b> 张 · 提交前自动压缩
          </span>
        </div>

        <div class="entry__row">
          <div class="wb-field entry__subject"><label>学科</label>
            <WbSeg v-model="form.subject_code" :options="SUBJECTS.map((s) => ({ label: s.name, value: s.code }))" fill />
          </div>
          <div class="wb-field entry__source"><label>试卷名称（选填）</label>
            <el-autocomplete v-model="form.title" :fetch-suggestions="suggestTitle" :maxlength="100" clearable trigger-on-focus :disabled="submitting"
                             placeholder="选择或直接输入，如：期中试卷（不填则自动命名）" style="width: 100%" />
          </div>
        </div>

        <!-- 试卷图片：点击 / 拖入添加，缩略图可拖动排序 -->
        <div class="wb-field entry__pics">
          <label>试卷图片　<span class="wb-muted">按页序排列，可拖动调整顺序</span></label>
          <div class="zone" :class="{ 'is-over': fileOver, 'is-empty': !items.length }" @dragover.prevent="fileOver = true" @dragleave.self="fileOver = false" @drop.prevent="onDropFiles">
            <button v-if="!items.length" type="button" class="zone__empty" :disabled="submitting" @click="pick?.click()">
              <SvgIcon name="upload" :size="26" class="zone__icon" />
              <span class="zone__t">拖入图片，或 <em>点击上传</em></span>
              <span class="zone__s">按页序一次选多张，最多 {{ UPLOAD_DEFAULTS.maxPages }} 张，支持 JPG / PNG / HEIC。图片里请避开姓名等个人信息。</span>
            </button>

            <div v-else class="zone__grid">
              <div v-for="(it, i) in items" :key="it.uid" class="thumb" :class="{ 'is-over': overIndex === i && dragFrom !== i, 'is-drag': dragFrom === i }"
                   :draggable="!submitting" @dragstart="onDragStart(i, $event)" @dragover.prevent="overIndex = i" @dragleave="overIndex = null"
                   @drop.prevent.stop="onDropOn(i)" @dragend="resetDrag">
                <img :src="it.url" :alt="`第 ${i + 1} 页`" draggable="false" @click="preview = i" />
                <span class="thumb__no wb-mono">{{ i + 1 }}</span>
                <button v-if="!submitting" type="button" class="thumb__del" :aria-label="`删除第 ${i + 1} 页`" @click.stop="remove(i)">
                  <SvgIcon name="delete" :size="13" />
                </button>
              </div>
              <button v-if="items.length < UPLOAD_DEFAULTS.maxPages" type="button" class="thumb thumb--add" :disabled="submitting" @click="pick?.click()">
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
            <b>小提示</b><span>平整、光线均匀识别更准；图片顺序乱了也没关系，识别后会按试卷上印的页码自动整理，并自动开始 AI 批改。</span>
          </div>
          <span v-if="progress" class="wb-muted entry__progress"><span class="wb-spin" /> {{ progress }}</span>
          <el-button type="primary" :loading="submitting" :disabled="!items.length" @click="submit">
            <SvgIcon name="wb_send" :size="14" style="margin-right: 6px" />上传并批改
          </el-button>
        </div>
      </div>

      <!-- 右：我的试卷（没有试卷时整块不展示；左侧表单仍保持原来的宽度和位置，不铺满） -->
      <div v-if="list.length" class="surface wb-pad">
        <div class="wb-row">
          <WbTitle icon="wb_doc">我的试卷</WbTitle>
          <WbTabs v-model="listFilter" class="wb-sp" :options="FILTERS" />
        </div>
        <div v-if="!shownList.length" class="wb-muted recent__none">没有符合条件的试卷</div>
        <div v-else class="recent">
          <div v-for="it in shownList" :key="it.id" class="recent__row" @click="router.push(paperRoute(it))">
            <WbTag :color="PAPER_STATUS[it.status].color" dot>
              <span v-if="isProcessing(it.status)" class="wb-spin" />{{ it.queued ? '排队中' : PAPER_STATUS[it.status].text }}
            </WbTag>
            <span class="recent__subject">{{ it.subject.name }}</span>
            <span class="recent__stem" :title="it.title">{{ it.title || '未命名试卷' }}</span>
            <span v-if="it.status === 'graded'" class="recent__acc wb-mono">{{ formatAccuracy(it.accuracy) }}</span>
            <span v-if="it.status === 'failed'" class="recent__fail" :title="FAIL_TEXT[(it.fail_reason ?? 'other') as FailReason]">{{ FAIL_TEXT[(it.fail_reason ?? 'other') as FailReason] }}</span>
            <button v-if="it.status === 'failed'" type="button" class="wb-link" @click.stop="retry(it.id)">重试</button>
          </div>
        </div>
        <div class="recent__more"><button type="button" class="wb-link" @click="router.push('/exam-grading/papers')">查看全部试卷 →</button></div>
      </div>
    </div>

    <el-image-viewer v-if="preview !== null" :url-list="items.map((i) => i.url)" :initial-index="preview" teleported @close="preview = null" />
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import WbTitle from '@/components/wrong-book/WbTitle.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import WbTabs from '@/components/wrong-book/WbTabs.vue'
import { examGradingApi } from '@/api/examGrading'
import { compressImage } from '@/utils/compressImage'
import type { FailReason, PaperListItem } from '@/types/examGrading'
import { SOURCE_OPTIONS, SUBJECTS } from '@/views/wrong-book/constants'
import { FAIL_TEXT, PAPER_STATUS, UPLOAD_DEFAULTS } from './constants'
import { formatAccuracy, isProcessing, moveItem, paperRoute, pickImages, pollInterval } from './examLogic'
import { useExamPolling } from './useExamPolling'
import '@/views/wrong-book/wrongBook.css'

interface PicItem { uid: number; file: File; url: string }

const router = useRouter()
const form = reactive({ subject_code: 'MATH', title: '' })
const items = ref<PicItem[]>([])
const submitting = ref(false)
const progress = ref('')
const preview = ref<number | null>(null)
const pick = ref<HTMLInputElement | null>(null)
const fileOver = ref(false)
const dragFrom = ref<number | null>(null)
const overIndex = ref<number | null>(null)
let seq = 0

// ── 右侧：我的试卷（最近 20 份，有处理中的每 5 秒刷新） ──
type ListFilter = 'all' | 'busy' | 'to_check' | 'failed'
const FILTERS: { label: string; value: ListFilter }[] = [
  { label: '全部', value: 'all' }, { label: '进行中', value: 'busy' }, { label: '待校对', value: 'to_check' }, { label: '失败', value: 'failed' },
]
const listFilter = ref<ListFilter>('all')
const list = ref<PaperListItem[]>([])
const shownList = computed(() => list.value.filter((p) => {
  if (listFilter.value === 'all') return true
  if (listFilter.value === 'busy') return isProcessing(p.status)
  return p.status === listFilter.value
}))
async function loadList() {
  list.value = (await examGradingApi.list({ page: 1, limit: 20, sort: 'created_desc' })).list
}
const { refresh } = useExamPolling(loadList, () => list.value.some((p) => isProcessing(p.status)), pollInterval('list'))
async function retry(id: string) {
  try { await examGradingApi.retry(id); ElMessage.success('已重新开始处理'); await refresh() } catch { /* 拦截器已提示 */ }
}

function suggestTitle(q: string, cb: (list: { value: string }[]) => void) {
  const kw = (q || '').trim()
  cb(SOURCE_OPTIONS.filter((s) => !kw || s.includes(kw)).map((value) => ({ value })))
}

// ── 选图 / 排序 ──
function addFiles(list: File[]) {
  const r = pickImages(items.value.length, list, UPLOAD_DEFAULTS.maxPages, UPLOAD_DEFAULTS.maxRawMb)
  if (r.notImage) ElMessage.warning(`有 ${r.notImage} 个文件不是图片，已忽略`)
  if (r.tooBig) ElMessage.warning(`有 ${r.tooBig} 张图片超过 ${UPLOAD_DEFAULTS.maxRawMb}MB，已忽略`)
  if (r.overflow) ElMessage.warning(`一份试卷最多 ${UPLOAD_DEFAULTS.maxPages} 张，多出的 ${r.overflow} 张已忽略`)
  for (const f of r.accepted) items.value.push({ uid: ++seq, file: f, url: URL.createObjectURL(f) })
}

function onPick(e: Event) {
  const input = e.target as HTMLInputElement
  addFiles(Array.from(input.files ?? []))
  input.value = ''                       // 允许再次选择同一张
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

// 拖动排序（缩略图之间）；从外部拖入文件走 onDropFiles
function onDragStart(i: number, e: DragEvent) {
  dragFrom.value = i
  e.dataTransfer?.setData('text/plain', String(i))
  if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move'
}
function onDropOn(to: number) {
  if (dragFrom.value !== null) items.value = moveItem(items.value, dragFrom.value, to)
  resetDrag()
}
function resetDrag() {
  dragFrom.value = null
  overIndex.value = null
}

async function submit() {
  if (!items.value.length || submitting.value) return
  submitting.value = true
  try {
    const files: File[] = []
    for (let i = 0; i < items.value.length; i++) {
      progress.value = `正在处理图片 ${i + 1}/${items.value.length}`
      try {
        files.push(await compressImage(items.value[i].file, UPLOAD_DEFAULTS.maxEdge, UPLOAD_DEFAULTS.quality))
      } catch (e) {
        ElMessage.error(`第 ${i + 1} 张（${items.value[i].file.name}）：${(e as Error).message}`)
        return
      }
    }
    progress.value = '正在上传…'
    const fd = new FormData()
    fd.append('subject_code', form.subject_code)
    if (form.title.trim()) fd.append('title', form.title.trim())
    files.forEach((f) => fd.append('images', f))          // 按排序后的顺序追加，后端按传入顺序编页码
    const r = await examGradingApi.create(fd)
    router.replace(`/exam-grading/papers/${r.paper_id}/check`)
  } catch {
    /* 错误提示（功能关闭 / 图片不合规 / 今日份数用完等）已由请求拦截器统一弹出 */
  } finally {
    submitting.value = false
    progress.value = ''
  }
}

onBeforeUnmount(() => items.value.forEach((i) => URL.revokeObjectURL(i.url)))
</script>

<style scoped>
/* 纵向堆叠的页面：page-root 是固定高度的 flex 容器，内容多了在它内部滚动（同错题录入） */
.entry { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(300px, 1fr); gap: 10px; align-items: stretch; }
.entry__form { display: flex; flex-direction: column; min-height: 0; overflow-y: auto; }
.entry__row { display: flex; gap: 18px; flex-wrap: wrap; align-items: flex-start; }
.entry__subject { flex: 1; min-width: 240px; }
.entry__source { flex: 1; min-width: 200px; }
.entry__pics { display: flex; flex-direction: column; flex: 1 1 0; min-height: 220px; margin-top: 14px; }
.entry__pics > label { flex-shrink: 0; }
.entry__file { display: none; }
.entry__foot { display: flex; align-items: center; gap: 10px; flex-shrink: 0; margin-top: 18px; }
.entry__foot .wb-callout { flex: 1; min-width: 0; height: 30px; padding: 0 12px; align-items: center; line-height: 1; }
.entry__foot .wb-callout > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.entry__foot .el-button { flex-shrink: 0; }
.entry__progress { flex-shrink: 0; font-size: 12.5px; }

/* 图片区：虚线框撑满剩余高度，空时是大的上传提示，有图时是缩略图网格 */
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
.thumb { position: relative; aspect-ratio: 3 / 4; border-radius: 4px; overflow: hidden; border: 1px solid var(--border); background: var(--bg-surface); cursor: grab; }
.thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.thumb.is-drag { opacity: 0.4; }
.thumb.is-over { outline: 2px dashed var(--indigo); outline-offset: -2px; }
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

/* 右：我的试卷 */
.recent { margin-top: 6px; }
.recent__none { padding: 18px 0 6px; text-align: center; font-size: 13px; }
.recent__row { display: flex; align-items: center; gap: 10px; min-height: 40px; border-top: 1px solid var(--border); cursor: pointer; }
.recent__row:first-child { border-top: 0; }
.recent__row:hover { background: color-mix(in srgb, var(--indigo) 5%, transparent); }
.recent__subject { flex-shrink: 0; font-size: 12.5px; color: var(--text-2); }
.recent__stem { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-1); }
.recent__acc { flex-shrink: 0; font-size: 13px; font-weight: 700; color: var(--text-1); }
.recent__fail { max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; color: var(--red); }
.recent__more { margin-top: 8px; text-align: center; }

@media (max-width: 1100px) { .entry { grid-template-columns: 1fr; flex: 1 0 auto; } .entry__form { overflow: visible; } }
</style>
