<template>
  <div class="page-root wb-stack">
    <template v-if="spec">
      <!-- 顶部信息条：返回 / 实验名 + 标签 / 知识点 -->
      <div class="surface wb-pad hd" :style="{ '--c': SUBJECT_META[spec.meta.subject].color }">
        <span class="wb-stripe" />
        <button type="button" class="hd__back" @click="router.push('/labs')">‹ 返回实验室</button>
        <div class="hd__main">
          <h1 class="hd__h1">{{ spec.meta.name }}</h1>
          <div class="hd__tags">
            <WbTag :color="SUBJECT_META[spec.meta.subject].color" dot>{{ SUBJECT_LABEL[spec.meta.subject] }}</WbTag>
            <WbTag v-if="spec.meta.grade">{{ spec.meta.grade }}</WbTag>
            <WbTag v-for="k in spec.suggested_kps ?? []" :key="k" color="var(--indigo)">{{ k }}</WbTag>
          </div>
        </div>
        <span class="hd__tip">3D 实验在电脑上体验更好；手机建议横屏</span>
      </div>
      <LabPlayer :spec="spec" />
    </template>
    <el-empty v-else-if="!loading" description="实验不存在或已停用" class="surface" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import LabPlayer from '@/components/labs/LabPlayer.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import { labApi } from '@/api/lab'
import type { LabSpec } from '@/components/labs/engine'
import { SUBJECT_LABEL, SUBJECT_META } from '@/components/labs/registry'
import '@/views/wrong-book/wrongBook.css'

const route = useRoute()
const router = useRouter()
const spec = ref<LabSpec | null>(null)
const loading = ref(true)
onMounted(async () => {
  try { spec.value = (await labApi.spec(String(route.params.id))).spec } catch { /* 不存在或已停用：显示空状态 */ } finally { loading.value = false }
})
</script>

<style scoped>
.hd { position: relative; display: flex; align-items: center; gap: 18px; flex-wrap: wrap; padding-left: 18px; overflow: hidden; }
.hd__back { flex-shrink: 0; padding: 0; border: 0; background: transparent; font: inherit; font-size: 13px; color: var(--text-2); cursor: pointer; }
.hd__back:hover { color: var(--indigo); }
.hd__main { flex: 1 1 300px; min-width: 0; }
.hd__h1 { margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-1); }
.hd__tags { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.hd__tip { flex-shrink: 0; font-size: 12px; color: var(--text-3); }
</style>
