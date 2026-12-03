<template>
  <aside class="pr surface">
    <span class="pr__bar" />
    <div class="pr__head">
      <span class="pr__title"><SvgIcon name="sparkle" :size="15" />举一反三</span>
      <span v-if="group" class="wb-muted pr__prog">已答 <b class="wb-mono">{{ answeredCount }}</b> / {{ group.total }}</span>
      <span v-if="group" class="pr__dots" aria-hidden="true"><i v-for="q in group.questions" :key="q.index" :class="results[q.index] ? (results[q.index]?.is_correct ? 'is-ok' : 'is-bad') : ''" /></span>
      <el-button class="wb-sp" size="small" text :disabled="busy" @click="close">收起</el-button>
    </div>

    <el-skeleton v-if="loading" :rows="6" animated />
    <div v-else-if="error" class="pr__empty"><el-empty :description="error" :image-size="70" /></div>

    <template v-else-if="group">
      <div class="wb-muted pr__sub">同一个知识点的新题，答完会一起更新这道错题的掌握度，也会记进你的答题统计。</div>

      <div class="pr__list">
        <section v-for="q in group.questions" :key="q.index" class="pq" :class="{ 'pq--ok': results[q.index]?.is_correct, 'pq--bad': results[q.index] && !results[q.index]?.is_correct }">
          <div class="pq__top">
            <span class="pq__n wb-mono">第 {{ q.index + 1 }} 题</span>
                        <span class="pq__type">{{ typeLabel(q) }}</span>
            <DifficultyBadge :difficulty="q.difficulty" />
            <WbTag v-if="results[q.index]" :color="results[q.index]?.is_correct ? 'var(--green)' : 'var(--amber)'" class="wb-sp">{{ results[q.index]?.is_correct ? '答对了' : '没答对' }}</WbTag>
          </div>
          <div class="pq__stem">{{ q.stem }}</div>

          <template v-if="!results[q.index]">
            <ReviewAnswer :item="q" :disabled="submitting === q.index" @change="bodies[q.index] = $event" />
            <div class="pq__act">
              <el-button type="primary" size="small" :disabled="!bodies[q.index]" :loading="submitting === q.index" @click="submit(q)">
                <template #icon><SvgIcon name="submit_answer" :size="13" /></template>提交答案
              </el-button>
            </div>
          </template>
          <div v-else class="pq__res">
            <ReviewAnswerView :view="results[q.index]!" />
          </div>
        </section>
      </div>

      <!-- 小结：答完一组 / 点收起前都能看到掌握度怎么变了 -->
      <div v-if="answeredCount" class="pr__sum">
        <div class="pr__sum-t">原错题掌握度</div>
        <div class="pr__sum-m">
          <span class="wb-mono wb-muted">{{ Math.round((startMastery ?? 0) * 100) }}%</span>
          <MasteryBar :value="shownMastery" :height="8" />
          <b class="wb-mono" style="color: var(--indigo)">{{ Math.round((endMastery ?? 0) * 100) }}%</b>
        </div>
        <div class="wb-muted pr__sum-s">答对 {{ correctCount }} / {{ answeredCount }} 道<template v-if="allDone"> · 这组练完了，做得不错！</template></div>
      </div>
      <div v-if="allDone" class="pr__foot"><el-button type="primary" :loading="finishing" @click="close"><template #icon><SvgIcon name="check_circle" :size="14" /></template>完成练习</el-button></div>
    </template>
  </aside>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import MasteryBar from '@/components/wrong-book/MasteryBar.vue'
import DifficultyBadge from '@/components/wrong-book/DifficultyBadge.vue'
import ReviewAnswer from '@/components/wrong-book/ReviewAnswer.vue'
import ReviewAnswerView from '@/components/wrong-book/ReviewAnswerView.vue'
import { wrongBookApi, type PracticeAnswerResult, type PracticeGroup, type PracticeQuestion, type ReviewSubmitBody } from '@/api/wrongBook'
import { QUESTION_TYPES } from '@/views/wrong-book/constants'
import '@/views/wrong-book/wrongBook.css'

/** 今日复习页右侧的「举一反三」：一组同知识点新题，一道一道提交，规则判分，提交后才看到答案 */
const props = defineProps<{ recordId: string; studentId?: number }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const loading = ref(true)
const error = ref('')
const group = ref<PracticeGroup | null>(null)
const bodies = reactive<Record<number, ReviewSubmitBody | null>>({})
const results = reactive<Record<number, PracticeAnswerResult | undefined>>({})
const submitting = ref<number | null>(null)
const finishing = ref(false)
const startMastery = ref<number | null>(null)
const endMastery = ref<number | null>(null)
const shownMastery = ref(0)
const startedAt = reactive<Record<number, number>>({})

const MODE_TYPES: Record<string, string> = { single: '单选题', multiple: '多选题', judge: '判断题', blank: '填空题', text: '解答题' }
/** 题型：优先用题目自带的题型，缺失时按作答方式推 */
const typeLabel = (q: PracticeQuestion) => (q.question_type && QUESTION_TYPES[q.question_type]) || MODE_TYPES[q.answer_mode] || '题目'

const answeredCount = computed(() => Object.values(results).filter(Boolean).length)
const correctCount = computed(() => Object.values(results).filter((r) => r?.is_correct).length)
const allDone = computed(() => !!group.value && answeredCount.value >= group.value.total)
const busy = computed(() => submitting.value !== null || finishing.value)

