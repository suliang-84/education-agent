import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import type { ActingStudent } from '@/api/wrongBook'

const KEY = 'mesh_acting_students'
const CUR = 'mesh_acting_current_student'

/** 当前登录人可代为操作的学生（学生：本人；家长：已绑定的子女）和当前选中的那一个，错题本各页面按它取数 */
export const useActingStudentStore = defineStore('actingStudent', () => {
  const students = ref<ActingStudent[]>(JSON.parse(localStorage.getItem(KEY) || '[]'))
  const currentId = ref<number | null>(Number(localStorage.getItem(CUR)) || null)

  function setStudents(list: ActingStudent[]) {
    students.value = list
    localStorage.setItem(KEY, JSON.stringify(list))
    if (!list.some((s) => s.student_id === currentId.value)) select(list[0]?.student_id ?? null)
  }
  function select(id: number | null) {
    currentId.value = id
    if (id) localStorage.setItem(CUR, String(id)); else localStorage.removeItem(CUR)
  }
  function clear() {
    students.value = []
    currentId.value = null
    localStorage.removeItem(KEY)
    localStorage.removeItem(CUR)
  }
  const current = computed(() => students.value.find((s) => s.student_id === currentId.value) ?? null)
  /** 传给接口的 student_id：学生本人不用传，家长必须传 */
  const studentParam = computed(() => currentId.value ?? undefined)

  return { students, currentId, current, studentParam, setStudents, select, clear }
})
