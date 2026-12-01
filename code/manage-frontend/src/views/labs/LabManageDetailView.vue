<template>
  <div class="page-root wb-stack">
    <template v-if="lab">
      <!-- 顶部操作栏（同「新增测试题」页）：返回在左，流程操作和编辑 / 删除靠右 -->
      <div class="lab-topbar">
        <el-button @click="router.push('/labs/manage')">← 返回</el-button>
        <div style="flex: 1" />
        <!-- 状态感知：这里永远只显示「当前状态下的下一步」，就地完成，不用跳页 -->
        <LabFlowBar ref="flowBar" :lab="lab" @changed="reload(true)" @ai="router.push(`/labs/manage/${id}/ai`)" />
        <template v-if="auth.isSuperAdmin">
          <el-button @click="formOpen = true"><template #icon><SvgIcon name="edit" :size="13" /></template>编辑</el-button>
          <el-button @click="router.push(`/labs/manage/${id}/ai`)"><template #icon><SvgIcon name="sparkle" :size="13" /></template>AI 创建</el-button>
          <el-button v-if="lab.status !== 'published'" type="danger" plain :loading="busy" @click="remove">删除</el-button>
        </template>
      </div>

      <!-- 实验信息 + 版本：版本收进右上角的下拉面板，平时只占一个小标签的位置 -->
      <div class="surface wb-pad hd" :style="{ '--c': SUBJECT_META[lab.subject].color }">
        <span class="wb-stripe" />
        <div class="hd__main">
          <h1 class="hd__h1">{{ lab.name }}<small class="wb-mono">{{ lab.code }}</small></h1>
          <div class="hd__tags">
            <WbTag :color="LAB_STATUS[lab.status].color" dot>{{ LAB_STATUS[lab.status].text }}</WbTag>
            <WbTag :color="SUBJECT_META[lab.subject].color">{{ SUBJECT_LABEL[lab.subject] }}</WbTag>
            <WbTag v-if="lab.grade">{{ lab.grade }}</WbTag>
            <WbTag v-for="k in lab.kps" :key="k" color="var(--indigo)">{{ k }}</WbTag>
          </div>
          <p v-if="lab.summary" class="hd__sum">{{ lab.summary }}</p>
        </div>
        <el-popover v-if="lab.versions.length" placement="bottom-end" :width="580" trigger="click" popper-class="vs-pop" :show-arrow="false">
          <template #reference>
            <button type="button" class="vchip" title="查看和切换版本">
              <span class="vchip__top"><SvgIcon name="wb_steps" :size="13" />预览版本 <b class="wb-mono">v{{ selRow?.version_no ?? '-' }}</b><i class="vchip__caret">▾</i></span>
              <span class="vchip__tags">
                <WbTag v-if="selRow" :color="CHECK_COLOR[selRow.check_status]">{{ CHECK_TEXT[selRow.check_status] }}</WbTag>
                <WbTag v-if="selRow" :color="REVIEW_COLOR[selRow.review_status]" dot>{{ REVIEW_TEXT[selRow.review_status] }}</WbTag>
              </span>
              <span class="vchip__vis" :class="{ on: !!lab.published_version_no && lab.status === 'published' }">学生看到：{{ lab.published_version_no && lab.status === 'published' ? `v${lab.published_version_no}` : '暂无（未启用）' }}</span>
            </button>
          </template>
          <div class="vs__title">版本记录<small>共 {{ lab.versions.length }} 个，点版本号切换预览</small></div>
        <div class="vs__rows">
          <div v-for="v in lab.versions" :key="v.id" class="vs__row" :class="{ 'is-sel': v.id === selId }">
            <button type="button" class="vs__no wb-mono" :title="'预览这个版本'" @click="select(v.id)">v{{ v.version_no }}</button>
            <div class="vs__main">
              <div class="vs__st">
                <WbTag :color="CHECK_COLOR[v.check_status]">{{ CHECK_TEXT[v.check_status] }}</WbTag>
                <WbTag :color="REVIEW_COLOR[v.review_status]" dot>{{ REVIEW_TEXT[v.review_status] }}</WbTag>
                <WbTag v-if="v.id === lab.published_version_id && lab.status === 'published'" color="var(--green)">学生可见</WbTag>
                <WbTag v-if="v.id === lab.current_version_id" color="var(--indigo)">最新</WbTag>
              </div>
              <div class="vs__note">{{ v.review_status === 'rejected' && v.review_note ? `驳回原因：${v.review_note}` : v.change_note || '—' }}</div>
              <div class="vs__by wb-muted">{{ v.creator || '系统' }} · {{ dayjs(v.created_at).format('MM-DD HH:mm') }}<template v-if="v.reviewer && v.reviewed_at"> · {{ v.reviewer }} {{ REVIEW_TEXT[v.review_status] }}于 {{ dayjs(v.reviewed_at).format('MM-DD HH:mm') }}</template></div>
            </div>
            <div class="vs__act">
              <button type="button" class="vs__btn" @click="select(v.id)">预览</button>
              <template v-if="auth.isSuperAdmin">
                <button v-if="v.check_status === 'pass' && (v.review_status === 'none' || v.review_status === 'rejected')" type="button" class="vs__btn" @click="submit(v)">提交审核</button>
                <button v-if="v.review_status === 'pending'" type="button" class="vs__btn vs__btn--hot" @click="openReview(v)">审核</button>
                <button v-if="v.review_status === 'approved' && !(lab.status === 'published' && v.id === lab.published_version_id)" type="button" class="vs__btn vs__btn--ok" @click="enable(v.id)">{{ lab.status === 'published' ? '切换为学生可见' : '启用' }}</button>
              </template>
            </div>
          </div>
        </div>
        </el-popover>
      </div>

      <div v-if="selRow && selRow.id !== lab.published_version_id" class="vs__notice"><SvgIcon name="wb_steps" :size="13" />正在预览 <b class="wb-mono">v{{ selRow.version_no }}</b>，学生{{ lab.status === 'published' && lab.published_version_no ? `看到的是 v${lab.published_version_no}` : '现在还看不到这个实验' }}。</div>
      <div v-if="selVersion && selVersion.check_report && !selVersion.check_report.ok" class="vs__issues">
        <b>v{{ selVersion.version_no }} 自检问题：</b>
        <span v-for="(i, k) in selVersion.check_report.issues.slice(0, 4)" :key="k"><code>{{ i.path || '整体' }}</code>{{ i.message }}</span>
      </div>

      <!-- 预览：与学生端同一个播放器 -->
      <div v-loading="loadingSpec" class="prev">
        <LabPlayer v-if="selVersion" :key="selVersion.id" :spec="selVersion.spec" />
        <div v-else-if="!loadingSpec && !lab.versions.length" class="surface empty">
          <SvgIcon name="sparkle" :size="24" />
          <p>这个实验还没有内容。</p>
          <el-button v-if="auth.isSuperAdmin" type="primary" @click="router.push(`/labs/manage/${id}/ai`)">用 AI 创建</el-button>
        </div>
      </div>
    </template>
    <el-empty v-else-if="!loading" description="实验不存在或已删除" class="surface" />

    <LabFormDrawer v-model="formOpen" :lab-id="lab?.id ?? null" @saved="onSaved" />
    <LabReviewDrawer v-if="lab" v-model="reviewOpen" :lab-id="lab.id" :version="reviewing" @done="reload" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import LabPlayer from '@/components/labs/LabPlayer.vue'