onMounted(async () => {
  try {
    group.value = await wrongBookApi.similarStart(props.recordId, props.studentId)
    group.value.questions.forEach((q) => { startedAt[q.index] = Date.now() })
  } catch (e) {
    // 没有可练的新题等：拦截器会弹提示，这里在面板里也写明原因
    error.value = (e as { response?: { data?: { msg?: string } } })?.response?.data?.msg || '这道题暂时没法举一反三'
  } finally { loading.value = false }
})

async function submit(q: PracticeQuestion) {
  const body = bodies[q.index]
  if (!body || !group.value) return
  submitting.value = q.index
  try {
    const r = await wrongBookApi.similarAnswer(props.recordId, group.value.session_id, { ...body, index: q.index, time_spent_sec: Math.round((Date.now() - (startedAt[q.index] ?? Date.now())) / 1000) }, props.studentId)
    results[q.index] = r
    if (r.mastery_after !== undefined && r.mastery_before !== undefined) {
      if (startMastery.value === null) { startMastery.value = r.mastery_before; shownMastery.value = r.mastery_before }
      endMastery.value = r.mastery_after
      await nextTick()
      requestAnimationFrame(() => { shownMastery.value = r.mastery_after! })
    }
  } catch { /* 拦截器已提示 */ } finally { submitting.value = null }
}

/** 结束这组练习（一道没答就记为放弃）。父组件在「下一题」前也会调用，保证不留进行中的练习 */
async function finish() {
  if (!group.value || finishing.value) return
  finishing.value = true
  try { await wrongBookApi.similarComplete(props.recordId, group.value.session_id, props.studentId) } catch { /* 不影响关闭 */ } finally { finishing.value = false }
}
async function close() { await finish(); emit('close') }
defineExpose({ finish })
</script>

<style scoped>
.pr { position: relative; display: flex; flex-direction: column; min-height: 0; max-height: 100%; padding: 16px 16px 16px; overflow: hidden; }
.pr__bar { position: absolute; left: 0; right: 0; top: 0; height: 3px; background: var(--purple); border-radius: 4px 4px 0 0; }
.pr__head { display: flex; align-items: center; gap: 10px; padding-bottom: 12px; border-bottom: 1px solid color-mix(in srgb, var(--text-3) 30%, transparent); }
.pr__title { display: inline-flex; align-items: center; gap: 6px; font-size: 15px; font-weight: 700; color: var(--text-1); }
.pr__prog { font-size: 12.5px; }
.pr__dots { display: inline-flex; gap: 4px; }
.pr__dots i { width: 14px; height: 6px; border-radius: 3px; background: color-mix(in srgb, var(--text-3) 35%, transparent); }
.pr__dots i.is-ok { background: var(--green); }
.pr__dots i.is-bad { background: var(--amber); }
.pr__sub { margin-top: 10px; font-size: 12.5px; line-height: 1.6; }
.pr__empty { padding: 20px 0; }
.pr__list { flex: 1 1 auto; min-height: 0; display: flex; flex-direction: column; gap: 14px; margin-top: 12px; padding: 2px 4px 4px 0; overflow-y: auto; }   /* 题目在这里滚动，标题和小结固定 */

/* 每道题一张卡片：整圈边框 + 圆角，不用色条和阴影；状态只改边框和小标签的颜色。
   flex-shrink: 0 很关键——列表是纵向 flex 容器，不写的话卡片会被压扁、内容被 overflow 裁掉（题目展示不全） */
.pq { --opt-bg: var(--bg-surface); --ans-bg: var(--bg-surface); --pq-c: var(--purple);
  flex-shrink: 0; padding: 14px 14px 14px; border-radius: 10px; background: var(--bg-muted); border: 1px solid color-mix(in srgb, var(--text-3) 35%, transparent); }
.pq--ok { --pq-c: var(--green); border-color: color-mix(in srgb, var(--green) 50%, transparent); }
.pq--bad { --pq-c: var(--amber); border-color: color-mix(in srgb, var(--amber) 50%, transparent); }
.pq__top { display: flex; align-items: center; gap: 8px; }
.pq__n { display: inline-flex; align-items: center; height: 22px; padding: 0 10px; border-radius: 11px; font-size: 12px; font-weight: 700; color: var(--pq-c); background: color-mix(in srgb, var(--pq-c) 14%, transparent); }
.pq__type { display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; height: 22px; padding: 0 10px; border-radius: 11px; font-size: 12px; font-weight: 500; color: var(--text-2); background: color-mix(in srgb, var(--text-3) 18%, transparent); border: 1px solid color-mix(in srgb, var(--text-3) 35%, transparent); }
.pq__stem { margin-top: 10px; font-size: 15px; line-height: 1.8; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.pq__act { display: flex; justify-content: flex-end; margin-top: 12px; }
.pq__res { margin-top: 12px; }

.pr__sum { flex-shrink: 0; margin-top: 12px; padding: 10px 12px; border-radius: 8px; background: color-mix(in srgb, var(--indigo) 9%, transparent); border: 1px solid color-mix(in srgb, var(--indigo) 35%, transparent); }
.pr__sum-t { font-size: 13px; font-weight: 700; color: var(--text-1); }
.pr__sum-m { display: flex; align-items: center; gap: 12px; margin-top: 8px; }
.pr__sum-s { margin-top: 6px; font-size: 12.5px; }
.pr__foot { flex-shrink: 0; display: flex; justify-content: flex-end; margin-top: 12px; }
</style>
<style scoped>
@media (max-width: 1100px) { .pr { max-height: none; } .pr__list { overflow: visible; } }
</style>
