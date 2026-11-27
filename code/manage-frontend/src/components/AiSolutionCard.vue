<template>
  <div class="ai surface">
    <span class="ai__bar" />
    <div class="ai__head">
      <span class="ai__title"><SvgIcon name="sparkle" :size="15" />AI 解答</span>
      <span v-if="solution?.power_view" class="ai__view">按「{{ POWER_NAMES[solution.power_view] }}」的思路讲</span>
      <div v-if="canRegenerate" class="ai__chips">
        <button v-for="(name, key) in POWER_NAMES" :key="key" type="button" class="ai__chip" :class="{ on: solution?.power_view === key }"
                :style="{ '--c': POWER_COLORS[key] }" :disabled="regenerating" @click="emit('regenerate', key)">{{ name }}</button>
      </div>
    </div>

    <template v-if="solution">
      <div v-if="solution.answer" class="ai__answer"><span>参考答案</span><b class="wb-mono">{{ solution.answer }}</b></div>
      <ol class="ai__steps">
        <li v-for="(s, i) in solution.steps" :key="i"><span class="ai__n">{{ i + 1 }}</span><div class="ai__t">{{ s }}</div></li>
      </ol>
      <div v-if="solution.diagnosis" class="wb-callout" style="--c: var(--amber)"><b>你的解法</b><span>{{ solution.diagnosis }}</span></div>
      <div v-if="solution.pitfalls.length" class="wb-callout" style="--c: var(--purple); margin-top: 8px"><b>易错点</b><span>{{ solution.pitfalls.join('；') }}</span></div>
    </template>
    <div v-else class="ai__empty">
      <span>解答暂时没有生成出来。</span>
      <el-button v-if="canRegenerate" size="small" type="primary" :loading="regenerating" @click="emit('regenerate', null)">重新生成</el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { AiSolution } from '@/api/wrongBook'
import { POWER_COLORS, POWER_NAMES } from '@/views/wrong-book/constants'
import '@/views/wrong-book/wrongBook.css'

defineProps<{ solution: AiSolution | null; canRegenerate?: boolean; regenerating?: boolean }>()
const emit = defineEmits<{ (e: 'regenerate', power: string | null): void }>()
</script>

<style scoped>
.ai { position: relative; padding: 14px 15px 15px 18px; border: 1px solid var(--indigo-border) !important; }
.ai__bar { position: absolute; left: 0; top: 0; bottom: 0; width: 3px; background: var(--indigo); border-radius: 4px 0 0 4px; }
.ai__head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.ai__title { display: inline-flex; align-items: center; gap: 6px; font-weight: 700; color: var(--indigo); }
.ai__view { font-size: 12px; color: var(--text-3); }
.ai__chips { margin-left: auto; display: flex; gap: 6px; flex-wrap: wrap; }
.ai__chip { height: 24px; padding: 0 10px; border-radius: 9999px; font: inherit; font-size: 12px; cursor: pointer; color: var(--c);
  background: color-mix(in srgb, var(--c) 10%, transparent); border: 1.5px solid color-mix(in srgb, var(--c) 28%, transparent); }
.ai__chip.on { background: color-mix(in srgb, var(--c) 24%, transparent); border-color: var(--c); font-weight: 700; }
.ai__chip:disabled { opacity: 0.5; cursor: not-allowed; }
.ai__answer { display: flex; align-items: center; gap: 10px; margin-top: 12px; font-size: 12px; color: var(--text-3); }
.ai__answer b { font-size: 17px; color: var(--green); }
.ai__steps { list-style: none; position: relative; margin: 12px 0 0; padding: 0; }
.ai__steps li { position: relative; display: flex; gap: 12px; padding-bottom: 12px; }
.ai__steps li::before { content: ''; position: absolute; left: 10px; top: 24px; bottom: 2px; width: 1px; background: var(--indigo-border); }
.ai__steps li:last-child { padding-bottom: 10px; }
.ai__steps li:last-child::before { display: none; }
.ai__n { flex: 0 0 21px; height: 21px; display: grid; place-items: center; border-radius: 50%; font-size: 11.5px; font-weight: 700;
  color: var(--indigo); background: var(--indigo-dim); border: 1px solid var(--indigo-border); }
.ai__t { flex: 1; padding-top: 1px; font-size: 13.5px; line-height: 1.75; color: var(--text-1); white-space: pre-wrap; }
.ai__empty { display: flex; align-items: center; gap: 10px; margin-top: 10px; font-size: 13px; color: var(--text-2); }
</style>
