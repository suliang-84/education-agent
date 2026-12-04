<template>
  <div class="page-root wb-stack">
    <!-- 头部：标题 + 学科切换 -->
    <div class="surface wb-pad th">
      <div class="th__top">
        <div class="th__who">
          <h1 class="th__h1">个性化训练</h1>
          <p class="th__p">选一个学科和训练方式，AI 会借助你的五力强项，一步步帮你补上薄弱环节。</p>
        </div>
        <WbSeg v-model="subject" :options="SUBJECTS.map((s) => ({ label: s.name, value: s.code }))" />
      </div>
      <div class="th__stats">
        <div class="th__stat" style="--c: var(--red)"><b class="wb-mono">{{ wrongCount }}</b><span>道待攻克的错题</span></div>
        <div class="th__stat" style="--c: var(--amber)"><b class="wb-mono">{{ favCount }}</b><span>道收藏的题</span></div>
      </div>
    </div>

    <!-- 训练方式 -->
    <div class="cards">
      <article v-for="d in DIMENSIONS" :key="d.key" class="surface dim" :class="{ 'is-busy': creating }" :style="{ '--c': d.color }" tabindex="0" @click="start(d.key)" @keydown.enter="start(d.key)">
        <span class="wb-stripe" />
        <SvgIcon :name="d.icon" :size="210" class="dim__bg" aria-hidden="true" />
        <div class="dim__icon"><SvgIcon :name="d.icon" :size="22" /></div>
        <div class="dim__body">
          <h3 class="dim__name">{{ d.title }}</h3>
          <p class="dim__desc">{{ d.desc }}</p>
        </div>
        <div class="dim__foot">
          <WbTag v-if="d.key === 'ERROR_QUESTIONS' && wrongCount" color="var(--red)">待攻克 {{ wrongCount }} 道</WbTag>
          <WbTag v-else-if="d.key === 'FAVORITES' && favCount" color="var(--amber)">收藏 {{ favCount }} 道</WbTag>
          <span class="dim__go">{{ creating && busyKey === d.key ? '正在出题…' : '开始 ›' }}</span>
        </div>
      </article>
    </div>

    <GradeSemesterDrawer v-model="showProfile" :grade-options="profile.grade" :semester-options="profile.semester" @saved="onProfileSaved" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import WbSeg from '@/components/wrong-book/WbSeg.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import GradeSemesterDrawer from '@/components/training/GradeSemesterDrawer.vue'
import { favoriteApi, knowledgeApi, trainingApi, type TrainingDimension } from '@/api/learning'
import { useTrainingStore } from '@/stores/training'
import { DIMENSIONS, SUBJECTS } from './constants'
import '@/views/wrong-book/wrongBook.css'

const router = useRouter()
const store = useTrainingStore()
const subject = ref<string>((() => { try { return localStorage.getItem('mesh-training-subject') || 'MATH' } catch { return 'MATH' } })())
const wrongCount = ref(0), favCount = ref(0)
const creating = ref(false), busyKey = ref<TrainingDimension | null>(null)
const showProfile = ref(false)
const profile = ref<{ grade: { code: string; name: string }[]; semester: { code: string; name: string }[] }>({ grade: [], semester: [] })
let pending: TrainingDimension = 'RANDOM'

async function refresh() {
  try { wrongCount.value = (await trainingApi.wrongSummary(subject.value)).subjects.find((s) => s.subject_code === subject.value)?.pending_count ?? 0 } catch { wrongCount.value = 0 }
  try { favCount.value = (await favoriteApi.count(subject.value)).count } catch { favCount.value = 0 }
}
watch(subject, (v) => { try { localStorage.setItem('mesh-training-subject', v) } catch { /* ignore */ } refresh() })
onMounted(refresh)

async function start(dim: TrainingDimension) {
  if (creating.value) return
  if (dim === 'ERROR_QUESTIONS') { router.push('/wrong-book/mine'); return }              // 错题集：网页端已有「我的错题本」
  if (dim === 'FAVORITES') { router.push({ path: '/training/favorites', query: { subject: subject.value } }); return }
  if (dim === 'KNOWLEDGE_POINT' || dim === 'UNIT') { router.push({ path: '/training/scope', query: { subject: subject.value, mode: dim === 'UNIT' ? 'unit' : 'point' } }); return }
  pending = dim
  try {                                                                                  // 随机 / 智能：范围是当前学期，缺年级学期先补
    const o = await knowledgeApi.outline(subject.value)
    if (o.need_profile) { profile.value = { grade: o.grade_options, semester: o.semester_options }; showProfile.value = true; return }
  } catch { /* 查询失败不阻断，由创建接口自行校验 */ }
  await create(dim)
}
const onProfileSaved = () => create(pending)

async function create(dim: TrainingDimension) {
  creating.value = true; busyKey.value = dim
  try {
    const resp = await trainingApi.createSession({ training_dimension: dim, subject_code: subject.value })
    store.initSession(resp, subject.value)
    router.push('/training/session')
  } catch { /* 原因（如「当前学期暂无题目」）已由请求层弹出 */ } finally { creating.value = false; busyKey.value = null }
}
</script>

<style scoped>
.th__top { display: flex; align-items: center; gap: 20px; flex-wrap: wrap; }
.th__who { flex: 1 1 280px; min-width: 0; }
.th__h1 { margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-1); }
.th__p { margin: 3px 0 0; font-size: 12.5px; color: var(--text-2); }
.th__stats { display: flex; gap: 0; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border); }
.th__stat { display: flex; align-items: baseline; gap: 6px; padding: 0 22px; border-left: 1px solid var(--border-hover); }
.th__stat:first-child { padding-left: 0; border-left: 0; }
.th__stat b { font-size: 22px; line-height: 1.1; font-weight: 700; color: var(--c); }
.th__stat span { font-size: 12px; color: var(--text-2); }

.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 10px; }
.dim { position: relative; display: flex; flex-direction: column; gap: 12px; padding: 16px 16px 14px 20px; cursor: pointer; overflow: hidden; transition: border-color 0.15s; outline: none; }
.dim:hover, .dim:focus-visible { border-color: color-mix(in srgb, var(--c) 45%, var(--border-hover)) !important; }
.dim.is-busy { cursor: progress; }
.dim__bg { position: absolute; right: -48px; bottom: -52px; z-index: 0; color: var(--c); opacity: 0.14; pointer-events: none;
  /* 只露出图标的左上部分（右下被卡片边缘裁掉），并沿对角线向右下慢慢淡出 */
  -webkit-mask-image: linear-gradient(135deg, #000 6%, transparent 70%); mask-image: linear-gradient(135deg, #000 6%, transparent 70%); transition: opacity 0.2s, transform 0.3s; }
.dim:hover .dim__bg { opacity: 0.24; transform: translate(-4px, -4px); }
.dim > :not(.dim__bg):not(.wb-stripe) { position: relative; z-index: 1; }
.dim__icon { display: grid; place-items: center; width: 40px; height: 40px; border-radius: 6px; color: var(--c); background: color-mix(in srgb, var(--c) 12%, transparent); border: 1px solid color-mix(in srgb, var(--c) 28%, transparent); }
.dim__name { margin: 0; font-size: 15.5px; font-weight: 700; color: var(--text-1); }
.dim__desc { margin: 5px 0 0; font-size: 13px; line-height: 1.7; color: var(--text-2); }
.dim__foot { display: flex; align-items: center; gap: 8px; margin-top: auto; }
.dim__go { margin-left: auto; font-size: 12.5px; font-weight: 600; color: var(--c); }
</style>
