<template>
  <div class="page-root">
    <div class="form-topbar">
      <el-button @click="$router.push('/users?tab=students')">← 返回</el-button>
    </div>

    <div class="qpage surface">
      <header class="qh">
        <div class="qh__top">
          <svg class="qh__ic" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M4 20V10h4v10zM10 20V4h4v16zM16 20v-7h4v7z"/><path d="M4 20V10h4v10zM10 20V4h4v16zM16 20v-7h4v7zM3 20.5h18"/></svg>
          <h3 class="qh__title">知识点练习统计</h3>
          <div v-if="student" class="qh__right"><span class="qh__hint">{{ student.nickname }}（ID {{ route.params.id }}）· {{ student.grade }} · {{ currentSemester }}</span></div>
        </div>
        <div class="qh__meta qh__meta--bar">
          <span class="qpills" role="tablist" aria-label="学科">
            <button v-for="sub in ['数学', '物理', '化学']" :key="sub" type="button" role="tab" :class="{ on: selectedSubject === sub }" @click="selectedSubject = sub; loadStats()">{{ sub }}</button>
          </span>
          <button type="button" class="qcard__link qh__right"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11M7.5 11L12 15.5 16.5 11M5 19.5h14"/></svg>导出 CSV</button>
        </div>
      </header>

      <!-- 汇总：三个数字，不用方块 -->
      <div class="qstats">
        <div><b class="num">{{ stats.length }}</b><span>知识点</span></div>
        <div class="is-ok"><b class="num">{{ validCount }}</b><span>已统计</span></div>
        <div class="is-wait"><b class="num">{{ invalidCount }}</b><span>待积累（练习不足 5 题）</span></div>
      </div>

      <div v-loading="loading" class="qtable">
        <el-table :data="stats" style="width:100%">
          <el-table-column label="知识点" min-width="220">
            <template #default="{ row }"><span style="color:var(--text-1);font-size:13.5px">{{ row.knowledge_point }}</span></template>
          </el-table-column>
          <el-table-column label="练习题数" width="110" align="center">
            <template #default="{ row }"><span class="num" style="font-weight:600;color:var(--indigo)">{{ row.practice_count }}</span></template>
          </el-table-column>
          <el-table-column label="错误率" min-width="240">
            <template #default="{ row }">
              <div v-if="row.is_stat_valid && row.error_rate !== null" class="qrate">
                <span class="qrate__bar"><i :class="errorLevel(row.error_rate).replace('error-dot--', 'qlv-')" :style="{ width: `${Math.max(2, row.error_rate * 100)}%` }" /></span>
                <span class="num qrate__n" :class="errorTextClass(row.error_rate)">{{ (row.error_rate * 100).toFixed(1) }}%</span>
              </div>
              <span v-else style="font-size:12px;color:var(--text-3)">—</span>
            </template>
          </el-table-column>
          <el-table-column label="统计状态" width="140">
            <template #default="{ row }">
              <span v-if="row.is_stat_valid" class="stat-badge stat-badge--valid">已统计</span>
              <span v-else class="stat-badge stat-badge--pending">⏳ 不足5题</span>
            </template>
          </el-table-column>
        </el-table>
        <div v-if="!loading && stats.length === 0" class="empty-state"><p>该学科暂无练习记录</p></div>
      </div>

      <!-- 图例：一行文字 -->
      <footer class="qlegend">
        <span><i class="error-dot error-dot--high" />错误率 ≥ 60%：重点薄弱，建议重点关注</span>
        <span><i class="error-dot error-dot--mid" />30%～59%：中等掌握，有提升空间</span>
        <span><i class="error-dot error-dot--low" />&lt; 30%：掌握良好</span>
        <span>⏳ 不足 5 题：练习量不足，不做错误率统计</span>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { studentApi } from '@/api'
import type { StudentDetail, StudentKpStat } from '@/types'
import '@/styles/docPage.scss'

const route  = useRoute()
const router = useRouter()

const loading = ref(false)
const student = ref<StudentDetail | null>(null)
const stats = ref<StudentKpStat[]>([])
const selectedSubject = ref('数学')
const currentSemester = '上学期（S1）'

const validCount = computed(() => stats.value.filter(s => s.is_stat_valid).length)
const invalidCount = computed(() => stats.value.filter(s => !s.is_stat_valid).length)

function errorLevel(rate: number): string {
  if (rate >= 0.6) return 'error-dot--high'
  if (rate >= 0.3) return 'error-dot--mid'
  return 'error-dot--low'
}

function errorTextClass(rate: number): string {
  if (rate >= 0.6) return 'text-red'
  if (rate >= 0.3) return 'text-amber'
  return 'text-green'
}

async function loadStudent() {
  student.value = await studentApi.getOne(Number(route.params.id))
}

async function loadStats() {
  loading.value = true
  try {
    stats.value = await studentApi.getKpStats(Number(route.params.id), { subject: selectedSubject.value })
  } finally { loading.value = false }
}

onMounted(async () => {
  await Promise.all([loadStudent(), loadStats()])
})
</script>

<style lang="scss" scoped>
.stat-badge {
  font-size: 12px;
  font-weight: 500;
  padding: 3px 10px;
  border-radius: var(--r-pill);
  border: 1.5px solid;

  &--valid  { background: var(--green-dim); color: var(--green); border-color: var(--green-border); }
  &--pending { background: var(--bg-muted); color: var(--text-3); border-color: var(--border-hover); }
}

.error-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;

  &--high { background: var(--red); }
  &--mid  { background: var(--amber); }
  &--low  { background: var(--green); }
}

.text-red   { color: var(--red); }
.text-amber { color: var(--amber); }
.text-green { color: var(--green); }

.summary-bar {
  padding: 12px 20px;
  border-top: 1px solid var(--border);
  font-size: 13.5px;
  color: var(--text-2);

  strong { font-family: var(--font-mono); }
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 48px 24px;
  color: var(--text-3);
  font-size: 13.5px;
}

.legend-card {
  padding: 16px 20px;
  margin-top: 12px;
}

.legend-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-3);
  letter-spacing: 0.05em;
  text-transform: uppercase;
  margin-bottom: 12px;
}

.legend-items {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--text-2);
}
</style>