import LabFormDrawer from '@/components/labs/LabFormDrawer.vue'
import LabReviewDrawer from '@/components/labs/LabReviewDrawer.vue'
import LabFlowBar from '@/components/labs/LabFlowBar.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import { labManageApi, type LabDetail, type LabVersionFull, type LabVersionRow } from '@/api/labManage'
import { useAuthStore } from '@/stores/auth'
import { SUBJECT_LABEL, SUBJECT_META } from '@/components/labs/registry'
import { CHECK_COLOR, CHECK_TEXT, LAB_STATUS, REVIEW_COLOR, REVIEW_TEXT } from '@/components/labs/labStatus'
import '@/views/wrong-book/wrongBook.css'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const id = Number(route.params.id)
const lab = ref<LabDetail | null>(null)
const loading = ref(true)
const busy = ref(false)
const selId = ref<number | null>(null)
const selVersion = ref<LabVersionFull | null>(null)
const loadingSpec = ref(false)
const formOpen = ref(false)
const reviewOpen = ref(false)
const reviewing = ref<LabVersionRow | null>(null)
const selRow = computed(() => lab.value?.versions.find((v) => v.id === selId.value) ?? null)
const flowBar = ref<InstanceType<typeof LabFlowBar>>()

async function reload(keepSelection = false) {
  try {
    lab.value = await labManageApi.detail(id)
    // 默认预览学生看到的版本；没有就预览最新版本
    const want = keepSelection && selId.value ? selId.value : (lab.value.status === 'published' ? lab.value.published_version_id : null) ?? lab.value.current_version_id
    if (want) await select(want)
  } catch { lab.value = null } finally { loading.value = false }
}
async function select(vid: number) {
  selId.value = vid; loadingSpec.value = true
  try { selVersion.value = await labManageApi.version(id, vid) } catch { /* 已提示 */ } finally { loadingSpec.value = false }
}
onMounted(async () => {
  await reload()
  if (route.query.review === '1' && auth.isSuperAdmin) {
    const p = lab.value?.versions.find((v) => v.review_status === 'pending')
    if (p) openReview(p)
  }
})

function openReview(v: LabVersionRow) { reviewing.value = v; reviewOpen.value = true; select(v.id) }
const onSaved = () => { formOpen.value = false; reload(true) }

