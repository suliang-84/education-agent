<template>
  <div v-if="acting.students.length > 1 || authStore.user?.role === 'PARENT'" class="student-bar">
    <span class="student-bar__label">为谁操作</span>
    <el-select :model-value="acting.currentId" placeholder="请选择子女" style="width:200px" @change="onChange">
      <el-option v-for="s in acting.students" :key="s.student_id" :label="`${s.nickname}${s.grade ? '（' + s.grade + '）' : ''}`" :value="s.student_id" />
    </el-select>
    <span v-if="!acting.students.length" class="student-bar__hint">还没有绑定的子女，请先在小程序里完成绑定</span>
  </div>
</template>

<script setup lang="ts">
import { useAuthStore } from '@/stores/auth'
import { useActingStudentStore } from '@/stores/actingStudent'

const emit = defineEmits<{ (e: 'change', id: number): void }>()
const authStore = useAuthStore()
const acting = useActingStudentStore()

function onChange(id: number) {
  acting.select(id)
  emit('change', id)
}
</script>

<style scoped>
.student-bar { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.student-bar__label { font-size: 13px; color: var(--text-2); }
.student-bar__hint { font-size: 13px; color: var(--amber); }
</style>
