<template>
  <el-drawer :model-value="modelValue" size="640px" title="错题详情" destroy-on-close class="wd" @update:model-value="emit('update:modelValue', $event)">
    <div v-if="detail" class="wd__body">
      <!-- 头部（固定）：这是什么题、现在是什么状态 -->
      <header class="wd__head">
        <div class="wb-row wb-wrap">
          <WbTag :color="state.color" dot>{{ state.text }}</WbTag>
          <WbTag v-if="detail.teacher_flag" color="var(--amber)">★ 老师重点</WbTag>
          <span class="wd__src"><SvgIcon :name="(SOURCE_TYPES[detail.source_type] ?? SOURCE_TYPES.training).icon" :size="12" />{{ sourceText(detail.source_type, detail.source_note) }}<template v-if="detail.created_at"> · {{ day(detail.created_at) }} 入本</template></span>
        </div>

        <div v-if="detail.teacher_note" class="wb-callout wd__teacher" style="--c: var(--amber)"><b>★ 老师说</b><span>{{ detail.teacher_note }}</span></div>

        <h3 class="wd__stem" :class="{ 'is-clamp': !stemOpen && longStem }">{{ detail.stem }}</h3>
        <button v-if="longStem" type="button" class="wd__more" @click="stemOpen = !stemOpen">{{ stemOpen ? '收起题干' : '展开全部题干' }}</button>
        <ol v-if="detail.options?.length" class="wd__opts">
          <li v-for="o in detail.options" :key="o.key"><b class="wb-mono">{{ o.key }}</b><span>{{ o.text }}</span></li>
        </ol>
        <el-image v-if="detail.image" :src="detail.image" :preview-src-list="[detail.image]" fit="contain" class="wd__img" />

        <div class="wb-row wb-wrap wd__tags">
          <WbTag>{{ detail.subject }}</WbTag>
          <WbTag v-if="detail.question_type && QUESTION_TYPES[detail.question_type.toUpperCase()]">{{ QUESTION_TYPES[detail.question_type.toUpperCase()] }}</WbTag>
          <DifficultyBadge :difficulty="detail.difficulty" />
          <WbTag v-for="k in detail.knowledge_points" :key="k.id" color="var(--indigo)">{{ k.name }}</WbTag>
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

          <section v-if="detail.student_answer" class="wd__sec">
            <h4>我的错误解答</h4>
            <div class="wd__txt wd__wrong">{{ detail.student_answer }}</div>
          </section>

          <section class="wd__sec">
            <h4>错因</h4>
            <div class="wb-row wb-wrap">
              <el-select v-model="causeDraft" clearable placeholder="选择错因" style="width: 200px" :loading="savingCause" @change="emit('save-cause', causeDraft)">
                <el-option v-for="c in detail.cause_options" :key="c.code" :label="c.name" :value="c.code" />
              </el-select>
              <WbTag v-if="detail.error_cause_source === 'ai'" color="var(--indigo)"><SvgIcon name="sparkle" :size="12" style="margin-right: 4px" />AI 判断</WbTag>
              <WbTag v-else-if="detail.error_cause_source === 'student'">我选的</WbTag>
              <WbTag v-if="detail.power" :color="powerColor(detail.power)"><SvgIcon :name="POWER_ICONS[detail.power]" :size="12" />{{ detail.power_tip }}</WbTag>
            </div>
            <p v-if="detail.error_cause_source === 'ai' && detail.error_cause_reason" class="wb-muted wd__why">AI 的依据：{{ detail.error_cause_reason }}。判断不准的话，可以直接改。</p>
            <p v-else-if="!detail.error_cause && detail.error_cause_source !== 'student'" class="wb-muted wd__why">还没有判断出错因，可以自己选一个。</p>
          </section>
        </template>

        <!-- 复习记录：我进步了没 -->
        <template v-else-if="tab === 'log'">
          <div v-if="!detail.review_logs.length" class="wb-muted wd__empty">还没有复习记录。到期后在「今日复习」里作答，这里就会出现你的进步轨迹。</div>
          <template v-else>
            <div class="wd__stats">
              <div><b class="wb-mono">{{ detail.review_total }}</b><span>累计作答</span></div>
              <div><b class="wb-mono" style="color: var(--green)">{{ detail.review_correct }}</b><span>做对</span></div>
              <div><b class="wb-mono">{{ detail.review_total ? Math.round((detail.review_correct / detail.review_total) * 100) : 0 }}%</b><span>做对率</span></div>
              <div><b class="wb-mono">{{ detail.last_review_at ? day(detail.last_review_at) : '—' }}</b><span>最近复习</span></div>
            </div>

            <!-- 掌握度走势：每次作答后的掌握概率，柱状（不是折线，只有 1~2 个点时也不空） -->
            <section class="wd__sec">
              <h4>掌握度变化</h4>
              <div class="wd__trend">
                <div v-for="(l, i) in chrono" :key="i" class="wd__col" :title="`${full(l.created_at)} · ${Math.round(l.mastery_after * 100)}%`">
                  <span class="wb-mono">{{ Math.round(l.mastery_after * 100) }}</span>
                  <i :style="{ height: Math.max(6, l.mastery_after * 64) + 'px', background: masteryColor(l.mastery_after) }" />
                </div>
              </div>
            </section>

            <section class="wd__sec">
              <h4>每一次</h4>
              <ol class="wd__tl">
                <li v-for="(l, i) in detail.review_logs" :key="i" :style="{ '--c': RESULT_COLOR[l.result] }">
                  <i class="wd__dot" />
                  <div class="wd__tl-main">
                    <div class="wb-row"><WbTag :color="RESULT_COLOR[l.result]" dot>{{ logText(l) }}</WbTag><span class="wb-mono wb-muted wd__tl-t">{{ full(l.created_at) }}</span></div>
                    <div class="wb-muted wd__tl-d">掌握 {{ Math.round(l.mastery_before * 100) }}% → <b class="wb-mono" :style="{ color: masteryColor(l.mastery_after) }">{{ Math.round(l.mastery_after * 100) }}%</b><template v-if="l.stage_after !== l.stage_before"> · 第 {{ l.stage_before }} 轮 → 第 {{ l.stage_after }} 轮</template></div>
                  </div>
                </li>
              </ol>
            </section>
          </template>
        </template>

        <!-- 笔记：只属于我自己的内容 -->
        <template v-else>
          <section v-if="detail.student_note" class="wd__sec">
            <h4>录入时我卡在哪</h4>
            <div class="wd__txt wd__stuck">{{ detail.student_note }}</div>
          </section>
          <section class="wd__sec">
            <h4>我的笔记</h4>
            <el-input v-model="noteDraft" type="textarea" :autosize="{ minRows: 5 }" maxlength="500" show-word-limit resize="none" placeholder="记下这道题的关键点，下次复习前先看一眼" />
            <div class="wb-row wd__save"><el-button type="primary" :loading="savingNote" :disabled="noteDraft === (detail.note || '')" @click="emit('save-note', noteDraft)">保存笔记</el-button></div>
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
        <el-button v-if="detail.status !== 'mastered'" type="primary" :loading="busyAction === 'master'" :disabled="!!busyAction" @click="emit('master')">
          <template #icon><SvgIcon name="check_circle" :size="14" /></template>标记已掌握
        </el-button>
      </div>
    </template>
  </el-drawer>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import dayjs from 'dayjs'
