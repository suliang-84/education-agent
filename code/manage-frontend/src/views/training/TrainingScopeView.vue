<template>
  <div class="page-root wb-stack">
    <div class="chk-topbar">
      <el-button class="btn-back" @click="router.push('/training')"><SvgIcon name="arrow_left" :size="14" style="margin-right: 6px" />返回</el-button>
    </div>

    <div class="surface wb-pad sc__head">
      <div>
        <h1 class="sc__h1">{{ unitMode ? '选择单元' : '选择知识点' }}<WbTag :color="subj.color" dot style="margin-left: 10px">{{ subj.name }}</WbTag></h1>
        <p class="sc__p">{{ unitMode ? '点一个单元，从该单元所有知识点的题目里抽题' : '点一个知识点，从它的已启用题目里按题型 / 难度比例抽题' }}</p>
      </div>
      <div class="sc__gs">
        <span v-if="gradeText" class="wb-muted">当前：<b class="sc__gs-v">{{ gradeText }}</b></span>
        <button v-if="outline" type="button" class="wb-link" @click="openProfile(false)">修改</button>
      </div>
    </div>

    <div v-if="loading" class="surface wb-pad"><el-skeleton :rows="5" animated /></div>
    <div v-else-if="loadFailed" class="surface wb-pad sc__empty"><span class="wb-muted">加载失败</span><button type="button" class="wb-link" @click="load">重试</button></div>
    <div v-else-if="outline && !outline.chapters.length" class="surface wb-pad sc__empty"><span class="wb-muted">当前学期还没有可以训练的内容</span></div>

    <template v-else-if="outline">
      <section v-for="ch in outline.chapters" :key="ch.id" class="surface sc__ch" :style="{ '--c': subj.color }">
        <header class="sc__chh" :class="{ 'is-link': unitMode }" @click="unitMode ? startChapter(ch) : toggle(ch.id)">
          <span class="sc__bar" />
          <b class="sc__chn">{{ ch.name }}</b>
          <span class="wb-muted sc__cnt">{{ ch.question_count }} 题</span>
          <span class="wb-sp" />
          <template v-if="unitMode"><span class="sc__go">{{ creating ? '出题中…' : '开始训练 ›' }}</span></template>
          <SvgIcon v-else name="chevron_down" :size="16" class="sc__arrow" :class="{ 'is-closed': collapsed[ch.id] }" />
        </header>
        <div v-if="!unitMode && !collapsed[ch.id]" class="sc__pts">
          <button v-for="p in ch.points" :key="p.id" type="button" class="pt" :class="{ 'is-empty': !p.question_count }" :disabled="creating" @click="startPoint(p)">
            <span class="pt__n">{{ p.name }}</span>
            <span class="pt__c wb-mono">{{ p.question_count }} 题</span>
          </button>
        </div>
      </section>
    </template>

    <GradeSemesterDrawer v-model="showProfile" :required="requiredProfile" :grade-options="outline?.grade_options ?? []" :semester-options="outline?.semester_options ?? []"
      :grade="outline?.grade?.code" :semester="outline?.semester?.code" @saved="load" @cancel="cancelProfile" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import WbTag from '@/components/wrong-book/WbTag.vue'
import GradeSemesterDrawer from '@/components/training/GradeSemesterDrawer.vue'
import { knowledgeApi, trainingApi, type Outline, type OutlineChapter, type OutlinePoint } from '@/api/learning'
import { useTrainingStore } from '@/stores/training'
import { SUBJECTS } from './constants'
import '@/views/wrong-book/wrongBook.css'

const route = useRoute(), router = useRouter(), store = useTrainingStore()
const subjectCode = String(route.query.subject || 'MATH')
const unitMode = route.query.mode === 'unit'
const subj = SUBJECTS.find((s) => s.code === subjectCode) ?? SUBJECTS[0]
const outline = ref<Outline | null>(null)
const loading = ref(true), loadFailed = ref(false), creating = ref(false)
const collapsed = ref<Record<number, boolean>>({})
const showProfile = ref(false), requiredProfile = ref(false)
const gradeText = computed(() => (outline.value?.grade && outline.value?.semester ? `${outline.value.grade.name} · ${outline.value.semester.name}` : ''))

async function load() {
  loading.value = true; loadFailed.value = false
  try {
    outline.value = await knowledgeApi.outline(subjectCode)
    if (outline.value.need_profile) openProfile(true)
  } catch { loadFailed.value = true } finally { loading.value = false }
}
function openProfile(required: boolean) { requiredProfile.value = required; showProfile.value = true }
function cancelProfile() { if (requiredProfile.value) router.push('/training') }      // 没有年级学期就列不出内容，取消即返回
const toggle = (id: number) => { collapsed.value = { ...collapsed.value, [id]: !collapsed.value[id] } }

const startPoint = (p: OutlinePoint) => start(p.question_count, '该知识点暂无题目', { training_dimension: 'KNOWLEDGE_POINT', knowledge_point_id: p.id })
const startChapter = (ch: OutlineChapter) => start(ch.question_count, '该单元暂无题目', { training_dimension: 'UNIT', chapter_id: ch.id })
async function start(count: number, emptyTip: string, scope: { training_dimension: 'KNOWLEDGE_POINT' | 'UNIT'; knowledge_point_id?: number; chapter_id?: number }) {
  if (creating.value) return
  if (count <= 0) { ElMessage.info(emptyTip); return }
  creating.value = true
  try {
    const resp = await trainingApi.createSession({ ...scope, subject_code: subjectCode })
    store.initSession(resp, subjectCode)
    router.push('/training/session')
  } catch { /* 原因已由请求层弹出 */ } finally { creating.value = false }
}
onMounted(load)
</script>

<style scoped>
.sc__head { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.sc__h1 { display: flex; align-items: center; margin: 0; font-size: 16px; font-weight: 700; color: var(--text-1); }
.sc__p { margin: 4px 0 0; font-size: 12.5px; color: var(--text-2); }
.sc__gs { display: flex; align-items: center; gap: 10px; font-size: 13px; }
.sc__gs-v { color: var(--text-1); }
.sc__empty { display: flex; align-items: center; justify-content: center; gap: 12px; padding: 40px 0; }
.sc__ch { padding: 0; overflow: hidden; }
.sc__chh { display: flex; align-items: center; gap: 10px; padding: 14px 18px; cursor: pointer; }
.sc__chh.is-link:hover .sc__go { text-decoration: underline; }
.sc__bar { width: 3px; height: 15px; border-radius: 2px; background: var(--c); }
.sc__chn { font-size: 14.5px; color: var(--text-1); }
.sc__cnt { font-size: 12.5px; }
.sc__go { font-size: 12.5px; font-weight: 600; color: var(--c); }
.sc__arrow { color: var(--text-3); transition: transform 0.15s; }
.sc__arrow.is-closed { transform: rotate(-90deg); }
.sc__pts { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 8px; padding: 0 18px 16px; }
.pt { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 12px; border: 1px solid var(--border-hover); border-radius: 4px; background: var(--bg-surface); font: inherit; font-size: 13.5px; color: var(--text-1); text-align: left; cursor: pointer; transition: border-color 0.15s, color 0.15s; }
.pt:hover:not(:disabled) { border-color: var(--c); color: var(--c); }
.pt.is-empty { color: var(--text-3); cursor: not-allowed; }
.pt:disabled { cursor: progress; }
.pt__n { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pt__c { flex-shrink: 0; font-size: 12px; color: var(--text-3); }
</style>
