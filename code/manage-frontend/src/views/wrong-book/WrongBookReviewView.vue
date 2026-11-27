<template>
  <div class="page-root wb-stack">
    <StudentPickerBar @change="load" />

    <div class="wb-row wb-wrap rv-head">
      <div>
        <WbTitle icon="slot_review" page>今日复习</WbTitle>
        <div class="wb-page-sub">先自己想一想，再对答案；做对进下一轮，做错回到第 1 轮。</div>
      </div>
      <template v-if="queue.length && !done">
        <div class="rv-seg wb-sp"><i v-for="k in totalCount" :key="k" :class="{ d: k <= reviewed, c: k === reviewed + 1 }" /></div>
        <span class="wb-mono wb-muted">第 {{ reviewed + 1 }} / {{ totalCount }} 题</span>
      </template>
    </div>

    <div v-if="loading" class="surface wb-pad rv-card"><el-skeleton :rows="5" animated /></div>

    <div v-else-if="!queue.length && !done" class="surface wb-pad rv-card rv-center">
      <el-empty description="今天没有要复习的题，真棒！" :image-size="90">
        <el-button type="primary" @click="router.push('/wrong-book/mine')">去我的错题本</el-button>
      </el-empty>
    </div>

    <div v-else-if="done" class="surface wb-pad rv-card rv-center">
      <el-result icon="success" title="今日复习完成" :sub-title="`本次复习 ${reviewed} 道，做对 ${correct} 道`">
        <template #extra><el-button type="primary" @click="router.push('/wrong-book/mine')">回到我的错题本</el-button></template>
      </el-result>
    </div>

    <div v-else class="surface wb-pad rv-card" :style="{ '--c': powerColor(cur.power) }">
      <span class="rv-top" />
      <div class="wb-row wb-wrap">
        <WbTag>{{ cur.subject }}</WbTag>
        <WbTag v-for="k in cur.knowledge_points.slice(0, 3)" :key="k.id" color="var(--indigo)">{{ k.name }}</WbTag>
        <WbTag v-if="cur.power" :color="powerColor(cur.power)"><SvgIcon :name="POWER_ICONS[cur.power]" :size="12" />{{ POWER_NAMES[cur.power] }}</WbTag>
        <span class="wb-sp wb-row" style="gap: 8px">
          <span class="wb-muted" style="font-size: 12px">第 <b class="wb-round-n" :style="{ '--c': cur.overdue_days > 0 ? 'var(--red)' : 'var(--amber)' }">{{ cur.review_stage }}</b> 轮复习</span>
          <ReviewLadder :stage="cur.review_stage" :overdue="cur.overdue_days > 0" />
        </span>
      </div>
      <div v-if="cur.teacher_note" class="wb-callout" style="--c: var(--amber); margin-top: 12px"><b>★ 老师说</b><span>{{ cur.teacher_note }}</span></div>

      <div class="rv-stem">{{ cur.stem }}</div>
      <el-image v-if="cur.image" :src="cur.image" :preview-src-list="[cur.image]" fit="contain" class="rv-img" />

      <div v-if="!revealed" class="wb-row" style="margin-top: 18px">
        <el-button type="primary" @click="revealed = true">看答案</el-button>
        <span class="wb-muted" style="font-size: 12.5px">想不出来也可以直接看，别着急。</span>
      </div>

      <template v-else>
        <div style="margin-top: 16px">
          <AiSolutionCard v-if="cur.ai_solution" :solution="cur.ai_solution" />
          <div v-else-if="cur.correct_answer" class="rv-answer"><span>参考答案</span>{{ cur.correct_answer }}</div>
          <div v-else class="rv-answer rv-answer--muted">这道题没有保存参考答案，可以在「我的错题本」里查看详情。</div>
        </div>

        <template v-if="!feedback">
          <div class="wb-muted" style="margin-top: 16px">这道题你做得怎么样？</div>
          <div class="rate">
            <button type="button" class="rate__btn" style="--c: var(--green)" :disabled="submitting" @click="submit('correct')">做对了<small>进入下一轮</small></button>
            <button type="button" class="rate__btn" style="--c: var(--amber)" :disabled="submitting" @click="submit('wrong')">做错了<small>回到第 1 轮</small></button>
            <button type="button" class="rate__btn" style="--c: var(--text-2)" :disabled="submitting" @click="submit('unknown')">不会做<small>回到第 1 轮</small></button>
          </div>
        </template>

        <div v-else class="rv-fb" :class="{ 'rv-fb--ok': lastResult === 'correct' }">
          <div class="rv-fb__t">{{ feedbackTitle }}</div>
          <div class="rv-fb__m">
            <span class="wb-mono wb-muted">{{ Math.round(feedback.mastery_before * 100) }}%</span>
            <MasteryBar :value="shownMastery" :height="8" />
            <b class="wb-mono" :style="{ color: lastResult === 'correct' ? 'var(--green)' : 'var(--amber)' }">{{ Math.round(feedback.mastery_after * 100) }}%</b>
          </div>
          <div class="wb-muted rv-fb__s">{{ feedback.status === 'mastered' ? '这道题已经攻克啦 🎉' : feedback.mastery_text }}<template v-if="feedback.next_review_at && feedback.status !== 'mastered'"> · 下次复习：{{ dayjs(feedback.next_review_at).format('M 月 D 日') }}</template></div>
          <el-button type="primary" style="margin-top: 12px" @click="next">{{ queue.length > 1 ? '下一题' : '完成' }}</el-button>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import dayjs from 'dayjs'