import AiSolutionCard from '@/components/AiSolutionCard.vue'
import WbTag from './WbTag.vue'
import WbTabs from './WbTabs.vue'
import MasteryBar from './MasteryBar.vue'
import ReviewLadder from './ReviewLadder.vue'
import DifficultyBadge from './DifficultyBadge.vue'
import type { WrongItemDetail } from '@/api/wrongBook'
import { POWER_ICONS, QUESTION_TYPES, SOURCE_TYPES, masteryColor, powerColor, reviewState, sourceText } from '@/views/wrong-book/constants'
import '@/views/wrong-book/wrongBook.css'

/** 错题详情抽屉：头部（题干 + 掌握情况）固定，下面三个标签页——解答 / 复习记录 / 笔记，底栏是两个操作。
 *  数据和保存动作都由父页面负责，这里只管展示和草稿（错因下拉、笔记输入） */
const props = defineProps<{ modelValue: boolean; detail: WrongItemDetail | null; savingNote?: boolean; savingCause?: boolean; busyAction?: 'remove' | 'master' | null }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void; (e: 'save-cause', code: string | null): void; (e: 'save-note', text: string): void; (e: 'master'): void; (e: 'remove'): void }>()

const RESULT_TEXT: Record<string, string> = { correct: '做对了', wrong: '做错了', unknown: '不会做' }
const RESULT_COLOR: Record<string, string> = { correct: 'var(--green)', wrong: 'var(--amber)', unknown: 'var(--text-2)' }
/** 复习记录的文案：手动标记单独写明；举一反三加前缀，免得和正式复习混淆 */
const logText = (l: { method: string; result: string }) => (l.method === 'manual' ? '手动标记已掌握' : `${l.method === 'practice' ? '举一反三 · ' : ''}${RESULT_TEXT[l.result]}`)
const day = (t: string) => dayjs(t).format('MM-DD')
const full = (t: string) => dayjs(t).format('MM-DD HH:mm')

