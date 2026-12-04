<template>
  <div class="page-root wb-stack">
    <!-- 概览：同我的错题本——第一行「标题 / 关键数字 / 操作」，第二行「学科分布」分段条 -->
    <div class="surface wb-pad ov">
      <div class="ov__top">
        <div class="ov__who">
          <h1 class="ov__h1"><SvgIcon name="star_fill" :size="17" class="ov__star" />我的收藏夹</h1>
          <p class="ov__p">训练时点星星收藏的题都在这里。可以回看答案和解析，也可以把拿不准的题加入错题本。</p>
        </div>
        <div class="ov__stats">
          <div class="ov__stat" style="--c: var(--amber)"><b class="wb-mono">{{ overview?.total ?? 0 }}</b><span>收藏的题</span></div>
          <div class="ov__stat" style="--c: var(--red)"><b class="wb-mono">{{ overview?.in_book ?? 0 }}</b><span>已在错题本</span></div>
          <div class="ov__stat" style="--c: var(--indigo)"><b class="wb-mono">{{ (overview?.total ?? 0) - (overview?.in_book ?? 0) }}</b><span>未加入错题本</span></div>
        </div>
        <div class="ov__actions">
          <el-button type="primary" :disabled="!overview?.total" :loading="training" @click="trainAll"><SvgIcon name="target" :size="13" style="margin-right: 4px" />训练这些题</el-button>
          <el-button @click="router.push('/training')">个性化训练</el-button>
        </div>
      </div>
      <div v-if="overview?.total" class="ov__road">
        <div class="ov__bar" role="img" aria-label="各学科收藏数量">
          <i v-for="g in segments" :key="g.code" :style="{ flexGrow: g.count, background: g.color, minWidth: g.count ? '6px' : '0' }" :title="`${g.name} ${g.count} 道`" />
        </div>
        <div class="ov__legend">
          <span class="ov__legend-t"><SvgIcon name="wb_steps" :size="13" />学科分布</span>
          <span v-for="g in segments" :key="g.code" class="ov__lg" :class="{ 'is-zero': !g.count }"><i :style="{ background: g.color }" />{{ g.name }}<b class="wb-mono">{{ g.count }}</b></span>
        </div>
      </div>
    </div>

    <!-- 筛选 -->
    <div class="filters">
      <WbSeg v-model="query.subject_code" :options="[{ label: '全部学科', value: '' }, ...SUBJECTS.map((s) => ({ label: s.name, value: s.code }))]" @update:model-value="search" />
      <WbSeg v-model="query.in_book" :options="[{ label: '全部', value: 'all' }, { label: '已在错题本', value: 'yes' }, { label: '未加入错题本', value: 'no' }]" @update:model-value="search" />
      <el-input v-model="query.keyword" clearable placeholder="搜索题干" class="wb-sp" style="width: 200px" @keyup.enter="search" @clear="search" />
    </div>

    <!-- 收藏卡片 -->
    <div v-loading="loading" class="cards">
      <el-empty v-if="!loading && !items.length" :description="overview?.total ? '没有符合条件的收藏题' : '还没有收藏题。训练时点题目右上角的星星，就会收藏到这里。'" class="surface" />
      <article v-for="it in items" :key="it.question_id" class="surface q" :style="{ '--c': powerColor(it.power) }" @click="openDetail(it.question_id)">
        <span class="wb-stripe" />
        <div class="q__top">
          <WbTag>{{ it.subject }}</WbTag>
          <WbTag v-if="typeMeta(it.question_type)" :color="typeMeta(it.question_type)!.color"><SvgIcon :name="typeMeta(it.question_type)!.icon" :size="12" />{{ typeMeta(it.question_type)!.label }}</WbTag>
          <DifficultyBadge :difficulty="it.difficulty" />
          <WbTag v-if="it.power" :color="powerColor(it.power)" class="wb-sp"><SvgIcon :name="POWER_ICONS[it.power]" :size="12" />{{ POWER_NAMES[it.power] }}</WbTag>
        </div>
        <el-tooltip :content="it.stem_preview" placement="top" :show-after="250" :disabled="!clamped[it.question_id]" popper-class="wb-stem-tip">
          <div class="q__stem" @mouseenter="checkClamp($event, it.question_id)">{{ it.stem_preview }}</div>
        </el-tooltip>
        <div class="q__kps"><WbTag v-for="k in it.knowledge_points.slice(0, 3)" :key="k.id" color="var(--indigo)">{{ k.name }}</WbTag></div>
        <div class="q__foot">
          <span class="q__src"><SvgIcon name="star_fill" :size="12" class="q__starico" /><span class="q__src-t">收藏于 {{ dayjs(it.favorited_at).format('M 月 D 日') }}</span></span>
          <WbTag v-if="it.in_wrong_book" color="var(--red)">已在错题本</WbTag>
          <button v-else type="button" class="q__act" :disabled="busyId === it.question_id" @click.stop="addWrong(it)"><SvgIcon name="add" :size="12" />加入错题本</button>
          <button type="button" class="q__act q__act--star" title="取消收藏" :disabled="busyId === it.question_id" @click.stop="unfavorite(it)"><SvgIcon name="star_fill" :size="14" /></button>
        </div>
      </article>
    </div>
    <el-pagination v-if="total > query.size" v-model:current-page="query.page" :page-size="query.size" :total="total" layout="prev, pager, next" class="pager" @current-change="load" />

    <!-- 详情抽屉：题目 + 可展开的答案与解析 -->
    <AppDrawer v-model="drawer" size="640px" title="收藏题详情" icon="star_fill">
      <div v-if="detail" class="dt">
        <div class="dt__tags">
          <WbTag>{{ detail.subject }}</WbTag>
          <WbTag v-if="typeMeta(detail.question_type)" :color="typeMeta(detail.question_type)!.color"><SvgIcon :name="typeMeta(detail.question_type)!.icon" :size="12" />{{ typeMeta(detail.question_type)!.label }}</WbTag>
          <DifficultyBadge :difficulty="detail.difficulty" />
          <WbTag v-if="detail.power" :color="powerColor(detail.power)"><SvgIcon :name="POWER_ICONS[detail.power]" :size="12" />{{ POWER_NAMES[detail.power] }}</WbTag>
        </div>
        <div class="dt__stem">{{ detail.stem }}</div>
        <ol v-if="detail.options?.length" class="dt__opts"><li v-for="o in detail.options" :key="o.key"><b class="wb-mono">{{ o.key }}</b><span>{{ o.text }}</span></li></ol>
        <el-image v-if="detail.figure || detail.image" :src="(detail.figure || detail.image)!" :preview-src-list="[(detail.figure || detail.image)!]" preview-teleported fit="contain" class="dt__img" />
        <div v-if="detail.knowledge_points.length" class="dt__kps"><WbTag v-for="k in detail.knowledge_points" :key="k.id" color="var(--indigo)">{{ k.name }}</WbTag></div>

        <div class="dt__sep" />
        <button v-if="!showAnswer" type="button" class="dt__reveal" @click="showAnswer = true"><SvgIcon name="view_answer" :size="15" />查看答案与解析</button>
        <template v-else>
          <section v-if="detail.correct_answer" class="dt__box" style="--c: var(--green)"><h4>标准答案</h4><div class="dt__txt">{{ detail.correct_answer }}</div></section>
          <section v-if="detail.solution_text" class="dt__box" style="--c: var(--indigo)"><h4>解析</h4><div class="dt__txt">{{ detail.solution_text }}</div></section>
          <section v-if="detail.common_error" class="dt__box" style="--c: var(--amber)"><h4>易错点</h4><div class="dt__txt">{{ detail.common_error }}</div></section>
          <p v-if="!detail.correct_answer && !detail.solution_text" class="wb-muted">这道题暂时没有标准答案和解析。</p>
        </template>
      </div>
      <template #footer>
        <div class="dt__foot">
          <el-button v-if="detail" @click="unfavorite(detail, true)"><SvgIcon name="star" :size="14" style="margin-right: 6px" />取消收藏</el-button>
          <el-button v-if="detail" type="primary" :disabled="detail.in_wrong_book" :loading="busyId === detail.question_id" @click="addWrong(detail, true)">
            <SvgIcon :name="detail.in_wrong_book ? 'check_circle' : 'add'" :size="14" style="margin-right: 6px" />{{ detail.in_wrong_book ? '已在错题本' : '加入错题本' }}
          </el-button>
        </div>
      </template>
    </AppDrawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import dayjs from 'dayjs'
