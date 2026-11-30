<script setup lang="ts">
import { ref } from 'vue'
import LabPlayer from '@/components/labs/LabPlayer.vue'
import { springSpec } from '@/components/labs/engine/spec/spring.fixture'
import { selfCheck } from '@/components/labs/engine/selfcheck'
import type { LabSpec } from '@/components/labs/engine'

// PoC 阶段：手工导入规格 JSON 预览（P0 精简版，数据库与接口待 PoC 后再定）
const spec = ref<LabSpec>(springSpec)
const text = ref('')
const msg = ref('')
function load() {
  try {
    const s = JSON.parse(text.value) as LabSpec
    const r = selfCheck(s)
    msg.value = r.ok ? '自检通过' : r.issues.map(i => `${i.path}：${i.message}`).join('\n')
    if (r.ok) spec.value = s
  } catch { msg.value = 'JSON 格式错误' }
}
</script>

<template>
  <div>
    <h3>{{ spec.meta.name }} <small>（实验预览 · PoC）</small></h3>
    <LabPlayer :spec="spec" />
    <el-collapse style="margin-top: 12px">
      <el-collapse-item title="导入规格 JSON">
        <el-input v-model="text" type="textarea" :rows="8" placeholder="粘贴规格 JSON" />
        <el-button style="margin-top: 8px" @click="load">校验并预览</el-button>
        <pre v-if="msg" style="white-space: pre-wrap">{{ msg }}</pre>
      </el-collapse-item>
    </el-collapse>
  </div>
</template>
