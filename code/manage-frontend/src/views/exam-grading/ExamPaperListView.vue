<template>
  <div class="page-root">
    <!-- ── 筛选栏（同测试题管理）：搜索 / 筛选在左，批量操作和主按钮在右 ── -->
    <div class="inner-toolbar">
      <el-input v-model="q.keyword" placeholder="搜索试卷名称..." clearable size="small" style="flex:1;min-width:130px;max-width:260px" @keyup.enter="search" @clear="search" />
      <el-select v-model="q.subject_code" placeholder="科目" clearable size="small" style="width:120px" @change="search">
        <el-option v-for="s in SUBJECTS" :key="s.code" :label="s.name" :value="s.code" />
      </el-select>
      <el-select v-model="q.status" multiple collapse-tags placeholder="状态" clearable size="small" style="width:140px" @change="search">
        <el-option v-for="(v, k) in PAPER_STATUS" :key="k" :label="v.text" :value="k" />
      </el-select>
      <el-date-picker v-model="q.range" type="daterange" value-format="YYYY-MM-DD" range-separator="至" start-placeholder="开始日期" end-placeholder="结束日期"
                      size="small" style="width:230px" @change="search" />
      <el-select v-model="q.sort" size="small" style="width:140px" @change="search">
        <el-option v-for="o in PAPER_SORTS" :key="o.value" :label="o.label" :value="o.value" />
      </el-select>
      <div style="flex:1" />
      <el-button v-if="selected.length" class="btn-import" style="color:var(--red);padding:0 8px !important" @click="batchDelete">
        <SvgIcon name="delete" :size="15" style="margin-right:5px" />批量删除（{{ selected.length }}）
      </el-button>
      <el-button type="primary" @click="router.push('/exam-grading/upload')">
        <SvgIcon name="upload" :size="14" style="margin-right:4px" />上传试卷
      </el-button>
    </div>

    <div class="surface surface--table" style="padding:0" v-loading="loading">
      <el-table :data="list" row-key="id" style="width:100%" @selection-change="(rows: PaperListItem[]) => (selected = rows)">
        <template #empty>
          <el-empty v-if="!hasFilter" description="还没有试卷，上传第一份试卷开始批改" :image-size="64">
            <el-button type="primary" @click="router.push('/exam-grading/upload')">上传试卷</el-button>
          </el-empty>
          <el-empty v-else description="没有符合条件的试卷" :image-size="48" />
        </template>

        <el-table-column type="selection" width="46" />

        <!-- 展开行：各判定题数、入本情况、失败原因 -->
        <el-table-column type="expand">
          <template #default="{ row }">
            <div class="expand-panel">
              <template v-if="row.status === 'graded'">
                <div class="wb-row wb-wrap">
                  <template v-for="c in COUNTS" :key="c.key">
                    <template v-if="row[c.field]">
                      <ExamResultTag :result="c.key" /><b class="num expand-n">{{ row[c.field] }}</b>
                    </template>
                  </template>
                </div>
                <div class="expand-line wb-muted">
                  错题 <b class="num">{{ row.wrong_total ?? 0 }}</b> 道，已加入错题本 <b class="num">{{ row.in_book_count ?? 0 }}</b> 道
                  <template v-if="row.unjudged_count">；有 {{ row.unjudged_count }} 题 AI 没把握，请进入结果页对照参考答案自评</template>
                </div>
              </template>
              <div v-else-if="row.status === 'failed'" class="expand-line expand-fail">{{ FAIL_TEXT[(row.fail_reason ?? 'other') as FailReason] }}</div>
              <div v-else-if="row.status === 'to_check'" class="expand-line wb-muted">识别完成，共 {{ row.question_count }} 题。请核对识别结果后点「确认并批改」。</div>
              <div v-else class="expand-line wb-muted">{{ row.queued ? '前面还有试卷在处理，排队中。' : '正在处理，通常需要 1 分钟左右。' }}</div>
              <div class="expand-line wb-muted">
                上传于 {{ dayjs(row.created_at).format('YYYY-MM-DD HH:mm') }}<template v-if="row.graded_at">，批改于 {{ dayjs(row.graded_at).format('YYYY-MM-DD HH:mm') }}</template>
              </div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="序号" width="60" align="center">
          <template #default="{ $index }"><span class="num" style="color:var(--text-3);font-size:12px">{{ (q.page - 1) * q.limit + $index + 1 }}</span></template>
        </el-table-column>

        <el-table-column label="试卷" min-width="260">
          <template #default="{ row }">
            <el-tooltip :content="row.title" placement="top-start" :show-after="300" effect="light">
              <span class="stem-text pname" @click="open(row)">{{ row.title }}</span>
            </el-tooltip>
            <div class="psub">{{ row.subject.name }} · {{ row.page_count }} 页</div>
          </template>
        </el-table-column>

        <el-table-column label="上传时间" width="120" align="center">
          <template #default="{ row }"><span class="num" style="color:var(--text-2)">{{ dayjs(row.created_at).format('MM-DD HH:mm') }}</span></template>
        </el-table-column>

        <el-table-column label="题数" width="70" align="center">
          <template #default="{ row }"><span class="num">{{ row.question_count || '—' }}</span></template>
        </el-table-column>

        <el-table-column label="对 / 错 / 部分" min-width="170">
          <template #default="{ row }"><span style="color:var(--text-2);font-size:13px">{{ summaryText(row) }}</span></template>
        </el-table-column>

        <el-table-column label="正确率" width="86" align="center">
          <template #default="{ row }"><b class="num">{{ formatAccuracy(row.accuracy) }}</b></template>
        </el-table-column>

        <el-table-column label="已入本" width="86" align="center">
          <template #default="{ row }"><span class="num" style="color:var(--text-2)">{{ row.wrong_total ? `${row.in_book_count}/${row.wrong_total}` : '—' }}</span></template>
        </el-table-column>

        <!-- 状态：图标 + 文字同色（同测试题管理的启用状态） -->
        <el-table-column label="状态" width="120" align="center">
          <template #default="{ row }">
            <span class="status-flag" :style="{ color: PAPER_STATUS[row.status as PaperStatus].color }">
              <span v-if="isProcessing(row.status)" class="wb-spin" />
              <SvgIcon v-else :name="PAPER_STATUS[row.status as PaperStatus].icon!" :size="16" />
              {{ row.queued ? '排队中' : PAPER_STATUS[row.status as PaperStatus].text }}
            </span>
          </template>
        </el-table-column>

        <!-- 操作：图标按钮 + 悬停提示（同测试题管理） -->
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button text size="small" class="btn-no-hover" @click="open(row)">
              <SvgIcon name="detail" :size="18" color="var(--color-primary)" :title="openText(row)" />
            </el-button>
            <el-button v-if="row.status === 'failed'" text size="small" class="btn-no-hover" @click="retry(row)">
              <SvgIcon name="play" :size="18" color="var(--green)" title="重试" />
            </el-button>
            <el-button v-if="row.status === 'graded'" text size="small" class="btn-no-hover" @click="askRegrade(row)">
              <SvgIcon name="reset_default" :size="18" color="var(--amber)" title="重新批改" />
            </el-button>
            <el-button text size="small" class="btn-no-hover" @click="rename(row)">
              <SvgIcon name="edit" :size="18" color="var(--color-primary)" title="重命名" />
            </el-button>
            <el-button text size="small" class="btn-no-hover" @click="remove(row)">
              <SvgIcon name="delete" :size="18" color="var(--red)" title="删除" />
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="paginator">
        <el-pagination v-model:current-page="q.page" v-model:page-size="q.limit" :page-sizes="[10, 20, 50]" :total="total" background size="small"
                       layout="total, ->, prev, pager, next, sizes" @current-change="refresh" @size-change="search" />
      </div>
    </div>

    <el-dialog v-model="regrade.visible" title="重新批改" width="420px" align-center>
      <p class="wb-sub" style="margin: 0 0 12px">让 AI 按校对后的内容重新判一遍分，大约需要 1 分钟。已加入错题本的题不受影响。</p>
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
import ExamResultTag from '@/components/exam-grading/ExamResultTag.vue'
import { examGradingApi } from '@/api/examGrading'
import type { FailReason, PaperListItem, PaperStatus, QuestionResult } from '@/types/examGrading'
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

