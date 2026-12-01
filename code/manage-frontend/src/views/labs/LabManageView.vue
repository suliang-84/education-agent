<template>
  <div class="page-root wb-stack">
    <!-- 概览：标题 / 关键数字 / 操作，下面是「状态分布」分段条（同实验室、我的错题本） -->
    <div class="surface wb-pad ov">
      <div class="ov__top">
        <div class="ov__who">
          <h1 class="ov__h1">实验管理</h1>
          <p class="ov__p">新增、编辑实验，审核后启用给学生；停用不删除，学生端立即看不到。</p>
        </div>
        <div class="ov__stats">
          <div class="ov__stat" style="--c: var(--indigo)"><b class="wb-mono">{{ stats?.total ?? 0 }}</b><span>个实验</span></div>
          <div class="ov__stat" style="--c: var(--green)"><b class="wb-mono">{{ stats?.by_status.published ?? 0 }}</b><span>已启用</span></div>
          <button type="button" class="ov__stat ov__stat--link" style="--c: var(--amber)" @click="status = 'in_review'; load()"><b class="wb-mono">{{ stats?.by_status.in_review ?? 0 }}</b><span>待审核 ›</span></button>
          <div class="ov__stat" style="--c: var(--purple)"><b class="wb-mono">{{ stats?.by_status.approved ?? 0 }}</b><span>待启用</span></div>
        </div>
        <div class="ov__actions">
          <el-button v-if="auth.isSuperAdmin" type="primary" @click="openCreate"><SvgIcon name="add" :size="13" style="margin-right: 4px" />新增实验</el-button>
        </div>
      </div>
      <div class="ov__road">
        <div class="ov__bar" role="img" aria-label="各状态实验数量">
          <i v-for="g in roadSegments" :key="g.key" :style="{ flexGrow: g.count, background: g.color, minWidth: g.count ? '6px' : '0' }" :title="`${g.label} ${g.count} 个`" />
        </div>
        <div class="ov__legend">
          <span class="ov__legend-t"><SvgIcon name="wb_steps" :size="13" />状态分布</span>
          <span v-for="g in roadSegments" :key="g.key" class="ov__lg" :class="{ 'is-zero': !g.count }"><i :style="{ background: g.color }" />{{ g.label }}<b class="wb-mono">{{ g.count }}</b></span>
        </div>
      </div>
    </div>

    <!-- 筛选 -->
    <div class="filters">
      <WbSeg v-model="status" :options="[{ label: '全部状态', value: '' }, ...(Object.keys(LAB_STATUS) as LabStatus[]).map((k) => ({ label: LAB_STATUS[k].text, value: k }))]" @update:model-value="load" />
      <WbSeg v-model="subject" :options="[{ label: '全部学科', value: '' }, ...Object.entries(SUBJECT_LABEL).map(([value, label]) => ({ label, value }))]" @update:model-value="load" />
      <el-input v-model="keyword" clearable placeholder="搜索实验名称或标识" class="wb-sp" style="width: 200px" @keyup.enter="load" @clear="load" />
    </div>

    <!-- 实验卡片 -->
    <div v-loading="loading" class="cards">
      <el-empty v-if="!loading && !items.length" description="没有找到实验" class="surface" />
      <article v-for="it in items" :id="`lab-card-${it.id}`" :key="it.id" class="surface lab" :class="{ 'is-new': flash === it.id }" :style="{ '--c': SUBJECT_META[it.subject].color }" @click="view(it.id)">
        <span class="wb-stripe" />
        <div class="lab__top">
          <WbTag :color="LAB_STATUS[it.status].color" dot>{{ LAB_STATUS[it.status].text }}</WbTag>
          <WbTag :color="SUBJECT_META[it.subject].color">{{ SUBJECT_LABEL[it.subject] }}</WbTag>
          <WbTag v-if="it.grade">{{ it.grade }}</WbTag>
          <span class="lab__n wb-sp">{{ it.lessons }} 个课时</span>
        </div>
        <h3 class="lab__name">{{ it.name }}<small class="wb-mono">{{ it.code }}</small></h3>
        <p class="lab__desc">{{ it.summary || it.explain }}</p>
        <div class="lab__kps"><WbTag v-for="k in it.kps.slice(0, 3)" :key="k" color="var(--indigo)">{{ k }}</WbTag></div>

        <!-- 版本状态：当前版本的自检 / 审核，以及学生看到的是哪个版本 -->
        <div class="lab__ver">
          <template v-if="it.current_version">
            <span class="wb-mono">v{{ it.current_version.no }}</span>
            <i :style="{ color: CHECK_COLOR[it.current_version.check_status] }">{{ CHECK_TEXT[it.current_version.check_status] }}</i>
            <i :style="{ color: REVIEW_COLOR[it.current_version.review_status] }">{{ REVIEW_TEXT[it.current_version.review_status] }}</i>
          </template>
          <span v-if="it.published_version_no" class="lab__vis">学生看到 v{{ it.published_version_no }}</span>
        </div>

        <div class="lab__foot" @click.stop>
          <!-- 下一步主操作：按当前状态变化（提交审核 / 审核 / 启用 / 停用 …），能就地完成的不跳页 -->
          <el-button v-if="auth.isSuperAdmin" size="small" :type="nextOf(it).tone === 'primary' ? 'primary' : nextOf(it).tone === 'warn' ? 'warning' : 'default'" :loading="busy === it.id" :title="nextOf(it).tip" @click="runNext(it)">{{ nextOf(it).label }}</el-button>
          <button type="button" class="lab__act" @click="view(it.id)">查看</button>
          <template v-if="auth.isSuperAdmin">
            <button type="button" class="lab__act" @click="openEdit(it.id)">编辑</button>
            <button v-if="nextOf(it).key !== 'ai'" type="button" class="lab__act lab__act--ai" @click="router.push(`/labs/manage/${it.id}/ai`)">AI 创建</button>
            <button v-if="it.status !== 'published'" type="button" class="lab__act lab__act--danger wb-sp" :disabled="busy === it.id" @click="remove(it)">删除</button>
          </template>
        </div>
      </article>
    </div>

    <LabFormDrawer v-model="formOpen" :lab-id="editId" @saved="onSaved" />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import LabFormDrawer from '@/components/labs/LabFormDrawer.vue'
