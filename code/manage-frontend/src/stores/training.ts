import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { TrainingDimension, TrainingQuestion, TrainingSessionResp } from '@/api/learning'

/** 进行中的训练（刷新页面会丢失：训练不保存进度，和小程序一致，下次重新抽题） */
export const useTrainingStore = defineStore('training', () => {
  const sessionId = ref<string | null>(null)
  const dimension = ref<TrainingDimension | null>(null)
  const subjectCode = ref<string | null>(null)
  const scopeLabel = ref('')
  const questions = ref<TrainingQuestion[]>([])
  const currentIndex = ref(0)
  const tipsHint = ref<string | null>(null)
  const answers = ref<Record<number, { student_answer: string; is_correct: boolean }>>({})

  function initSession(resp: TrainingSessionResp, subject: string) {
    sessionId.value = resp.session_id
    dimension.value = resp.training_dimension
    subjectCode.value = subject
    scopeLabel.value = resp.scope_info?.name ?? ''
    questions.value = resp.questions
    currentIndex.value = 0
    tipsHint.value = resp.tips?.hint ?? null
    answers.value = {}
  }
  const recordAnswer = (index: number, student_answer: string, is_correct: boolean) => { answers.value[index] = { student_answer, is_correct } }
  const jumpTo = (i: number) => { if (i >= 0 && i < questions.value.length) currentIndex.value = i }
  const isAnswered = (i: number) => i in answers.value
  const current = () => questions.value[currentIndex.value] ?? null
  function reset() {
    sessionId.value = null; dimension.value = null; subjectCode.value = null; scopeLabel.value = ''
    questions.value = []; currentIndex.value = 0; tipsHint.value = null; answers.value = {}
  }
  return { sessionId, dimension, subjectCode, scopeLabel, questions, currentIndex, tipsHint, answers, initSession, recordAnswer, jumpTo, isAnswered, current, reset }
})