const COUNTS: { key: QuestionResult; field: 'correct_count' | 'wrong_count' | 'partial_count' | 'blank_count' | 'unjudged_count' }[] = [
  { key: 'correct', field: 'correct_count' }, { key: 'wrong', field: 'wrong_count' }, { key: 'partial', field: 'partial_count' },
  { key: 'blank', field: 'blank_count' }, { key: 'unjudged', field: 'unjudged_count' },
]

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
  if (p.status === 'graded') return '查看结果'
  if (p.status === 'to_check') return '去校对'
  if (p.status === 'failed') return '查看详情'
  return '查看进度'
}

async function retry(p: PaperListItem) {
  try {
    await examGradingApi.retry(p.id)
    ElMessage.success('已重新开始处理')
    await refresh()
  } catch { /* 拦截器已提示 */ }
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
function askRegrade(p: PaperListItem) { regrade.paper = p; regrade.keep = true; regrade.visible = true }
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
.pname { cursor: pointer; font-weight: 600; }
.pname:hover { color: var(--indigo); }
.psub { margin-top: 2px; font-size: 12px; color: var(--text-3); }
.stem-text { display: block; max-width: 100%; font-size: 13.5px; color: var(--text-1); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.status-flag { display: inline-flex; align-items: center; gap: 5px; font-size: 13px; white-space: nowrap; }

/* 展开行：不跟随表格行 hover 变色（同测试题管理） */
.expand-panel { padding: 6px 20px 12px 56px; background: var(--bg-surface); display: flex; flex-direction: column; gap: 8px; }
.expand-n { margin: 0 8px 0 -2px; color: var(--text-1); }
.expand-line { font-size: 12.5px; line-height: 1.6; }
.expand-fail { color: var(--red); }
:deep(.el-table__expanded-cell) { background: var(--bg-surface) !important; }
/* 图标按钮悬停不出现底色 / 描边（同训练题管理） */
:deep(.btn-no-hover:hover) { background: transparent !important; border-color: transparent !important; }
</style>
