<template>
  <div class="page-root wb-stack">
    <div class="chk-topbar">
      <el-button class="btn-back" @click="router.push('/training')"><SvgIcon name="arrow_left" :size="14" style="margin-right: 6px" />返回</el-button>
    </div>

    <div class="surface wb-pad fv__head">
      <div>
        <h1 class="fv__h1"><SvgIcon name="star_fill" :size="18" class="fv__star" />收藏夹</h1>
        <p class="fv__p">收藏夹 → 单元 → 知识点。点任意一行，从该范围里收藏的题开始训练。</p>
      </div>
      <div class="fv__r">
        <WbSeg v-model="subject" :options="SUBJECTS.map((s) => ({ label: s.name, value: s.code }))" />
        <span v-if="gradeText" class="wb-muted fv__gs">{{ gradeText }}</span>
      </div>
    </div>

    <div v-if="loading" class="surface wb-pad"><el-skeleton :rows="4" animated /></div>
    <div v-else-if="loadFailed" class="surface wb-pad fv__empty"><span class="wb-muted">加载失败</span><button type="button" class="wb-link" @click="load">重试</button></div>
    <div v-else-if="outline && !outline.tree.count" class="surface wb-pad fv__empty"><SvgIcon name="star" :size="22" /><span class="wb-muted">还没有收藏题。训练时点题目右上角的星星，就会收藏到这里。</span></div>

    <section v-else-if="outline" class="surface fv__tree">
      <!-- 收藏夹（根） -->
      <div class="row row--root" @click="start(outline.tree.count)">
        <button type="button" class="row__tg" :aria-label="closed.root ? '展开' : '收起'" @click.stop="toggle('root')"><SvgIcon name="chevron_down" :size="15" :class="{ 'is-closed': closed.root }" /></button>
        <SvgIcon name="folder" :size="16" class="row__ic" />
        <b class="row__n">全部收藏</b>
        <span class="wb-sp" /><span class="row__c wb-mono">{{ outline.tree.count }} 题</span><span class="row__go">训练 ›</span>
      </div>
      <template v-if="!closed.root">
        <template v-for="ch in outline.tree.chapters.filter((c) => c.count > 0)" :key="ch.id">
          <div class="row row--ch" @click="start(ch.count, { chapter_id: ch.id })">
            <button type="button" class="row__tg" @click.stop="toggle(key(ch.id))"><SvgIcon name="chevron_down" :size="15" :class="{ 'is-closed': closed[key(ch.id)] }" /></button>
            <span class="row__dot" />
            <span class="row__n">{{ ch.name }}</span>
            <span class="wb-sp" /><span class="row__c wb-mono">{{ ch.count }} 题</span><span class="row__go">训练 ›</span>
          </div>
          <div v-for="p in closed[key(ch.id)] ? [] : ch.points.filter((x) => x.count > 0)" :key="p.id" class="row row--pt" @click="start(p.count, { knowledge_point_id: p.id })">
            <span class="row__n">{{ p.name }}</span>
            <span class="wb-sp" /><span class="row__c wb-mono">{{ p.count }} 题</span><span class="row__go">训练 ›</span>
          </div>
        </template>
      </template>
    </section>

    <GradeSemesterDrawer v-model="showProfile" :required="requiredProfile" :grade-options="outline?.grade_options ?? []" :semester-options="outline?.semester_options ?? []"
      :grade="outline?.grade?.code" :semester="outline?.semester?.code" @saved="load" @cancel="cancelProfile" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import GradeSemesterDrawer from '@/components/training/GradeSemesterDrawer.vue'
import { favoriteApi, trainingApi, type FavoritesOutline } from '@/api/learning'
import { useTrainingStore } from '@/stores/training'
import { SUBJECTS } from './constants'
import '@/views/wrong-book/wrongBook.css'

const route = useRoute(), router = useRouter(), store = useTrainingStore()
const subject = ref(String(route.query.subject || 'MATH'))
const outline = ref<FavoritesOutline | null>(null)
const loading = ref(true), loadFailed = ref(false), creating = ref(false)
const closed = ref<Record<string, boolean>>({})
const showProfile = ref(false), requiredProfile = ref(false)
const gradeText = computed(() => (outline.value?.grade && outline.value?.semester ? `${outline.value.grade.name} · ${outline.value.semester.name}` : ''))
const key = (chapterId: number) => `ch-${chapterId}`
const toggle = (k: string) => { closed.value = { ...closed.value, [k]: !closed.value[k] } }

async function load() {
  loading.value = true; loadFailed.value = false
  try {
    outline.value = await favoriteApi.outline(subject.value)
    if (outline.value.need_profile) { requiredProfile.value = true; showProfile.value = true }
  } catch { loadFailed.value = true } finally { loading.value = false }
}
function cancelProfile() { if (requiredProfile.value) router.push('/training') }
watch(subject, () => { closed.value = {}; load() })
onMounted(load)

async function start(count: number, scope: { chapter_id?: number; knowledge_point_id?: number } = {}) {
  if (creating.value) return
  if (count <= 0) { ElMessage.info('暂无收藏题目'); return }
  creating.value = true
  try {
    const resp = await trainingApi.createSession({ training_dimension: 'FAVORITES', subject_code: subject.value, ...scope })
    store.initSession(resp, subject.value)
    router.push('/training/session')
  } catch { /* 原因已由请求层弹出 */ } finally { creating.value = false }
}
</script>

<style scoped>
.fv__head { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.fv__h1 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 16px; font-weight: 700; color: var(--text-1); }
.fv__star { color: var(--amber); }
.fv__p { margin: 4px 0 0; font-size: 12.5px; color: var(--text-2); }
.fv__r { display: flex; align-items: center; gap: 12px; }
.fv__gs { font-size: 12.5px; }
.fv__empty { display: flex; align-items: center; justify-content: center; gap: 10px; padding: 48px 0; color: var(--text-3); }
.fv__tree { padding: 6px 0; }
.row { display: flex; align-items: center; gap: 10px; min-height: 42px; padding: 0 18px; cursor: pointer; transition: background 0.15s; }
.row:hover { background: var(--row-hover, color-mix(in srgb, var(--indigo) 5%, transparent)); }
.row:hover .row__go { opacity: 1; }
.row--root { min-height: 46px; border-bottom: 1px solid var(--border); }
.row--ch { padding-left: 36px; }
.row--pt { padding-left: 76px; min-height: 38px; font-size: 13px; }
.row__tg { display: grid; place-items: center; width: 22px; height: 22px; padding: 0; border: 0; border-radius: 4px; background: transparent; color: var(--text-3); cursor: pointer; }
.row__tg:hover { color: var(--text-1); background: color-mix(in srgb, var(--text-3) 14%, transparent); }
.row__tg :deep(.svg-icon.is-closed) { transform: rotate(-90deg); }
.row__tg :deep(.svg-icon) { transition: transform 0.15s; }
.row__ic { color: var(--amber); }
.row__dot { width: 6px; height: 6px; border-radius: 50%; background: var(--teal); }
.row__n { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-1); }
.row--root .row__n { font-size: 14.5px; }
.row__c { flex-shrink: 0; font-size: 12.5px; color: var(--text-2); }
.row__go { flex-shrink: 0; width: 44px; text-align: right; font-size: 12.5px; font-weight: 600; color: var(--indigo); opacity: 0; transition: opacity 0.15s; }
</style>