import AppDrawer from '@/components/AppDrawer.vue'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import DifficultyBadge from '@/components/wrong-book/DifficultyBadge.vue'
import { favoriteApi, trainingApi, type FavDetail, type FavItem, type FavOverview } from '@/api/learning'
import { useTrainingStore } from '@/stores/training'
import { POWER_ICONS, POWER_NAMES, powerColor } from '@/views/wrong-book/constants'
import { QUESTION_TYPE_META, SUBJECTS } from '@/views/training/constants'
import '@/views/wrong-book/wrongBook.css'

const router = useRouter()
const store = useTrainingStore()
const overview = ref<FavOverview | null>(null)
const items = ref<FavItem[]>([])
const total = ref(0)
const loading = ref(false), training = ref(false)
const busyId = ref<number | null>(null)
const query = reactive({ subject_code: '', in_book: 'all', keyword: '', page: 1, size: 12 })
const typeMeta = (t: string | null) => QUESTION_TYPE_META[String(t || '').toUpperCase()] ?? null

const segments = computed(() => SUBJECTS.map((s) => ({ code: s.code, name: s.name, color: s.color, count: overview.value?.by_subject[s.code]?.count ?? 0 })))
const clamped = reactive<Record<number, boolean>>({})
function checkClamp(e: MouseEvent, id: number) { const el = e.currentTarget as HTMLElement; clamped[id] = el.scrollHeight > el.clientHeight + 1 }