const tab = ref<'answer' | 'log' | 'note'>('answer')
const tabs = computed(() => [{ label: '解答', value: 'answer' as const }, { label: `复习记录${props.detail?.review_logs.length ? ` ${props.detail.review_logs.length}` : ''}`, value: 'log' as const }, { label: '笔记', value: 'note' as const }])
const state = computed(() => reviewState(props.detail!))
const chrono = computed(() => [...(props.detail?.review_logs ?? [])].reverse().slice(-12))   // 走势按时间从早到晚，最多画最近 12 次

const stemOpen = ref(false)
const longStem = computed(() => (props.detail?.stem.length ?? 0) > 120 || (props.detail?.stem.split('\n').length ?? 0) > 4)
const causeDraft = ref<string | null>(null)
const noteDraft = ref('')
// 打开另一道题 / 保存后刷新：草稿跟着详情走；换题时回到第一个标签页
watch(() => props.detail?.id, () => { tab.value = 'answer'; stemOpen.value = false })
watch(() => props.detail, (d) => { causeDraft.value = d?.error_cause?.code ?? null; noteDraft.value = d?.note || '' }, { immediate: true })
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
.wd__pane { padding-top: 14px; }
.wd__sec + .wd__sec { margin-top: 20px; }
.wd__sec h4 { margin: 0 0 8px; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-3); }
.wd__txt { padding: 10px 12px; border-radius: 4px; font-size: 14px; line-height: 1.75; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.wd__ans { background: color-mix(in srgb, var(--green) 10%, transparent); border-left: 3px solid var(--green); }
.wd__wrong { background: color-mix(in srgb, var(--amber) 10%, transparent); border-left: 3px solid var(--amber); }
.wd__stuck { background: color-mix(in srgb, var(--indigo) 10%, transparent); border-left: 3px solid var(--indigo); }
.wd__why { margin: 8px 0 0; font-size: 12.5px; line-height: 1.6; }
.wd__empty { padding: 28px 8px; text-align: center; font-size: 13px; line-height: 1.7; }
.wd__save { justify-content: flex-end; margin-top: 8px; }

/* 复习记录 */
.wd__stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; padding: 12px 0 4px; }
.wd__stats > div { display: flex; flex-direction: column; gap: 4px; }
.wd__stats b { font-size: 20px; line-height: 1.2; color: var(--text-1); }
.wd__stats span { font-size: 12px; color: var(--text-3); }
.wd__trend { display: flex; align-items: flex-end; gap: 10px; height: 92px; padding: 0 4px; }
.wd__col { display: flex; flex-direction: column; align-items: center; justify-content: flex-end; gap: 4px; flex: 0 1 34px; height: 100%; font-size: 11px; color: var(--text-3); }
.wd__col i { width: 100%; border-radius: 3px 3px 0 0; transition: height 0.6s ease; }
.wd__tl { position: relative; margin: 0; padding: 0; list-style: none; }
.wd__tl li { position: relative; display: flex; gap: 12px; padding: 0 0 14px 2px; }
.wd__tl li:not(:last-child)::before { content: ''; position: absolute; left: 6px; top: 14px; bottom: 0; width: 1px; background: var(--border-hover); }
.wd__dot { flex-shrink: 0; width: 9px; height: 9px; margin-top: 6px; border-radius: 50%; background: var(--c); box-shadow: 0 0 0 3px color-mix(in srgb, var(--c) 22%, transparent); }
.wd__tl-main { min-width: 0; }
.wd__tl-t { font-size: 12px; }
.wd__tl-d { margin-top: 5px; font-size: 12.5px; }

.wd__foot { display: flex; justify-content: flex-end; gap: 10px; }
.wd__foot :deep(.el-button + .el-button) { margin-left: 0; }
</style>
