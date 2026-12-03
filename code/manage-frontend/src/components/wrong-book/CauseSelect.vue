<template>
  <div class="pk" :class="{ 'is-disabled': disabled }">
    <div class="pk__grid">
      <button
        v-for="o in options" :key="o.code" type="button" class="pk__opt" :class="{ 'is-on': modelValue.mode === 'pick' && modelValue.code === o.code }"
        :style="{ '--c': powerColor(o.power) }" :disabled="disabled" @click="pick(o.code)" @mouseenter="hover = o.code" @mouseleave="hover = null"
      >
        <SvgIcon :name="(o.power && POWER_ICONS[o.power]) || 'wb_alert'" :size="16" />
        <span class="pk__name">{{ o.name }}</span>
      </button>
      <div class="pk__more">
        <button type="button" class="pk__opt pk__opt--dash" :class="{ 'is-on': modelValue.mode === 'custom' }" :disabled="disabled" style="--c: var(--indigo)" @click="chooseCustom">
          <SvgIcon name="edit" :size="15" /><span class="pk__name">其他，我自己写</span>
        </button>
        <button type="button" class="pk__opt pk__opt--dash" :class="{ 'is-on': modelValue.mode === 'unsure' }" :disabled="disabled" style="--c: var(--indigo)" @click="chooseUnsure">
          <SvgIcon name="sparkle" :size="15" /><span class="pk__name">不确定，让 AI 判断</span>
        </button>
      </div>
    </div>

    <div v-if="modelValue.mode === 'custom'" class="pk__custom">
      <el-input
        :model-value="modelValue.text" :maxlength="CUSTOM_MAX" show-word-limit :disabled="disabled" placeholder="写下你觉得自己错在哪（至少 2 个字）"
        @update:model-value="(t: string) => emit('update:modelValue', { ...modelValue, text: t })" @keyup.enter="commitCustom"
      />
      <el-button v-if="showSave" type="primary" :disabled="disabled || !isCauseFilled(modelValue)" :loading="loading" @click="commitCustom">保存</el-button>
    </div>
    <!-- 说明：悬停 / 选中的错因是什么意思，选之前就看得懂 -->
    <div v-else-if="hintOption" class="pk__hint" :title="hintOption.desc || undefined" :style="{ '--c': powerColor(hintOption.power) }">
      <b>{{ hintOption.name }}</b><template v-if="hintOption.power"> · 对应「{{ POWER_NAMES[hintOption.power] }}」</template><template v-if="hintOption.desc"> · {{ hintOption.desc }}</template>
    </div>
    <div v-else-if="modelValue.mode === 'unsure'" class="pk__hint">先不选也可以，之后复习做错时 AI 会帮你判断。</div>
    <div v-else class="pk__hint pk__hint--empty">点一个最接近的原因；都不像，可以自己写，或交给 AI。</div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { POWER_ICONS, POWER_NAMES, powerColor } from '@/views/wrong-book/constants'
import { CUSTOM_MAX, isCauseFilled, type CauseChoice } from './causeChoice'

export interface CauseOption { code: string; name: string; power?: string | null; desc?: string | null }

/** 错因选择器：每个错因一张可点的卡片（带五力色和图标），悬停 / 选中时下面说明它的意思；最后两项是「自己写」和「不确定，让 AI 判断」。
 *  录入确认页只改草稿；详情页监听 commit：选字典项 / 不确定时立刻触发，手写点「保存」或回车时触发 */
const props = defineProps<{ modelValue: CauseChoice; options: CauseOption[]; disabled?: boolean; loading?: boolean; showSave?: boolean }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: CauseChoice): void; (e: 'commit', v: CauseChoice): void }>()

const hover = ref<string | null>(null)
const hintOption = computed(() => props.options.find((o) => o.code === (hover.value ?? (props.modelValue.mode === 'pick' ? props.modelValue.code : null))))

function pick(code: string) {
  const next: CauseChoice = { mode: 'pick', code, text: '' }
  emit('update:modelValue', next)
  emit('commit', next)
}
function chooseUnsure() {
  const next: CauseChoice = { mode: 'unsure', code: null, text: '' }
  emit('update:modelValue', next)
  emit('commit', next)
}
function chooseCustom() {
  emit('update:modelValue', { mode: 'custom', code: null, text: props.modelValue.text })   // 手写：等输入完再提交
}
function commitCustom() {
  if (isCauseFilled(props.modelValue)) emit('commit', props.modelValue)
}
</script>

<style scoped>
.pk { flex: 1 1 100%; min-width: 0; padding: 14px; border: 1px solid var(--border); border-radius: 10px; background: var(--bg-card, transparent); }
.pk.is-disabled { opacity: .6; }
.pk__grid { display: flex; flex-wrap: wrap; gap: 8px; }   /* 一行四个；最后一行不足四个时，剩下的标签拉伸铺满 */
.pk__opt { --c: var(--text-3); position: relative; flex: 1 1 calc((100% - 24px) / 4); display: flex; align-items: center; gap: 6px; min-width: 0; padding: 9px 10px; border: 1px solid var(--border); border-radius: 8px; background: transparent; font: inherit; font-size: 13.5px; color: var(--text-1); text-align: left; cursor: pointer; transition: border-color .12s, background .12s; }
.pk__opt:hover:not(:disabled) { border-color: color-mix(in srgb, var(--c) 55%, transparent); background: color-mix(in srgb, var(--c) 6%, transparent); }
.pk__opt:disabled { cursor: not-allowed; }
.pk__opt svg { flex-shrink: 0; color: var(--c); }
.pk__opt.is-on { border-color: var(--c); background: color-mix(in srgb, var(--c) 11%, transparent); font-weight: 600; }
.pk__opt.is-on::after { content: '✓'; margin-left: auto; font-size: 12px; font-weight: 700; color: var(--c); }
.pk__name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pk__more { display: contents; }
.pk__opt--dash { border-style: dashed; color: var(--text-2); }
.pk__opt--dash.is-on { border-style: solid; color: var(--text-1); }
.pk__hint { --c: var(--text-3); margin-top: 12px; padding: 8px 12px; box-sizing: border-box; height: 36px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;   /* 固定一行高：悬停切换说明时不改变高度，否则下方内容和滚动条会跟着抖，鼠标下的按钮来回切换 */
  border-radius: 8px; font-size: 12.5px; line-height: 1.6; color: var(--text-2); background: color-mix(in srgb, var(--c) 8%, transparent); }
.pk__hint b { font-weight: 600; color: var(--c); }
.pk__hint--empty { color: var(--text-3); }
.pk__custom { display: flex; gap: 8px; margin-top: 12px; }
</style>