async function loadOverview() { try { overview.value = await favoriteApi.mineOverview() } catch { /* 已提示 */ } }
async function load() {
  loading.value = true
  try {
    const r = await favoriteApi.mineItems({ subject_code: query.subject_code || undefined, in_book: query.in_book, keyword: query.keyword || undefined, page: query.page, size: query.size })
    items.value = r.items; total.value = r.total
    if (!items.value.length && query.page > 1) { query.page -= 1; await load() }          // 删光了当前页：退回上一页
  } finally { loading.value = false }
}
function search() { query.page = 1; load() }
onMounted(() => { loadOverview(); load() })

// ── 详情 ──
const drawer = ref(false), detail = ref<FavDetail | null>(null), showAnswer = ref(false)
async function openDetail(id: number) {
  try { detail.value = await favoriteApi.mineDetail(id); showAnswer.value = false; drawer.value = true } catch { /* 已提示 */ }
}

// ── 操作 ──
async function addWrong(it: { question_id: number; in_wrong_book: boolean }, fromDrawer = false) {
  if (busyId.value !== null) return
  busyId.value = it.question_id
  try {
    const r = await favoriteApi.mineAddWrong(it.question_id)
    it.in_wrong_book = true
    const row = items.value.find((x) => x.question_id === it.question_id); if (row) row.in_wrong_book = true
    if (fromDrawer && detail.value) detail.value.in_wrong_book = true
    ElMessage.success(r.created ? '已加入错题本' : '这道题已经在错题本里')
    loadOverview()
  } catch { /* 已提示 */ } finally { busyId.value = null }
}
async function unfavorite(it: { question_id: number }, fromDrawer = false) {
  if (busyId.value !== null) return
  busyId.value = it.question_id
  try {
    await favoriteApi.remove(it.question_id)
    ElMessage.success('已取消收藏')
    if (fromDrawer) drawer.value = false
    await Promise.all([loadOverview(), load()])
  } catch { /* 已提示 */ } finally { busyId.value = null }
}

/** 训练这些题：按当前学科筛选；没选学科时取收藏最多的那个学科 */
async function trainAll() {
  const best = query.subject_code || SUBJECTS.map((s) => ({ c: s.code, n: overview.value?.by_subject[s.code]?.count ?? 0 })).sort((a, b) => b.n - a.n)[0]?.c
  if (!best) return
  training.value = true
  try {
    const resp = await trainingApi.createSession({ training_dimension: 'FAVORITES', subject_code: best })
    store.initSession(resp, best)
    router.push('/training/session')
  } catch { /* 原因（如缺年级学期、当前学期没有收藏）已由请求层弹出 */ } finally { training.value = false }
}
</script>

