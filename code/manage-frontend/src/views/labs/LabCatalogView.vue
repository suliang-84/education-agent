<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { LAB_SPECS, SUBJECT_LABEL } from '@/components/labs/registry'

const router = useRouter()
const subject = ref('')
const kw = ref('')
const list = computed(() => LAB_SPECS.filter(s =>
  (!subject.value || s.meta.subject === subject.value) && (!kw.value || s.meta.name.includes(kw.value))))
</script>

<template>
  <div>
    <h3>实验室</h3>
    <div class="lab-filter">
      <el-radio-group v-model="subject" size="small">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button v-for="(n, k) in SUBJECT_LABEL" :key="k" :value="k">{{ n }}</el-radio-button>
      </el-radio-group>
      <el-input v-model="kw" size="small" placeholder="搜索实验" clearable style="width: 200px" />
    </div>
    <el-empty v-if="!list.length" description="暂无实验" />
    <div class="lab-grid">
      <el-card v-for="s in list" :key="s.meta.code" shadow="hover" class="lab-card" @click="router.push(`/labs/${s.meta.code}`)">
        <div class="lab-card__title">{{ s.meta.name }}</div>
        <div class="lab-card__meta">
          <el-tag size="small">{{ SUBJECT_LABEL[s.meta.subject] }}</el-tag>
          <el-tag v-if="s.meta.grade" size="small" type="info">{{ s.meta.grade }}</el-tag>
          <span>{{ s.lessons.length }} 个课时</span>
        </div>
        <div class="lab-card__kps">{{ (s.suggested_kps ?? []).join(' · ') }}</div>
      </el-card>
    </div>
  </div>
</template>

<style scoped>
.lab-filter { display: flex; gap: 12px; margin-bottom: 16px; }
.lab-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 16px; }
.lab-card { cursor: pointer; }
.lab-card__title { font-size: 16px; font-weight: 600; margin-bottom: 8px; }
.lab-card__meta { display: flex; align-items: center; gap: 6px; font-size: 12px; opacity: .85; }
.lab-card__kps { margin-top: 8px; font-size: 12px; opacity: .65; }
</style>
