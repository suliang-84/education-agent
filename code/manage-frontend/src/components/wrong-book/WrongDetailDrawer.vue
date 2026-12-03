<template>
  <AppDrawer :model-value="modelValue" size="640px" title="错题详情" icon="drawer_wrong" @update:model-value="emit('update:modelValue', $event)">
    <div v-if="detail" class="wd__body">
      <!-- 头部（固定）：这是什么题、现在是什么状态 -->
      <header class="wd__head">
        <div v-if="detail.teacher_flag" class="wb-row wb-wrap">
          <WbTag v-if="detail.teacher_flag" color="var(--amber)">★ 老师重点</WbTag>
        </div>

        <div v-if="detail.teacher_note" class="wb-callout wd__teacher" style="--c: var(--amber)"><b>★ 老师说</b><span>{{ detail.teacher_note }}</span></div>

        <h3 class="wd__stem" :class="{ 'is-clamp': !stemOpen && longStem }">{{ detail.stem }}</h3>
        <button v-if="longStem" type="button" class="wd__more" @click="stemOpen = !stemOpen">{{ stemOpen ? '收起题干' : '展开全部题干' }}</button>
        <ol v-if="detail.options?.length" class="wd__opts">
          <li v-for="o in detail.options" :key="o.key"><b class="wb-mono">{{ o.key }}</b><span>{{ o.text }}</span></li>
        </ol>
        <QuestionFigure :figure="detail.figure" hide-failed />
        <el-image v-if="detail.image" :src="detail.image" :preview-src-list="[detail.image]" fit="contain" class="wd__img" />

        <div class="wb-row wb-wrap wd__tags">
          <WbTag :color="state.color" dot>{{ state.text }}</WbTag>
          <WbTag>{{ detail.subject }}</WbTag>
          <WbTag v-if="detail.question_type && QUESTION_TYPES[detail.question_type.toUpperCase()]">{{ QUESTION_TYPES[detail.question_type.toUpperCase()] }}</WbTag>
          <DifficultyBadge :difficulty="detail.difficulty" />
          <WbTag v-for="k in detail.knowledge_points" :key="k.id" color="var(--indigo)">{{ k.name }}</WbTag>
          <span class="wd__src"><SvgIcon :name="(SOURCE_TYPES[detail.source_type] ?? SOURCE_TYPES.training).icon" :size="12" />{{ sourceText(detail.source_type, detail.source_note) }}<template v-if="detail.created_at"> · {{ day(detail.created_at) }} 入本</template></span>
        </div>

        <!-- 掌握情况卡：概率 + 进度 + 轮次阶梯 + 三个关键数字 -->
        <section class="surface wd__mastery">
          <div class="wb-row">
            <span class="wb-mono wd__pct" :style="{ color: masteryColor(detail.mastery_prob) }">{{ Math.round(detail.mastery_prob * 100) }}<small>%</small></span>
            <div class="wd__mbar"><MasteryBar :value="detail.mastery_prob" :height="8" /><div class="wb-muted wd__mtxt">{{ detail.mastery_text }}</div></div>
          </div>
          <div class="wd__facts">
            <div class="wd__fact"><span>复习进度</span><div class="wb-row"><b class="wb-round-n" :style="{ '--c': detail.overdue_days > 0 ? 'var(--red)' : 'var(--amber)' }">{{ detail.status === 'mastered' ? '完成' : `第 ${detail.review_stage} 轮` }}</b><ReviewLadder :stage="detail.review_stage" :mastered="detail.status === 'mastered'" :overdue="detail.overdue_days > 0" /></div></div>
            <div class="wd__fact"><span>下次复习</span><b class="wb-mono">{{ detail.next_review_at ? day(detail.next_review_at) : '—' }}</b></div>
            <div class="wd__fact"><span>连续做对</span><b class="wb-mono">{{ detail.correct_streak }} 次</b></div>
          </div>
        </section>
      </header>

      <!-- 三个标签页 -->
      <WbTabs v-model="tab" :options="tabs" class="wd__tabs" />

      <div class="wd__pane">
        <!-- 解答：怎么做才对 → 我错在哪 → 为什么错 -->
        <template v-if="tab === 'answer'">
          <section class="wd__sec">
            <h4>{{ detail.ai_solution ? 'AI 解答' : '参考答案' }}</h4>
            <AiSolutionCard v-if="detail.ai_solution" :solution="detail.ai_solution" />
            <div v-else-if="detail.correct_answer" class="wd__txt wd__ans">{{ detail.correct_answer }}</div>
            <div v-else class="wb-muted wd__empty">这道题还没有参考答案。</div>
          </section>

          <section v-if="!detail.ai_solution && detail.solution_text" class="wd__sec">
            <h4>解析</h4>
            <div class="wd__txt wd__sol">{{ detail.solution_text }}</div>
          </section>

          <section v-if="detail.student_answer" class="wd__sec">
            <h4>我的错误解答</h4>
            <div class="wd__txt wd__wrong">{{ detail.student_answer }}</div>
          </section>

          <section class="wd__sec">
            <CausePanel :detail="detail" :saving="savingCause" @save="emit('save-cause', $event)" @accept="emit('accept-suggestion')" @ignore="emit('ignore-suggestion')" />
          </section>
        </template>

        <!-- 笔记：只属于我自己的内容 -->
        <template v-else>
          <section v-if="detail.student_note" class="wd__sec">
            <h4>录入时我卡在哪</h4>
            <div class="wd__txt wd__stuck">{{ detail.student_note }}</div>
          </section>
          <section class="wd__sec wd__note">
            <h4>我的笔记</h4>
            <el-input v-model="noteDraft" type="textarea" maxlength="500" show-word-limit resize="none" placeholder="记下这道题的关键点，下次复习前先看一眼" />
          </section>
        </template>
      </div>
    </div>

    <!-- 底栏（固定） -->
    <template v-if="detail" #footer>
      <div class="wd__foot">
        <el-button v-if="detail.source_type !== 'training'" type="danger" plain :loading="busyAction === 'remove'" :disabled="!!busyAction" @click="emit('remove')">
          <template #icon><SvgIcon name="delete" :size="14" /></template>移出错题本
        </el-button>
        <!-- 保存笔记：只在「笔记」标签下出现，放在「标记已掌握」左边 -->
        <el-button v-if="tab === 'note'" type="primary" :loading="savingNote" :disabled="noteDraft === (detail.note || '') || !!busyAction" @click="emit('save-note', noteDraft)">
          <template #icon><SvgIcon name="save_note" :size="15" /></template>保存笔记
        </el-button>
        <el-button v-if="detail.status !== 'mastered'" type="primary" :loading="busyAction === 'master'" :disabled="!!busyAction" @click="emit('master')">
          <template #icon><SvgIcon name="check_circle" :size="14" /></template>标记已掌握
        </el-button>
      </div>
    </template>
  </AppDrawer>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import dayjs from 'dayjs'
