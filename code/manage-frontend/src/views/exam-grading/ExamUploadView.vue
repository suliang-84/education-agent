<template>
  <div class="page-root">
    <div class="up">
      <div class="surface wb-pad up__card">
        <div class="wb-row wb-wrap">
          <WbTitle icon="upload" page>上传试卷</WbTitle>
          <el-button class="wb-sp" text @click="router.push('/exam-grading/papers')">我的试卷</el-button>
        </div>
        <div class="wb-page-sub">拍下做完的整份试卷，AI 会识别题目、判对错，并给出参考答案和解析</div>

        <div class="up__row">
          <div class="wb-field up__subject"><label>学科</label>
            <WbSeg v-model="form.subject_code" :options="SUBJECTS.map((s) => ({ label: s.name, value: s.code }))" fill />
          </div>
          <div class="wb-field up__title"><label>试卷名称（选填）</label>
            <el-input v-model="form.title" maxlength="100" clearable :disabled="submitting" placeholder="不填则自动命名，如：数学 12-01 试卷" />
          </div>
        </div>

        <div class="wb-field up__pics">
          <label>试卷图片 <span class="wb-mono up__count">{{ items.length }} / {{ UPLOAD_DEFAULTS.maxPages }}</span><span class="wb-muted">　按页序排列，可拖动调整顺序</span></label>

          <div class="up__grid">
            <div v-for="(it, i) in items" :key="it.uid" class="up__thumb" :class="{ 'is-over': overIndex === i && dragFrom !== i, 'is-drag': dragFrom === i }"
                 :draggable="!submitting" @dragstart="onDragStart(i, $event)" @dragover.prevent="overIndex = i" @dragleave="overIndex = null"
                 @drop.prevent.stop="onDropOn(i)" @dragend="resetDrag">
              <img :src="it.url" :alt="`第 ${i + 1} 页`" draggable="false" @click="preview = i" />
              <span class="up__no wb-mono">{{ i + 1 }}</span>
              <button v-if="!submitting" type="button" class="up__del" :aria-label="`删除第 ${i + 1} 页`" @click.stop="remove(i)">
                <SvgIcon name="delete" :size="13" />
              </button>
            </div>

            <button v-if="items.length < UPLOAD_DEFAULTS.maxPages" type="button" class="up__add" :class="{ 'is-over': fileOver }" :disabled="submitting"
                    @click="pick?.click()" @dragover.prevent="fileOver = true" @dragleave="fileOver = false" @drop.prevent="onDropFiles">
              <SvgIcon name="upload" :size="22" class="up__add-icon" />
              <span class="up__add-t">拖入或 <em>点击上传</em></span>
              <span class="up__add-s">支持 JPG / PNG / HEIC，可一次选多张</span>
            </button>
          </div>
          <input ref="pick" type="file" multiple accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif" class="up__file" @change="onPick" />
        </div>

        <div class="up__foot">
          <div class="wb-callout" style="--c: var(--indigo)">
            <b>拍摄提示</b><span>按页序拍，尽量平整、光线均匀；不要拍到姓名、学校等个人信息。图片会先在本机压缩再上传。</span>
          </div>
          <span v-if="progress" class="wb-muted up__progress"><span class="wb-spin" /> {{ progress }}</span>
          <el-button type="primary" :loading="submitting" :disabled="!items.length" @click="submit">
            <SvgIcon name="wb_send" :size="14" style="margin-right: 6px" />开始识别
          </el-button>
        </div>
      </div>
    </div>

    <el-image-viewer v-if="preview !== null" :url-list="items.map((i) => i.url)" :initial-index="preview" teleported @close="preview = null" />
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import WbTitle from '@/components/wrong-book/WbTitle.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import { examGradingApi } from '@/api/examGrading'
import { compressImage } from '@/utils/compressImage'
import { SUBJECTS } from '@/views/wrong-book/constants'
import { UPLOAD_DEFAULTS } from './constants'
import { moveItem, pickImages } from './examLogic'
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
  addFiles(Array.from(e.dataTransfer?.files ?? []))
}

function remove(i: number) {
  URL.revokeObjectURL(items.value[i].url)
  items.value.splice(i, 1)
}

// ── 拖动排序（缩略图之间）；从外部拖入文件走 onDropFiles ──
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
.up { max-width: 920px; }
.up__card { display: flex; flex-direction: column; }
.up__row { display: flex; gap: 18px; flex-wrap: wrap; align-items: flex-start; margin-top: 16px; }
.up__subject { flex: 1; min-width: 240px; }
.up__title { flex: 2; min-width: 260px; }
.up__pics { margin-top: 16px; }
.up__count { color: var(--text-1); }
.up__file { display: none; }

.up__grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(132px, 1fr)); gap: 10px; }
.up__thumb { position: relative; aspect-ratio: 3 / 4; border-radius: 4px; overflow: hidden; border: 1px solid var(--border); background: var(--bg-muted, transparent); cursor: grab; }
.up__thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.up__thumb.is-drag { opacity: 0.4; }
.up__thumb.is-over { outline: 2px dashed var(--indigo); outline-offset: -2px; }
.up__no { position: absolute; left: 6px; top: 6px; min-width: 20px; height: 20px; padding: 0 5px; display: inline-flex; align-items: center; justify-content: center;
  border-radius: 10px; font-size: 12px; font-weight: 600; color: #fff; background: rgba(0, 0, 0, 0.55); }
.up__del { position: absolute; right: 6px; top: 6px; width: 22px; height: 22px; display: inline-flex; align-items: center; justify-content: center; padding: 0;
  border: 0; border-radius: 4px; cursor: pointer; color: #fff; background: rgba(0, 0, 0, 0.55); }
.up__del:hover { background: var(--red); }

.up__add { aspect-ratio: 3 / 4; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; padding: 8px; font: inherit; cursor: pointer;
  border-radius: 4px; border: 1px dashed var(--indigo-border); background: var(--indigo-dim); color: var(--text-1); }
.up__add:hover:not(:disabled), .up__add.is-over { border-color: var(--indigo); background: color-mix(in srgb, var(--indigo) 16%, transparent); }
.up__add:disabled { cursor: not-allowed; opacity: 0.6; }
.up__add-icon { color: var(--indigo); margin-bottom: 4px; }
.up__add-t { font-size: 13px; font-weight: 600; }
.up__add-t em { font-style: normal; color: var(--indigo); }
.up__add-s { font-size: 11.5px; line-height: 1.4; color: var(--text-3); text-align: center; }

.up__foot { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-top: 18px; }
.up__foot .wb-callout { flex: 1; min-width: 260px; }
.up__progress { font-size: 12.5px; }
.up__foot .el-button { flex-shrink: 0; }
</style>