import { nextStep } from '@/components/labs/labFlow'
import { labManageApi, type LabItem, type LabStats, type LabStatus } from '@/api/labManage'
import { useAuthStore } from '@/stores/auth'
import { SUBJECT_LABEL, SUBJECT_META } from '@/components/labs/registry'
import { CHECK_COLOR, CHECK_TEXT, LAB_STATUS, REVIEW_COLOR, REVIEW_TEXT } from '@/components/labs/labStatus'
import '@/views/wrong-book/wrongBook.css'

const router = useRouter()
const auth = useAuthStore()
const items = ref<LabItem[]>([])
const stats = ref<LabStats>()
const loading = ref(true)
const busy = ref<number | null>(null)
const status = ref('')
const subject = ref('')
const keyword = ref('')
const formOpen = ref(false)
const editId = ref<number | null>(null)

const roadSegments = computed(() => (Object.keys(LAB_STATUS) as LabStatus[]).map((k) => ({ key: k, label: LAB_STATUS[k].text, color: LAB_STATUS[k].color, count: stats.value?.by_status[k] ?? 0 })))

async function load() {
  loading.value = true
  try {
    const [list, st] = await Promise.all([labManageApi.list({ status: status.value || undefined, subject: subject.value || undefined, keyword: keyword.value.trim() || undefined }), labManageApi.stats()])
    items.value = list.items; stats.value = st
  } catch { /* 请求拦截器已提示 */ } finally { loading.value = false }
}
onMounted(load)