async function act(fn: () => Promise<unknown>, ok: string) {
  busy.value = true
  try { await fn(); ElMessage.success(ok); await reload(true) } catch { /* 请求拦截器已提示 */ } finally { busy.value = false }
}
const submit = (v: LabVersionRow) => act(() => labManageApi.submit(id, v.id), '已提交审核')
const enable = (vid?: number) => act(() => labManageApi.publish(id, vid), '已启用，学生端可见')
async function remove() {
  try { await ElMessageBox.confirm(`确定删除「${lab.value?.name}」吗？删除后无法恢复。`, '删除实验', { type: 'warning', confirmButtonText: '删除', confirmButtonClass: 'el-button--danger' }) } catch { return }
  busy.value = true
  try { await labManageApi.remove(id); ElMessage.success('已删除'); router.replace('/labs/manage') } catch { /* 已提示 */ } finally { busy.value = false }
}
</script>

<style scoped>
.hd { position: relative; display: flex; align-items: flex-start; gap: 18px; flex-wrap: wrap; padding-left: 18px; overflow: hidden; }
.hd__main { flex: 1 1 320px; min-width: 0; }
.hd__h1 { display: flex; align-items: baseline; gap: 8px; margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-1); }
.hd__h1 small { font-size: 11.5px; font-weight: 400; color: var(--text-3); }
.hd__tags { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.hd__sum { margin: 8px 0 0; font-size: 13px; color: var(--text-2); }

.vchip { flex: none; display: flex; flex-direction: column; align-items: flex-start; gap: 6px; min-width: 210px; padding: 8px 12px; border: 1px solid var(--border-hover, var(--border)); border-radius: 6px; background: color-mix(in srgb, var(--indigo) 4%, transparent); font: inherit; text-align: left; cursor: pointer; transition: border-color 0.15s, background 0.15s; }
.vchip:hover { border-color: color-mix(in srgb, var(--indigo) 50%, transparent); background: color-mix(in srgb, var(--indigo) 8%, transparent); }
.vchip__top { display: flex; align-items: center; gap: 6px; width: 100%; font-size: 12.5px; color: var(--text-2); }
.vchip__top :deep(.svg-icon) { color: var(--indigo); }
.vchip__top b { font-size: 14px; color: var(--text-1); }
.vchip__caret { margin-left: auto; font-style: normal; font-size: 11px; color: var(--text-3); }
.vchip__tags { display: flex; gap: 6px; flex-wrap: wrap; }
.vchip__vis { font-size: 12px; color: var(--text-3); }
.vchip__vis.on { color: var(--green); }
.vs__title { display: flex; align-items: baseline; gap: 10px; padding: 2px 6px 10px; font-size: 13px; font-weight: 700; color: var(--text-1); }
.vs__title small { font-size: 12px; font-weight: 400; color: var(--text-3); }
.vs__notice { display: flex; align-items: center; gap: 6px; padding: 8px 12px; border-left: 3px solid var(--amber); border-radius: 4px; font-size: 12.5px; color: var(--text-1); background: color-mix(in srgb, var(--amber) 10%, transparent); }
.vs__notice :deep(.svg-icon) { color: var(--amber); }
.vs__rows { display: flex; flex-direction: column; }
.vs__row { display: flex; align-items: flex-start; gap: 12px; padding: 10px 6px; border-top: 1px solid var(--border); border-radius: 4px; }
.vs__row:first-child { border-top: 0; }
.vs__row.is-sel { background: color-mix(in srgb, var(--indigo) 6%, transparent); }
.vs__no { flex-shrink: 0; min-width: 40px; height: 26px; padding: 0 8px; border: 1px solid var(--border-strong, var(--border)); border-radius: 4px; background: transparent; font-size: 13px; font-weight: 700; color: var(--text-1); cursor: pointer; }
.vs__row.is-sel .vs__no { color: #fff; border-color: transparent; background: linear-gradient(135deg, #7aa2ff, #5e8df9); }
.vs__main { flex: 1; min-width: 0; }
.vs__st { display: flex; flex-wrap: wrap; gap: 6px; }
.vs__note { margin-top: 5px; font-size: 13px; line-height: 1.6; color: var(--text-1); word-break: break-word; }
.vs__by { margin-top: 2px; font-size: 12px; }
.vs__act { display: flex; gap: 2px; flex-shrink: 0; }
.vs__btn { padding: 2px 8px; border: 0; border-radius: 4px; background: transparent; font: inherit; font-size: 12.5px; color: var(--text-2); cursor: pointer; }
.vs__btn:hover { color: var(--indigo); background: color-mix(in srgb, var(--indigo) 8%, transparent); }
.vs__btn--hot { color: var(--amber); font-weight: 600; }
.vs__btn--ok { color: var(--green); }
.vs__issues { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 8px; padding: 8px 12px; border-left: 3px solid var(--red); border-radius: 4px; font-size: 12.5px; line-height: 1.6; color: var(--text-1); background: color-mix(in srgb, var(--red) 8%, transparent); }
.vs__issues code { margin-right: 6px; padding: 1px 6px; border-radius: 4px; font-size: 11.5px; color: var(--red); background: color-mix(in srgb, var(--red) 10%, transparent); }
.prev { min-height: 120px; }
.empty { display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 48px 20px; color: var(--text-3); }
.empty > :deep(.svg-icon) { color: var(--indigo); }
.empty p { margin: 0 0 6px; font-size: 13px; }
:global(.vs-pop) { padding: 12px !important; background: var(--bg-surface, var(--bg-card)) !important; }
</style>