import AiSolutionCard from '@/components/AiSolutionCard.vue'
import AppDrawer from '@/components/AppDrawer.vue'
import WbTag from './WbTag.vue'
import WbTabs from './WbTabs.vue'
import CausePanel from './CausePanel.vue'
import type { causeBody } from './causeChoice'
import MasteryBar from './MasteryBar.vue'
import ReviewLadder from './ReviewLadder.vue'
import DifficultyBadge from './DifficultyBadge.vue'
import type { WrongItemDetail } from '@/api/wrongBook'
import QuestionFigure from '@/components/wrong-book/QuestionFigure.vue'
import { QUESTION_TYPES, SOURCE_TYPES, masteryColor, reviewState, sourceText } from '@/views/wrong-book/constants'
import '@/views/wrong-book/wrongBook.css'

/** 错题详情抽屉：头部（题干 + 掌握情况）固定，下面三个标签页——解答 / 复习记录 / 笔记，底栏是两个操作。
 *  数据和保存动作都由父页面负责，这里只管展示和草稿（错因下拉、笔记输入） */
const props = defineProps<{ modelValue: boolean; detail: WrongItemDetail | null; savingNote?: boolean; savingCause?: boolean; busyAction?: 'remove' | 'master' | null }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void; (e: 'save-cause', body: ReturnType<typeof causeBody>): void; (e: 'accept-suggestion'): void; (e: 'ignore-suggestion'): void; (e: 'save-note', text: string): void; (e: 'master'): void; (e: 'remove'): void }>()

const day = (t: string) => dayjs(t).format('MM-DD')

const tab = ref<'answer' | 'note'>('answer')
const tabs = [{ label: '解答', value: 'answer' as const }, { label: '笔记', value: 'note' as const }]
const state = computed(() => reviewState(props.detail!))