<style scoped>
.ov__top { display: flex; align-items: center; gap: 20px; flex-wrap: wrap; }
.ov__who { flex: 1 1 260px; min-width: 0; }
.ov__h1 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-1); }
.ov__star { color: var(--amber); }
.ov__p { margin: 3px 0 0; font-size: 12.5px; color: var(--text-2); }
.ov__stats { display: flex; align-items: center; }
.ov__stat { display: flex; align-items: baseline; gap: 6px; padding: 0 18px; border-left: 1px solid var(--border-hover); }
.ov__stat:first-child { border-left: 0; padding-left: 0; }
.ov__stat b { font-size: 22px; line-height: 1.1; font-weight: 700; color: var(--c); }
.ov__stat span { font-size: 12px; color: var(--text-2); white-space: nowrap; }
.ov__actions { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.ov__actions .el-button + .el-button { margin-left: 0; }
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
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); grid-auto-rows: 1fr; align-content: start; gap: 10px; }
.cards > .q { min-height: min-content; }
.cards > .el-empty { grid-column: 1 / -1; }
.q { position: relative; display: flex; flex-direction: column; padding: 14px 15px 15px 18px; cursor: pointer; overflow: hidden; transition: border-color 0.15s; }
.q:hover { border-color: color-mix(in srgb, var(--c) 40%, var(--border-hover)) !important; }
.q__top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.q__stem { margin: 9px 0; max-height: 46.2px; font-size: 14px; line-height: 1.65; color: var(--text-1); overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; word-break: break-word; }
.q__kps { display: flex; gap: 6px; flex-wrap: wrap; }
.q__foot { display: flex; align-items: center; gap: 8px; margin-top: auto; padding-top: 12px; font-size: 12px; color: var(--text-3); }
.q__src { display: inline-flex; align-items: center; gap: 5px; min-width: 0; flex: 1; }
.q__starico { flex-shrink: 0; color: var(--amber); }
.q__src-t { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.q__act { display: inline-flex; align-items: center; gap: 4px; height: 24px; padding: 0 10px; border: 1px solid var(--border-hover); border-radius: 9999px; background: transparent; font: inherit; font-size: 12px; color: var(--text-2); cursor: pointer; transition: color 0.15s, border-color 0.15s; }
.q__act:hover:not(:disabled) { color: var(--indigo); border-color: var(--indigo); }
.q__act:disabled { opacity: 0.5; cursor: not-allowed; }
.q__act--star { width: 26px; padding: 0; justify-content: center; border-color: transparent; color: var(--amber); }
.q__act--star:hover:not(:disabled) { color: var(--text-3); border-color: transparent; }
.pager { justify-content: center; }

.dt { display: flex; flex-direction: column; gap: 14px; }
.dt__tags, .dt__kps { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.dt__stem { font-size: 16px; line-height: 1.85; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.dt__opts { margin: 0; padding: 0; list-style: none; display: grid; gap: 8px; }
.dt__opts li { display: flex; gap: 10px; padding: 8px 12px; border: 1px solid var(--border-hover); border-radius: 4px; font-size: 14px; line-height: 1.6; color: var(--text-1); }
.dt__opts b { flex-shrink: 0; color: var(--indigo); }
.dt__img { max-width: 100%; border-radius: 4px; }
.dt__img :deep(img) { max-height: 280px; width: auto; max-width: 100%; }
.dt__sep { height: 1px; background: var(--border); }
.dt__reveal { display: inline-flex; align-items: center; justify-content: center; gap: 7px; height: 42px; border: 1px dashed var(--border-strong); border-radius: 4px; background: transparent; font: inherit; font-size: 14px; color: var(--indigo); cursor: pointer; }
.dt__reveal:hover { background: color-mix(in srgb, var(--indigo) 6%, transparent); }
.dt__box { padding: 10px 14px; border-radius: 4px; background: color-mix(in srgb, var(--c) 8%, transparent); border: 1px solid color-mix(in srgb, var(--c) 24%, transparent); }
.dt__box h4 { margin: 0 0 6px; font-size: 13px; font-weight: 700; color: var(--c); }
.dt__txt { font-size: 14px; line-height: 1.85; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.dt__foot { display: flex; justify-content: flex-end; gap: 15px; }
</style>