import StudentPickerBar from '@/components/StudentPickerBar.vue'
import AiSolutionCard from '@/components/AiSolutionCard.vue'
import WbTitle from '@/components/wrong-book/WbTitle.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import MasteryBar from '@/components/wrong-book/MasteryBar.vue'
import ReviewLadder from '@/components/wrong-book/ReviewLadder.vue'
import { wrongBookApi, type ReviewItem, type ReviewResult } from '@/api/wrongBook'
import { useActingStudentStore } from '@/stores/actingStudent'
import { POWER_ICONS, POWER_NAMES, powerColor } from './constants'
import './wrongBook.css'

const router = useRouter()
const acting = useActingStudentStore()

const loading = ref(true)
const queue = ref<ReviewItem[]>([])
const reviewed = ref(0)
const correct = ref(0)
const done = ref(false)
const revealed = ref(false)
const submitting = ref(false)
const feedback = ref<ReviewResult | null>(null)
const lastResult = ref<'correct' | 'wrong' | 'unknown'>('correct')
const shownMastery = ref(0)     // 掌握度条从「复习前」长到「复习后」

const cur = computed(() => queue.value[0])
const totalCount = computed(() => Math.min(reviewed.value + queue.value.length, 30))
const feedbackTitle = computed(() => lastResult.value === 'correct' ? '做得好！这道题往前走了一步'
  : lastResult.value === 'wrong' ? '没关系，错的地方正好是要补的地方' : '不会也没关系，看过解答就是进步')

async function load() {
  if (!acting.currentId) return
  loading.value = true
  done.value = false
  reviewed.value = 0
  correct.value = 0
  try {
    queue.value = (await wrongBookApi.reviewToday({ student_id: acting.studentParam })).items
    revealed.value = false
    feedback.value = null
  } finally { loading.value = false }
}

async function submit(result: 'correct' | 'wrong' | 'unknown') {
  submitting.value = true
  try {
    const r = await wrongBookApi.submitReview(cur.value.id, result, acting.studentParam)
    lastResult.value = result
    shownMastery.value = r.mastery_before
    feedback.value = r
    reviewed.value++
    if (result === 'correct') correct.value++
    await nextTick()
    requestAnimationFrame(() => { shownMastery.value = r.mastery_after })
  } catch { /* 拦截器已提示 */ } finally { submitting.value = false }
}

function next() {
  queue.value = queue.value.slice(1)
  revealed.value = false
  feedback.value = null
  if (!queue.value.length) done.value = true
}

onMounted(load)
</script>

<style scoped>
.rv-head { flex-shrink: 0; }
.rv-seg { display: flex; gap: 4px; flex: 1; max-width: 480px; }
.rv-seg i { flex: 1; height: 4px; border-radius: 2px; background: color-mix(in srgb, var(--text-3) 28%, transparent); }
.rv-seg i.d { background: var(--indigo); }
.rv-seg i.c { background: var(--amber); }

.rv-card { position: relative; width: 100%; max-width: 760px; margin: 0 auto; overflow: hidden; }
.rv-center { text-align: center; }
.rv-top { position: absolute; left: 0; right: 0; top: 0; height: 3px; background: var(--c); border-radius: 4px 4px 0 0; }
.rv-stem { margin: 14px 0 4px; font-size: 17px; line-height: 1.85; color: var(--text-1); white-space: pre-wrap; }
.rv-img { width: 100%; max-height: 360px; margin-top: 10px; border-radius: 4px; }
.rv-answer { padding: 10px 12px; border-radius: 4px; font-size: 14px; color: var(--text-1); white-space: pre-wrap; background: var(--bg-muted); }
.rv-answer span { margin-right: 8px; font-size: 12px; font-weight: 600; color: var(--text-2); }
.rv-answer--muted { color: var(--text-3); font-size: 13px; }

/* 自评：给学生点的选择块（比 30px 按钮大，4px 圆角，语义色） */
.rate { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 14px; }
.rate__btn { padding: 14px 10px; border-radius: 4px; font: inherit; font-size: 15px; font-weight: 700; cursor: pointer; color: var(--c);
  border: 1px solid color-mix(in srgb, var(--c) 36%, transparent); background: color-mix(in srgb, var(--c) 9%, transparent); transition: background 0.15s, border-color 0.15s; }
.rate__btn small { display: block; margin-top: 3px; font-size: 12px; font-weight: 400; color: var(--text-2); }
.rate__btn:hover:not(:disabled) { background: color-mix(in srgb, var(--c) 18%, transparent); border-color: var(--c); }
.rate__btn:disabled { opacity: 0.5; cursor: not-allowed; }

.rv-fb { margin-top: 10px; padding: 10px 12px; border-radius: 4px; background: color-mix(in srgb, var(--amber) 9%, transparent); border: 1px solid color-mix(in srgb, var(--amber) 28%, transparent); }
.rv-fb--ok { background: color-mix(in srgb, var(--green) 9%, transparent); border-color: color-mix(in srgb, var(--green) 28%, transparent); }
.rv-fb__t { font-size: 14px; font-weight: 700; color: var(--text-1); }
.rv-fb__m { display: flex; align-items: center; gap: 12px; margin-top: 10px; }
.rv-fb__s { margin-top: 8px; font-size: 12.5px; }

@media (max-width: 860px) { .rate { grid-template-columns: 1fr; } }
</style>
