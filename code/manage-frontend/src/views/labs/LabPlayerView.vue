<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import LabPlayer from '@/components/labs/LabPlayer.vue'
import { findLab } from '@/components/labs/registry'

const route = useRoute()
const router = useRouter()
const spec = computed(() => findLab(String(route.params.id)))
</script>

<template>
  <div>
    <el-button link @click="router.push('/labs')">← 返回实验室</el-button>
    <template v-if="spec">
      <h3>{{ spec.meta.name }}</h3>
      <LabPlayer :spec="spec" />
      <p class="lab-tip">手机建议横屏使用；3D 实验在电脑上体验更好。</p>
    </template>
    <el-empty v-else description="实验不存在" />
  </div>
</template>

<style scoped>
.lab-tip { font-size: 12px; opacity: .65; }
</style>