const view = (id: number, review = false) => router.push({ path: `/labs/manage/${id}`, query: review ? { review: '1' } : {} })
function openCreate() { editId.value = null; formOpen.value = true }
function openEdit(id: number) { editId.value = id; formOpen.value = true }
const flash = ref<number | null>(null)
/** 保存后：留在列表，新建的卡片滚动到可见并高亮，它的主操作按钮就是「下一步」；只有选了「创建并 AI 生成」才跳到 AI 页 */
async function onSaved(id: number | null, goAi?: boolean) {
  const isNew = !editId.value
  formOpen.value = false
  if (id && goAi) { router.push(`/labs/manage/${id}/ai`); return }
  await load()
  if (id && isNew) {
    flash.value = id
    await nextTick()
    document.getElementById(`lab-card-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    setTimeout(() => { if (flash.value === id) flash.value = null }, 2600)
  }
}

const nextOf = (it: LabItem) => nextStep(it)
async function runNext(it: LabItem) {
  const s = nextStep(it), cv = it.current_version
  switch (s.key) {
    case 'ai': router.push(`/labs/manage/${it.id}/ai`); break
    case 'review': view(it.id, true); break              // 审核要一边看预览一边逐项确认，所以进详情页，审核抽屉自动打开
    case 'submit': if (cv) { busy.value = it.id; try { await labManageApi.submit(it.id, cv.id); ElMessage.success('已提交审核'); await load() } catch { /* 已提示 */ } finally { busy.value = null } } break
    case 'publish': await enable(it); break
    case 'offline': await disable(it); break
  }
}

async function enable(it: LabItem) {
  busy.value = it.id
  try { await labManageApi.publish(it.id); ElMessage.success(`「${it.name}」已启用，学生端可见`); await load() } catch { /* 已提示 */ } finally { busy.value = null }
}
async function disable(it: LabItem) {
  try { await ElMessageBox.confirm(`停用后学生端立即看不到「${it.name}」，数据不会删除，可以随时重新启用。`, '停用实验', { type: 'warning', confirmButtonText: '停用' }) } catch { return }
  busy.value = it.id
  try { await labManageApi.offline(it.id); ElMessage.success('已停用'); await load() } catch { /* 已提示 */ } finally { busy.value = null }
}
async function remove(it: LabItem) {
  try { await ElMessageBox.confirm(`确定删除「${it.name}」吗？删除后无法恢复。`, '删除实验', { type: 'warning', confirmButtonText: '删除', confirmButtonClass: 'el-button--danger' }) } catch { return }
  busy.value = it.id
  try { await labManageApi.remove(it.id); ElMessage.success('已删除'); await load() } catch { /* 已提示 */ } finally { busy.value = null }
}
</script>

<style scoped>
.ov__top { display: flex; align-items: center; gap: 20px; flex-wrap: wrap; }
.ov__who { flex: 1 1 220px; min-width: 0; }
.ov__h1 { margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-1); }
.ov__p { margin: 3px 0 0; font-size: 12.5px; color: var(--text-2); }
.ov__stats { display: flex; align-items: center; }
.ov__stat { display: flex; align-items: baseline; gap: 6px; padding: 0 18px; border: 0; border-left: 1px solid var(--border-hover); background: transparent; font: inherit; }
.ov__stat:first-child { border-left: 0; padding-left: 0; }
.ov__stat b { font-size: 22px; line-height: 1.1; font-weight: 700; color: var(--c); }
.ov__stat span { font-size: 12px; color: var(--text-2); white-space: nowrap; }
.ov__stat--link { cursor: pointer; }
.ov__stat--link:hover span { color: var(--text-1); }
.ov__actions { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.ov__road { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border); }
.ov__bar { display: flex; gap: 2px; height: 8px; border-radius: 4px; overflow: hidden; background: color-mix(in srgb, var(--text-3) 22%, transparent); }
.ov__bar i { display: block; flex-basis: 0; height: 100%; transition: flex-grow 0.6s ease; }
.ov__legend { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; margin-top: 8px; font-size: 12px; color: var(--text-2); }
.ov__legend-t { display: inline-flex; align-items: center; gap: 5px; margin-right: 4px; font-weight: 600; color: var(--text-1); }
.ov__legend-t :deep(.svg-icon) { color: var(--indigo); }
.ov__lg { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.ov__lg i { width: 7px; height: 7px; border-radius: 50%; }
.ov__lg b { font-weight: 600; color: var(--text-1); }
.ov__lg.is-zero { opacity: 0.45; }
@media (max-width: 900px) { .ov__stats, .ov__actions { width: 100%; } }

.filters { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; flex-shrink: 0; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); grid-auto-rows: 1fr; align-content: start; gap: 10px; min-height: 120px; }
.cards > .el-empty { grid-column: 1 / -1; }
.lab { position: relative; display: flex; flex-direction: column; padding: 14px 15px 12px 18px; cursor: pointer; overflow: hidden; transition: border-color 0.15s; }
.lab.is-new { animation: labFlash 2.6s ease; }
@keyframes labFlash { 0%, 55% { box-shadow: 0 0 0 2px var(--c); } 100% { box-shadow: 0 0 0 0 transparent; } }
.lab:hover { border-color: color-mix(in srgb, var(--c) 40%, var(--border-hover)) !important; }
.lab__top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.lab__n { font-size: 12px; color: var(--text-3); }
.lab__name { display: flex; align-items: baseline; gap: 8px; margin: 10px 0 0; font-size: 16px; font-weight: 700; letter-spacing: -0.01em; color: var(--text-1); }
.lab__name small { font-size: 11.5px; font-weight: 400; color: var(--text-3); }
.lab__desc { margin: 6px 0 10px; font-size: 13px; line-height: 1.7; color: var(--text-2); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; word-break: break-word; }
.lab__kps { display: flex; gap: 6px; flex-wrap: wrap; }
.lab__ver { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; margin-top: auto; padding-top: 12px; font-size: 12px; color: var(--text-3); }
.lab__ver > .wb-mono { font-weight: 700; color: var(--text-1); }
.lab__ver i { font-style: normal; }
.lab__vis { margin-left: auto; color: var(--green); }
.lab__foot { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--border); }
.lab__act { padding: 2px 8px; border: 0; border-radius: 4px; background: transparent; font: inherit; font-size: 12.5px; color: var(--text-2); cursor: pointer; }
.lab__foot .el-button { margin-right: 6px; }
.lab__act:hover:not(:disabled) { color: var(--indigo); background: color-mix(in srgb, var(--indigo) 8%, transparent); }
.lab__act:disabled { opacity: 0.5; cursor: not-allowed; }
.lab__act--ai { color: var(--indigo); }
.lab__act--ok { color: var(--green); }
.lab__act--hot { color: var(--amber); font-weight: 600; }
.lab__act--danger:hover:not(:disabled) { color: var(--red); background: color-mix(in srgb, var(--red) 8%, transparent); }
</style>
