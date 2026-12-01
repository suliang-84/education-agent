<template>
  <div class="page-root wb-stack">
    <div class="wb-row wb-wrap" style="flex-shrink: 0">
      <div>
        <WbTitle icon="wb_doc" page>我的试卷</WbTitle>
        <div class="wb-page-sub">上传做完的试卷，AI 帮你批改、讲解；错题可以加入错题本</div>
      </div>
      <el-button class="wb-sp" type="primary" @click="router.push('/exam-grading/upload')">
        <SvgIcon name="upload" :size="14" style="margin-right: 6px" />上传试卷
      </el-button>
    </div>

    <div class="surface surface--table table-card">
      <div class="wb-row wb-wrap tbar">
        <el-select v-model="q.subject_code" clearable placeholder="全部科目" style="width: 120px" @change="search">
          <el-option v-for="s in SUBJECTS" :key="s.code" :label="s.name" :value="s.code" />
        </el-select>
        <el-select v-model="q.status" multiple collapse-tags clearable placeholder="全部状态" style="width: 160px" @change="search">
          <el-option v-for="(v, k) in PAPER_STATUS" :key="k" :label="v.text" :value="k" />
        </el-select>
        <el-date-picker v-model="q.range" type="daterange" value-format="YYYY-MM-DD" range-separator="至" start-placeholder="开始日期" end-placeholder="结束日期"
                        style="width: 250px" @change="search" />
        <el-input v-model="q.keyword" clearable placeholder="搜索试卷名称" style="width: 190px" @keyup.enter="search" @clear="search" />
        <el-select v-model="q.sort" style="width: 150px; margin-left: auto" @change="search">
          <el-option v-for="o in PAPER_SORTS" :key="o.value" :label="o.label" :value="o.value" />
        </el-select>
      </div>

      <el-table :data="list" v-loading="loading" style="width: 100%" @selection-change="(rows: PaperListItem[]) => (selected = rows)">
        <template #empty>
          <el-empty v-if="!hasFilter" description="还没有试卷，上传第一份试卷开始批改" :image-size="64">
            <el-button type="primary" @click="router.push('/exam-grading/upload')">上传试卷</el-button>
          </el-empty>
          <el-empty v-else description="没有符合条件的试卷" :image-size="48" />
        </template>
        <el-table-column type="selection" width="44" />
        <el-table-column label="试卷" min-width="220">
          <template #default="{ row }">
            <button type="button" class="wb-link pname" :title="row.title" @click="open(row)">{{ row.title }}</button>
            <div class="wb-muted psub">{{ row.subject.name }} · {{ row.page_count }} 页</div>
          </template>
        </el-table-column>
        <el-table-column label="上传时间" width="120"><template #default="{ row }"><span class="wb-mono wb-muted">{{ dayjs(row.created_at).format('MM-DD HH:mm') }}</span></template></el-table-column>
        <el-table-column label="题数" width="70" align="right"><template #default="{ row }"><span class="wb-mono">{{ row.question_count || '—' }}</span></template></el-table-column>
        <el-table-column label="对 / 错 / 部分" min-width="170"><template #default="{ row }"><span class="wb-sub">{{ summaryText(row) }}</span></template></el-table-column>
        <el-table-column label="正确率" width="80" align="right"><template #default="{ row }"><b class="wb-mono">{{ formatAccuracy(row.accuracy) }}</b></template></el-table-column>
        <el-table-column label="已入本" width="86" align="right">
          <template #default="{ row }"><span class="wb-mono">{{ row.wrong_total ? `${row.in_book_count}/${row.wrong_total}` : '—' }}</span></template>
        </el-table-column>
        <el-table-column label="状态" min-width="130">
          <template #default="{ row }">
            <WbTag :color="PAPER_STATUS[row.status as PaperStatus].color" dot>
              <span v-if="isProcessing(row.status)" class="wb-spin" />{{ row.queued ? '排队中' : PAPER_STATUS[row.status as PaperStatus].text }}
            </WbTag>
            <div v-if="row.status === 'failed'" class="pfail">{{ FAIL_TEXT[(row.fail_reason ?? 'other') as FailReason] }}</div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right" align="center">
          <template #default="{ row }">
            <button v-if="row.status === 'failed'" type="button" class="wb-link wb-link--warn" @click="retry(row)">重试</button>
            <button v-else type="button" class="wb-link" @click="open(row)">{{ openText(row) }}</button>
            <el-dropdown trigger="click" @command="(c: string) => onCommand(c, row)">
              <button type="button" class="wb-link" aria-label="更多操作">更多</button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="rename">重命名</el-dropdown-item>
                  <el-dropdown-item v-if="row.status === 'graded'" command="regrade">重新批改</el-dropdown-item>
                  <el-dropdown-item command="delete" divided>删除</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
        </el-table-column>
      </el-table>

      <div v-if="selected.length" class="wb-row batch">
        <span class="wb-sub">已选 <b class="wb-mono">{{ selected.length }}</b> 项</span>
        <el-button size="small" type="danger" plain @click="batchDelete">批量删除</el-button>
      </div>
      <el-pagination v-if="total > 0" v-model:current-page="q.page" v-model:page-size="q.limit" :total="total" :page-sizes="[10, 20, 50]"
                     layout="total, sizes, prev, pager, next" class="pager" @current-change="refresh" @size-change="search" />
    </div>

    <el-dialog v-model="regrade.visible" title="重新批改" width="420px" align-center>
      <p class="wb-sub" style="margin: 0 0 12px">让 AI 按校对后的内容重新判一遍分，大约需要 1 分钟。</p>
      <el-checkbox v-model="regrade.keep">保留我改判过的题</el-checkbox>
      <template #footer>
        <el-button @click="regrade.visible = false">取消</el-button>
        <el-button type="primary" :loading="regrade.loading" @click="doRegrade">开始重新批改</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import WbTitle from '@/components/wrong-book/WbTitle.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import { examGradingApi } from '@/api/examGrading'