const stemOpen = ref(false)
const longStem = computed(() => (props.detail?.stem.length ?? 0) > 120 || (props.detail?.stem.split('\n').length ?? 0) > 4)
const noteDraft = ref('')
// 打开另一道题 / 保存后刷新：草稿跟着详情走；换题时回到第一个标签页
watch(() => props.detail?.id, () => { tab.value = 'answer'; stemOpen.value = false })
watch(() => props.detail, (d) => { noteDraft.value = d?.note || '' }, { immediate: true })
</script>

<style scoped>
.wd__body { display: flex; flex-direction: column; min-height: 100%; }
.wd__head { display: flex; flex-direction: column; gap: 10px; padding-bottom: 14px; }
.wd__src { display: inline-flex; align-items: center; gap: 5px; margin-left: auto; font-size: 12px; color: var(--text-3); }
.wd__teacher { margin: 0; }
.wd__stem { margin: 2px 0 0; font-size: 16px; line-height: 1.65; font-weight: 700; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.wd__stem.is-clamp { display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
.wd__more { align-self: flex-start; padding: 0; border: 0; background: transparent; font: inherit; font-size: 12.5px; color: var(--indigo); cursor: pointer; }
.wd__opts { display: grid; gap: 6px; margin: 0; padding: 0; list-style: none; }
.wd__opts li { display: flex; gap: 10px; padding: 8px 12px; border-radius: 4px; font-size: 14px; line-height: 1.6; color: var(--text-1); background: color-mix(in srgb, var(--text-3) 10%, transparent); }
.wd__opts b { flex-shrink: 0; color: var(--indigo); }
.wd__img { width: 100%; border-radius: 4px; }
.wd__tags { gap: 6px; flex-wrap: wrap; }

/* 掌握情况卡 */
.wd__mastery { padding: 14px 16px; }
.wd__pct { font-size: 34px; line-height: 1; font-weight: 700; }
.wd__pct small { margin-left: 1px; font-size: 16px; font-weight: 600; }
.wd__mbar { flex: 1; min-width: 0; }
.wd__mtxt { margin-top: 7px; font-size: 12.5px; }
.wd__facts { display: grid; grid-template-columns: 1.4fr 1fr 1fr; gap: 12px; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--border); }
.wd__fact { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.wd__fact > span { font-size: 12px; color: var(--text-3); }
.wd__fact > b { font-size: 14px; color: var(--text-1); }

/* 标签页 */
.wd__tabs { position: sticky; top: 0; z-index: 2; width: 100%; padding: 8px 0 0; border-bottom: 1px solid var(--border); background: var(--bg-card, var(--bg)); }
.wd__pane { flex: 1; display: flex; flex-direction: column; min-height: 0; padding-top: 14px; }
.wd__sec + .wd__sec { margin-top: 20px; }
.wd__sec h4 { margin: 0 0 8px; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-3); }
.wd__txt { padding: 10px 12px; border-radius: 4px; font-size: 14px; line-height: 1.75; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.wd__ans { background: color-mix(in srgb, var(--green) 10%, transparent); border-left: 3px solid var(--green); }
.wd__sol { background: color-mix(in srgb, var(--indigo) 7%, transparent); border-left: 3px solid var(--indigo); }
.wd__wrong { background: color-mix(in srgb, var(--amber) 10%, transparent); border-left: 3px solid var(--amber); }
.wd__stuck { background: color-mix(in srgb, var(--indigo) 10%, transparent); border-left: 3px solid var(--indigo); }
.wd__empty { padding: 28px 8px; text-align: center; font-size: 13px; line-height: 1.7; }
/* 笔记页：输入框自适应高度，铺满抽屉剩余空间，保存按钮贴底 */
.wd__note { flex: 1; display: flex; flex-direction: column; min-height: 220px; }
.wd__note :deep(.el-textarea) { flex: 1; display: flex; flex-direction: column; min-height: 0; }
/* Element Plus 会给文本框写行内 min-height / height，必须 !important 才能盖住 */
.wd__note :deep(.el-textarea__inner) { flex: 1 1 auto; height: auto !important; min-height: 160px !important; line-height: 1.75; }

/* 复习记录 */

.wd__foot { display: flex; justify-content: flex-end; gap: 15px; }
.wd__foot :deep(.el-button + .el-button) { margin-left: 0; }
</style>
