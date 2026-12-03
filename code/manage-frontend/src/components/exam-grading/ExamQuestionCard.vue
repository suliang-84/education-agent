<template>
  <div :id="`q-${q.id}`" class="qcard" :class="{ 'is-active': active }" :style="q.result ? { '--c': RESULT_META[q.result].color } : undefined">
    <span v-if="q.result" class="wb-stripe" />
    <div class="wb-row wb-wrap qcard__head">
      <b class="wb-mono">第 {{ label ?? q.seq_no }} 题</b>
      <span v-if="q.question_type" class="wb-muted qcard__type">{{ QUESTION_TYPES[q.question_type] }}</span>
      <ExamResultTag :result="q.result" :student="q.result_source === 'student'" :ai-result="q.ai_result" />
      <button v-if="q.page_no" type="button" class="wb-link wb-sp" @click="emit('view-page', q)">第 {{ q.page_no }} 页原图</button>
    </div>

    <div class="qcard__stem">{{ q.stem_text }}</div>
    <div v-if="showFigure" class="qcard__fig" :class="`is-${q.figure.status}`">
      <template v-if="q.figure.status === 'ok' && q.figure.url">
        <el-image class="qcard__figimg" :src="q.figure.url" :preview-src-list="[q.figure.url]" preview-teleported fit="contain" alt="题图（示意）" />
        <div class="wb-muted qcard__figcap">示意图，以试卷原图为准<template v-if="q.page_no"> · <button type="button" class="wb-link" @click="emit('view-page', q)">查看原图</button></template></div>
      </template>
      <div v-else-if="q.figure.status === 'pending'" class="wb-muted qcard__figwait">题图生成中…</div>
      <div v-else class="wb-row wb-wrap qcard__figfail">
        <span class="wb-muted">这张图暂未能还原，请查看试卷原图</span>
        <button v-if="q.page_no" type="button" class="wb-link" @click="emit('view-page', q)">查看第 {{ q.page_no }} 页原图</button>
        <button v-if="figureRedraw" type="button" class="wb-link" @click="emit('redraw-figure', q)">{{ q.figure.status === 'none' ? '生成示意图' : '重新生成' }}</button>
      </div>
    </div>
    <div class="qcard__ans"><span class="wb-muted">我的作答：</span>{{ q.is_blank || !q.student_answer ? '未作答' : q.student_answer }}</div>
    <div v-if="q.result && q.wrong_reason" class="wb-callout qcard__why" :style="{ '--c': q.result === 'unjudged' ? 'var(--indigo)' : 'var(--red)' }">
      <b>{{ q.result === 'unjudged' ? '说明' : '判错说明' }}</b><span>{{ q.wrong_reason }}</span>
    </div>

    <template v-if="q.result">
      <button type="button" class="qcard__fold" :aria-expanded="open" @click="open = !open">
        <span class="qcard__arrow" :class="{ 'is-open': open }">▸</span>参考答案与解析
      </button>
      <div v-if="open" class="qcard__ref">
        <div v-if="q.result === 'unjudged'" class="wb-muted qcard__selfjudge">AI 对这道题没有把握，请对照下面的参考答案自评一下。</div>
        <div><b>参考答案：</b>{{ q.reference_answer || '（暂无）' }}</div>
        <div v-if="q.analysis" class="qcard__analysis"><b>解析：</b>{{ q.analysis }}</div>
      </div>

      <div v-if="q.knowledge_points.length" class="wb-row wb-wrap qcard__kps">
        <span class="wb-muted">知识点</span>
        <WbTag v-for="k in q.knowledge_points" :key="k.id">{{ k.name }}</WbTag>
      </div>

      <div class="wb-row wb-wrap qcard__acts">
        <!-- 无法判定：直接给自评按钮；其余：改判下拉 -->
        <template v-if="q.result === 'unjudged'">
          <el-button size="small" :loading="busy === 'override'" @click="emit('override', q, 'correct')">我做对了</el-button>
          <el-button size="small" :loading="busy === 'override'" @click="emit('override', q, 'wrong')">我做错了</el-button>
          <el-button v-if="canPartial(q.question_type)" size="small" :loading="busy === 'override'" @click="emit('override', q, 'partial')">部分对</el-button>
        </template>
        <el-dropdown v-else trigger="click" @command="(r: OverrideResult) => emit('override', q, r)">
          <el-button size="small" :loading="busy === 'override'">改判 ▾</el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="correct" :disabled="q.result === 'correct'">改为 正确</el-dropdown-item>
              <el-dropdown-item command="wrong" :disabled="q.result === 'wrong'">改为 错误</el-dropdown-item>
              <el-dropdown-item v-if="canPartial(q.question_type)" command="partial" :disabled="q.result === 'partial'">改为 部分对</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>

        <el-tooltip v-if="canRejudge" :disabled="q.rejudge_left !== 0" content="重判次数用完了，可以手动改判" placement="top">
          <span>
            <el-button size="small" :loading="busy === 'rejudge'" :disabled="q.rejudge_left === 0" @click="emit('rejudge', q)">
              我有补充，请 AI 重判<span class="wb-muted wb-mono">（剩 {{ q.rejudge_left ?? 0 }} 次）</span>
            </el-button>
          </span>
        </el-tooltip>

        <el-tooltip :disabled="q.rejudge_left !== 0" content="重判次数用完了，可以手动改判" placement="top">
          <span>
            <el-button size="small" :loading="busy === 'correct'" :disabled="q.rejudge_left === 0" @click="emit('correct', q)">识别有误？修正后重判</el-button>
          </span>
        </el-tooltip>

        <span class="wb-sp" />
        <button v-if="q.in_wrong_book" type="button" class="wb-link" @click="emit('open-book', q)">已入本 · 查看</button>
        <el-button v-else-if="q.can_add_to_wrong_book" size="small" type="primary" plain :loading="busy === 'book'" @click="emit('add-book', q)">加入错题本</el-button>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import ExamResultTag from './ExamResultTag.vue'