import type { FailReason, PaperListItem, PaperStatus } from '@/types/examGrading'
import { SUBJECTS } from '@/views/wrong-book/constants'
import { FAIL_TEXT, PAPER_SORTS, PAPER_STATUS } from './constants'
import { formatAccuracy, isProcessing, paperRoute, pollInterval, summaryText } from './examLogic'
import { useExamPolling } from './useExamPolling'
import '@/views/wrong-book/wrongBook.css'

const router = useRouter()
const q = reactive({ subject_code: '', status: [] as string[], range: null as [string, string] | null, keyword: '', sort: 'created_desc' as string, page: 1, limit: 20 })
const list = ref<PaperListItem[]>([])
const total = ref(0)
const loading = ref(false)
const selected = ref<PaperListItem[]>([])
let reqId = 0

const hasFilter = computed(() => !!(q.subject_code || q.status.length || q.range || q.keyword.trim()))

/** 拉当前筛选条件下的当前页；过期的响应（筛选条件已变）直接丢弃，避免旧结果盖掉新结果 */
async function load() {
  const id = ++reqId
  const r = await examGradingApi.list({
    subject_code: q.subject_code || undefined, status: q.status.join(',') || undefined,
    date_from: q.range?.[0], date_to: q.range?.[1], keyword: q.keyword.trim() || undefined,
    sort: q.sort as never, page: q.page, limit: q.limit,
  })
  if (id !== reqId) return
  list.value = r.list
  total.value = r.total
  if (!r.list.length && q.page > 1) {          // 删除后当前页空了：退回上一页
    q.page = Math.max(1, r.total_pages)
    await load()
  }
}

/** 列表里还有识别中 / 判分中的试卷就每 5 秒刷新当前页 */
const { refresh } = useExamPolling(load, () => list.value.some((p) => isProcessing(p.status)), pollInterval('list'))

async function search() {
  q.page = 1
  loading.value = true
  try { await refresh() } finally { loading.value = false }
}

let kwTimer: ReturnType<typeof setTimeout> | undefined
watch(() => q.keyword, () => {                  // 输入时 300ms 防抖搜索
  clearTimeout(kwTimer)
  kwTimer = setTimeout(search, 300)
})
onBeforeUnmount(() => clearTimeout(kwTimer))

function open(p: PaperListItem) { router.push(paperRoute(p)) }
function openText(p: PaperListItem) {
  if (p.status === 'graded') return '查看'
  if (p.status === 'to_check') return '去校对'
  return '查看进度'
}

async function retry(p: PaperListItem) {
  await examGradingApi.retry(p.id)
  ElMessage.success('已重新开始处理')
  await refresh()
}

function onCommand(cmd: string, p: PaperListItem) {
  if (cmd === 'rename') rename(p)
  else if (cmd === 'regrade') { regrade.paper = p; regrade.keep = true; regrade.visible = true }
  else if (cmd === 'delete') remove(p)
}

async function rename(p: PaperListItem) {
  try {
    const { value } = await ElMessageBox.prompt('试卷名称', '重命名', {
      inputValue: p.title, confirmButtonText: '保存', cancelButtonText: '取消',
      inputValidator: (v: string) => (!v?.trim() ? '名称不能为空' : v.trim().length > 100 ? '名称不能超过 100 字' : true),
    })
    await examGradingApi.rename(p.id, value.trim())
    ElMessage.success('已重命名')
    await refresh()
  } catch { /* 取消或接口报错（拦截器已提示） */ }
}

async function remove(p: PaperListItem) {
  try {
    await ElMessageBox.confirm(`确定删除「${p.title}」吗？已加入错题本的题不受影响。`, '删除试卷', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
    await examGradingApi.remove(p.id)
    ElMessage.success('已删除')
    await refresh()
  } catch { /* 取消 */ }
}

async function batchDelete() {
  try {
    await ElMessageBox.confirm(`确定删除选中的 ${selected.value.length} 份试卷吗？已加入错题本的题不受影响。`, '批量删除', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
    const r = await examGradingApi.batchRemove(selected.value.map((p) => p.id))
    ElMessage.success(`已删除 ${r.deleted} 份`)
    selected.value = []
    await refresh()
  } catch { /* 取消 */ }
}

const regrade = reactive({ visible: false, paper: null as PaperListItem | null, keep: true, loading: false })
async function doRegrade() {
  if (!regrade.paper) return
  regrade.loading = true
  try {
    await examGradingApi.regrade(regrade.paper.id, regrade.keep)
    regrade.visible = false
    ElMessage.success('已开始重新批改')
    await refresh()
  } catch { /* 拦截器已提示 */ } finally {
    regrade.loading = false
  }
}
</script>

<style scoped>
.table-card { flex: none; }
.tbar { padding: 14px 15px 10px; gap: 8px; }
.pager { margin: 12px 15px; justify-content: flex-end; }
.batch { padding: 6px 15px 0; }
.pname { max-width: 100%; padding: 0; height: auto; font-size: 14px; font-weight: 600; text-align: left; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: block; }
.psub { margin-top: 2px; font-size: 12px; }
.pfail { margin-top: 4px; font-size: 12px; line-height: 1.4; color: var(--red); }
</style>
