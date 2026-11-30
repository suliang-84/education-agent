<template>
  <div class="page-root wb-stack">
    <!-- 概览：第一行「标题 / 关键数字 / 操作」，第二行「学科分布」是一条分段条（同我的错题本） -->
    <div class="surface wb-pad ov">
      <div class="ov__top">
        <div class="ov__who">
          <h1 class="ov__h1">3D 实验室</h1>
          <p class="ov__p">动手调参数、看现象、记数据，把抽象的概念做出来。</p>
        </div>
        <div class="ov__stats">
          <div class="ov__stat" style="--c: var(--indigo)"><b class="wb-mono">{{ labs.length }}</b><span>个实验</span></div>
          <div class="ov__stat" style="--c: var(--teal)"><b class="wb-mono">{{ lessonCount }}</b><span>个课时</span></div>
          <div class="ov__stat" style="--c: var(--amber)"><b class="wb-mono">{{ taskCount }}</b><span>个探究任务</span></div>
        </div>
        <div class="ov__actions">
          <el-button type="primary" :disabled="!labs.length" @click="router.push(`/labs/${labs[0].code}`)">开始第一个实验</el-button>
        </div>
      </div>
      <div class="ov__road">
        <div class="ov__bar" role="img" aria-label="各学科实验数量">
          <i v-for="g in roadSegments" :key="g.key" :style="{ flexGrow: g.count, background: g.color, minWidth: g.count ? '6px' : '0' }" :title="`${g.label} ${g.count} 个`" />
        </div>
        <div class="ov__legend">
          <span class="ov__legend-t"><SvgIcon name="wb_steps" :size="13" />学科分布</span>
          <span v-for="g in roadSegments" :key="g.key" class="ov__lg" :class="{ 'is-zero': !g.count }"><i :style="{ background: g.color }" />{{ g.label }}<b class="wb-mono">{{ g.count }}</b></span>
        </div>
      </div>
    </div>

    <!-- 筛选 -->
    <div class="filters">
      <WbSeg v-model="subject" :options="[{ label: '全部学科', value: '' }, ...Object.entries(SUBJECT_LABEL).map(([value, label]) => ({ label, value }))]" />
      <el-input v-model="kw" clearable placeholder="搜索实验或知识点" class="wb-sp" style="width: 200px" />
    </div>

    <!-- 实验卡片 -->
    <div v-loading="loading" class="cards">
      <el-empty v-if="!loading && !list.length" :description="labs.length ? '没有找到匹配的实验' : '实验室还没有开放的实验'" class="surface" />
      <article v-for="s in list" :key="s.code" class="surface lab" :style="{ '--c': SUBJECT_META[s.subject].color }" @click="router.push(`/labs/${s.code}`)">
        <span class="wb-stripe" />
        <div class="lab__top">
          <WbTag :color="SUBJECT_META[s.subject].color" dot>{{ SUBJECT_LABEL[s.subject] }}</WbTag>
          <WbTag v-if="s.grade">{{ s.grade }}</WbTag>
          <span class="lab__n wb-sp">{{ s.lessons }} 个课时</span>
        </div>
        <h3 class="lab__name">{{ s.name }}</h3>
        <p class="lab__desc">{{ s.explain || s.summary }}</p>
        <div class="lab__kps">
          <WbTag v-for="k in s.kps.slice(0, 3)" :key="k" color="var(--indigo)">{{ k }}</WbTag>
        </div>
        <div class="lab__foot">
          <span class="lab__goal" :title="s.goal ?? undefined">
            <SvgIcon name="wb_check_list" :size="12" />
            <span class="lab__goal-t">{{ s.goal ? `任务：${s.goal}` : '自由探索' }}</span>
          </span>
          <span class="lab__go">开始实验 ›</span>
        </div>
      </article>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import { labApi, type LabCard } from '@/api/lab'
import { SUBJECT_LABEL, SUBJECT_META } from '@/components/labs/registry'
import '@/views/wrong-book/wrongBook.css'

const router = useRouter()
const subject = ref('')
const kw = ref('')
const labs = ref<LabCard[]>([])
const loading = ref(true)
onMounted(async () => {
  try { labs.value = (await labApi.list()).items } catch { /* 请求拦截器已提示 */ } finally { loading.value = false }
})

const list = computed(() => labs.value.filter((s) =>
  (!subject.value || s.subject === subject.value) &&
  (!kw.value || s.name.includes(kw.value) || s.kps.some((k) => k.includes(kw.value)))))
const lessonCount = computed(() => labs.value.reduce((n, s) => n + s.lessons, 0))
const taskCount = computed(() => labs.value.reduce((n, s) => n + s.tasks, 0))
const roadSegments = computed(() => Object.entries(SUBJECT_LABEL).map(([key, label]) => ({ key, label, color: SUBJECT_META[key].color, count: labs.value.filter((s) => s.subject === key).length })))
</script>

<style scoped>
/* 概览面板：与「我的错题本」同一套 */
.ov__top { display: flex; align-items: center; gap: 20px; flex-wrap: wrap; }
.ov__who { flex: 1 1 220px; min-width: 0; }
.ov__h1 { margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-1); }
.ov__p { margin: 3px 0 0; font-size: 12.5px; color: var(--text-2); }
.ov__stats { display: flex; align-items: center; }
.ov__stat { display: flex; align-items: baseline; gap: 6px; padding: 0 18px; border: 0; border-left: 1px solid var(--border-hover); background: transparent; font: inherit; }
.ov__stat:first-child { border-left: 0; padding-left: 0; }
.ov__stat b { font-size: 22px; line-height: 1.1; font-weight: 700; color: var(--c); }
.ov__stat span { font-size: 12px; color: var(--text-2); white-space: nowrap; }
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

/* 卡片网格：等高，底部元信息贴底对齐 */
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); grid-auto-rows: 1fr; align-content: start; gap: 10px; }
.cards > .el-empty { grid-column: 1 / -1; }
.lab { position: relative; display: flex; flex-direction: column; padding: 14px 15px 15px 18px; cursor: pointer; overflow: hidden; transition: border-color 0.15s; }
.lab:hover { border-color: color-mix(in srgb, var(--c) 40%, var(--border-hover)) !important; }
.lab__top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.lab__n { font-size: 12px; color: var(--text-3); }
.lab__name { margin: 10px 0 0; font-size: 16px; font-weight: 700; letter-spacing: -0.01em; color: var(--text-1); }
.lab__desc { margin: 6px 0 10px; font-size: 13px; line-height: 1.7; color: var(--text-2); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; word-break: break-word; }
.lab__kps { display: flex; gap: 6px; flex-wrap: wrap; }
.lab__foot { display: flex; align-items: center; gap: 10px; margin-top: auto; padding-top: 12px; font-size: 12px; color: var(--text-3); }
.lab__goal { display: inline-flex; align-items: center; gap: 5px; min-width: 0; flex: 1; }
.lab__goal :deep(.svg-icon) { flex-shrink: 0; opacity: 0.85; }
.lab__goal-t { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lab__go { flex-shrink: 0; font-weight: 600; color: var(--c); }
</style>