import type { ExamQuestion, OverrideResult } from '@/types/examGrading'
import { QUESTION_TYPES } from '@/views/wrong-book/constants'
import { RESULT_META } from '@/views/exam-grading/constants'
import { canPartial, canRejudgeQuestion } from '@/views/exam-grading/examLogic'
import '@/views/wrong-book/wrongBook.css'

/**
 * 结果页单题卡片。判分前（result 为 null）只显示题干和作答；判分后显示判定、判错说明、折叠的参考答案与解析、知识点和操作。
 * 参考答案默认折叠；「无法判定」的题默认展开（要对照答案自评）。所有操作都只 emit，接口调用和状态更新由父页面做。
 */
// 布尔 prop 没传时 Vue 会当成 false，这两个开关的含义是「默认开」，必须显式给默认值
const props = withDefaults(defineProps<{ q: ExamQuestion; active?: boolean; busy?: 'override' | 'rejudge' | 'correct' | 'book' | null; figureGrading?: boolean; figureRedraw?: boolean; label?: string }>(), { figureGrading: true, figureRedraw: true })
const emit = defineEmits<{
  (e: 'override', q: ExamQuestion, result: OverrideResult): void
  (e: 'rejudge', q: ExamQuestion): void
  (e: 'correct', q: ExamQuestion): void
  (e: 'add-book', q: ExamQuestion): void
  (e: 'open-book', q: ExamQuestion): void
  (e: 'view-page', q: ExamQuestion): void
  (e: 'redraw-figure', q: ExamQuestion): void
}>()

const open = ref(props.q.result === 'unjudged')
/** 未作答的题 AI 没法重判；含图题要后台开着「带图判题」才能重判（连同页图），否则不显示按钮 */
/** 后台关了题图重画：没做过的题（none）不再提示，已有结果（成功 / 失败）照常显示 */
const showFigure = computed(() => !!props.q.figure && !(props.q.figure.status === 'none' && props.figureRedraw === false))
const canRejudge = computed(() => canRejudgeQuestion(props.q, props.figureGrading))
</script>

<style scoped>
.qcard { --c: var(--border); position: relative; padding: 12px 14px 12px 16px; border: 1px solid var(--border); border-radius: 4px; display: flex; flex-direction: column; gap: 8px; }
.qcard.is-active { border-color: color-mix(in srgb, var(--c) 55%, var(--border)); }
.qcard { color: var(--text-1); }          /* 不写颜色会落到浏览器默认的黑色，暗色主题下看不清 */
.qcard__head { gap: 8px; }
.qcard__head b { color: var(--text-1); }
.qcard__type { font-size: 12.5px; }
.qcard__stem { white-space: pre-wrap; word-break: break-word; line-height: 1.7; color: var(--text-1); }
.qcard__fig { margin: 10px 0; padding: 10px 12px; border-radius: 10px; background: var(--bg-muted); border: 1px solid var(--border); }
.qcard__figimg { display: block; max-width: 100%; border-radius: 6px; background: var(--bg-surface); }
.qcard__figimg :deep(img) { max-height: 220px; width: auto; max-width: 100%; }
.qcard__figcap, .qcard__figwait { margin-top: 6px; font-size: 12px; }
.qcard__figwait { margin-top: 0; }
.qcard__figfail { gap: 12px; font-size: 13px; }
.qcard__ans { font-size: 13.5px; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.qcard__why { padding: 8px 12px; }
.qcard__fold { align-self: flex-start; display: inline-flex; align-items: center; gap: 4px; padding: 0; border: 0; background: transparent; font: inherit; font-size: 13px; color: var(--indigo); cursor: pointer; }
.qcard__arrow { display: inline-block; transition: transform 0.15s; }
.qcard__arrow.is-open { transform: rotate(90deg); }
.qcard__ref { padding: 10px 12px; border-radius: 4px; font-size: 13.5px; line-height: 1.7; color: var(--text-1); background: var(--indigo-dim); display: flex; flex-direction: column; gap: 6px; }
.qcard__analysis { white-space: pre-wrap; word-break: break-word; }
.qcard__selfjudge { font-size: 12.5px; }
.qcard__kps { gap: 6px; font-size: 12.5px; }
.qcard__acts { gap: 8px; margin-top: 2px; }
@media (prefers-reduced-motion: reduce) { .qcard__arrow { transition: none; } }
</style>
