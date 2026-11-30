<template>
  <div v-if="!logs.length" class="wb-muted rl__empty">还没有复习记录。到期后在「今日复习」里作答，这里就会出现你的进步轨迹。</div>
  <div v-else class="rl">
    <!-- 1. 一句话结论：先回答「我进步了吗」 -->
    <div class="rl__verdict" :style="{ '--c': insight.color }">
      <b class="rl__vtitle"><span class="rl__varrow">{{ insight.icon }}</span>{{ insight.title }}</b>
      <span class="rl__vtext">{{ insight.text }}</span>
    </div>

    <!-- 2. 最近表现：一眼看出对错分布与连对 -->
    <div v-if="recent.length" class="rl__recent">
      <span class="rl__label">最近表现</span>
      <span class="rl__dots">
        <i v-for="(l, i) in recent" :key="i" class="rl__dot" :style="{ '--c': RESULT[l.result].color }" :title="`${full(l.created_at)} · ${RESULT[l.result].text}`">{{ RESULT[l.result].glyph }}</i>
      </span>
      <span class="wb-muted rl__streak">连续做对 <b class="wb-mono">{{ detail.correct_streak }}</b> 次 · 累计 <b class="wb-mono">{{ detail.review_correct }}/{{ detail.review_total }}</b> 对</span>
    </div>

    <!-- 3. 掌握度走势：折线 + 攻克线，点的颜色 = 当次结果 -->
    <section class="rl__sec">
      <h4>掌握度走势</h4>
      <svg class="rl__chart" :viewBox="`0 0 ${W} ${H}`" role="img" aria-label="掌握度走势">
        <defs>
          <linearGradient id="rl-area" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="var(--indigo)" stop-opacity=".22" /><stop offset="100%" stop-color="var(--indigo)" stop-opacity="0" />
          </linearGradient>
        </defs>
        <g v-for="g in [0, 0.5, 1]" :key="g">
          <line :x1="PL" :x2="W - PR" :y1="yOf(g)" :y2="yOf(g)" class="rl__grid" />
          <text :x="PL - 6" :y="yOf(g) + 4" class="rl__axis" text-anchor="end">{{ g * 100 }}</text>
        </g>
        <g v-if="threshold != null">
          <line :x1="PL" :x2="W - PR" :y1="yOf(threshold)" :y2="yOf(threshold)" class="rl__goal" />
          <text :x="W - PR" :y="yOf(threshold) - 5" class="rl__goal-t" text-anchor="end">已攻克线 {{ Math.round(threshold * 100) }}%</text>
        </g>
        <path v-if="pts.length > 1" :d="areaPath" fill="url(#rl-area)" />
        <polyline v-if="pts.length > 1" :points="pts.map(p => `${p.x},${p.y}`).join(' ')" class="rl__line" />
        <g v-for="(p, i) in pts" :key="i">
          <title>{{ full(p.l.created_at) }} · {{ logText(p.l) }} · 掌握 {{ pct(p.l.mastery_after) }}%</title>
          <circle :cx="p.x" :cy="p.y" r="5" class="rl__pt" :style="{ '--c': pointColor(p.l) }" />
          <text :x="p.x" :y="p.y - 10" class="rl__val" text-anchor="middle">{{ pct(p.l.mastery_after) }}</text>
          <text :x="p.x" :y="H - 18" class="rl__axis" text-anchor="middle">{{ day(p.l.created_at) }}</text>
          <text :x="p.x" :y="H - 4" class="rl__axis rl__axis--stage" text-anchor="middle">{{ p.stageLabel }}</text>
        </g>
      </svg>
    </section>

    <!-- 4. 复习轨迹：按日期分组，卡片带变化徽章 -->
    <section class="rl__sec">
      <h4>复习轨迹</h4>
      <div v-for="g in groups" :key="g.date" class="rl__group">
        <div class="rl__date"><span>{{ g.date }}</span></div>
        <article v-for="(l, i) in g.items" :key="i" class="rl__card" :style="{ '--c': pointColor(l) }">
          <i class="rl__ic">{{ l.method === 'manual' ? '⚑' : RESULT[l.result].glyph }}</i>
          <div class="rl__main">
            <div class="rl__row">
              <b class="rl__title">{{ l.method === 'manual' ? '手动标记已掌握' : RESULT[l.result].text }}</b>
              <WbTag v-if="l.method !== 'manual'" :color="METHOD[l.method]?.color">{{ METHOD[l.method]?.text ?? l.method }}</WbTag>
              <span class="wb-mono wb-muted rl__time">{{ dayjs(l.created_at).format('HH:mm') }}</span>
            </div>
            <div class="rl__row rl__meta">
              <span class="wb-muted">掌握 {{ pct(l.mastery_before) }}% → <b class="wb-mono" :style="{ color: masteryColor(l.mastery_after) }">{{ pct(l.mastery_after) }}%</b></span>
              <span v-if="delta(l) !== 0" class="rl__delta" :class="delta(l) > 0 ? 'is-up' : 'is-down'">{{ delta(l) > 0 ? '▲ +' : '▼ ' }}{{ delta(l) }}%</span>
              <span v-if="l.stage_after !== l.stage_before" class="rl__stage" :class="l.stage_after > l.stage_before ? 'is-up' : 'is-down'">
                第 {{ l.stage_before }} 轮 → 第 {{ l.stage_after }} 轮 · {{ l.stage_after > l.stage_before ? '升级' : '退回' }}
              </span>
            </div>
            <div v-if="l.method === 'manual'" class="wb-muted rl__note">不计入复习次数</div>
          </div>
        </article>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import dayjs from 'dayjs'
import WbTag from './WbTag.vue'
import type { WrongItemDetail } from '@/api/wrongBook'
import { masteryColor } from '@/views/wrong-book/constants'

type Log = WrongItemDetail['review_logs'][number]
const props = defineProps<{ detail: WrongItemDetail }>()

const RESULT: Record<string, { text: string; glyph: string; color: string }> = {
  correct: { text: '做对了', glyph: '✓', color: 'var(--green)' },
  wrong: { text: '做错了', glyph: '✕', color: 'var(--amber)' },
  unknown: { text: '不会做', glyph: '?', color: 'var(--text-3)' },
}
const METHOD: Record<string, { text: string; color: string }> = {
  review: { text: '今日复习', color: 'var(--indigo)' },
  practice: { text: '举一反三', color: 'var(--purple)' },
  training: { text: '平台再遇到', color: 'var(--teal, var(--indigo))' },
  paper: { text: '线下回录', color: 'var(--amber)' },
}
const MANUAL_COLOR = 'var(--indigo)'
const pointColor = (l: Log) => (l.method === 'manual' ? MANUAL_COLOR : RESULT[l.result]?.color ?? 'var(--text-3)')
const logText = (l: Log) => (l.method === 'manual' ? '手动标记已掌握' : `${METHOD[l.method]?.text ?? l.method} · ${RESULT[l.result]?.text}`)
const pct = (v: number) => Math.round(v * 100)
const delta = (l: Log) => pct(l.mastery_after) - pct(l.mastery_before)
const day = (t: string) => dayjs(t).format('MM-DD')
const full = (t: string) => dayjs(t).format('MM-DD HH:mm')

const logs = computed(() => props.detail.review_logs)                       // 新 → 旧
const real = computed(() => logs.value.filter(l => l.method !== 'manual'))   // 手动标记不算复习
const threshold = computed(() => props.detail.mastery_threshold ?? null)
const recent = computed(() => real.value.slice(0, 8).reverse())              // 最近 8 次，左旧右新

/** 结论：最近最多 4 次复习里的掌握度变化 + 下一步 */
const insight = computed(() => {
  const d = props.detail, r = real.value
  if (d.status === 'mastered') {
    return { icon: '★', title: '已攻克', color: 'var(--green)', text: r.length ? `掌握度 ${pct(d.mastery_prob)}%，共复习 ${r.length} 次，做对 ${d.review_correct} 次。` : `已手动标记为掌握，掌握度 ${pct(d.mastery_prob)}%。` }
  }
  const next = d.next_review_at ? `下次复习 ${day(d.next_review_at)}。` : ''
  const gap = threshold.value != null && d.mastery_prob < threshold.value ? `离攻克线还差 ${pct(threshold.value - d.mastery_prob)}%，` : ''
  if (r.length < 2) {
    return { icon: '●', title: '刚开始', color: 'var(--indigo)', text: `才复习 ${r.length} 次，再多练几次就能看出趋势。${gap}${next}` }
  }
  const win = r.slice(0, 4)
  const ok = win.filter(l => l.result === 'correct').length
  const change = pct(win[0].mastery_after) - pct(win[win.length - 1].mastery_before)
  const head = `最近 ${win.length} 次对 ${ok} 次，掌握度 ${pct(win[win.length - 1].mastery_before)}% → ${pct(win[0].mastery_after)}%。`
  if (change >= 5) return { icon: '▲', title: '进步中', color: 'var(--green)', text: `${head}${gap}${next}` }
  if (change <= -5) return { icon: '▼', title: '在退步', color: 'var(--amber)', text: `${head}建议先回看解答再练。${next}` }
  return { icon: '●', title: '原地踏步', color: 'var(--text-2)', text: `${head}${gap}${next}` }
})

// ── 走势图 ──
const W = 560, H = 190, PL = 30, PR = 12, PT = 22, PB = 40
const yOf = (v: number) => PT + (1 - v) * (H - PT - PB)
const pts = computed(() => {
  const arr = [...logs.value].reverse().slice(-10)   // 最多画最近 10 次，从旧到新
  const n = arr.length, span = W - PL - PR - 20
  return arr.map((l, i) => ({
    l, x: n === 1 ? (PL + W - PR) / 2 : PL + 10 + (span * i) / (n - 1), y: yOf(l.mastery_after),
    stageLabel: `第${l.stage_after}轮`,
  }))
})
const areaPath = computed(() => {
  const p = pts.value; if (p.length < 2) return ''
  return `M${p[0].x},${yOf(0)} L${p.map(q => `${q.x},${q.y}`).join(' L')} L${p[p.length - 1].x},${yOf(0)} Z`
})

// ── 轨迹分组 ──
const groups = computed(() => {
  const m = new Map<string, Log[]>()
  for (const l of logs.value) {
    const k = dayjs(l.created_at).format('YYYY-MM-DD')
    ;(m.get(k) ?? m.set(k, []).get(k)!).push(l)
  }
  const today = dayjs().format('YYYY-MM-DD'), yest = dayjs().subtract(1, 'day').format('YYYY-MM-DD')
  return [...m].map(([k, items]) => ({ date: k === today ? '今天' : k === yest ? '昨天' : dayjs(k).format('MM-DD'), items }))
})
</script>

<style scoped>
.rl { display: flex; flex-direction: column; gap: 18px; }
.rl__empty { padding: 28px 8px; text-align: center; font-size: 13px; line-height: 1.7; }
.rl__verdict { --c: var(--indigo); display: flex; flex-direction: column; gap: 4px; padding: 12px 14px; border-radius: 6px; border-left: 3px solid var(--c); background: color-mix(in srgb, var(--c) 9%, transparent); }
.rl__vtitle { display: flex; align-items: center; gap: 6px; font-size: 15px; color: var(--c); }
.rl__varrow { font-size: 12px; }
.rl__vtext { font-size: 13px; line-height: 1.7; color: var(--text-1); }
.rl__recent { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.rl__label { font-size: 12.5px; font-weight: 600; color: var(--text-2); }
.rl__dots { display: inline-flex; gap: 6px; }
.rl__dot { --c: var(--text-3); display: grid; place-items: center; width: 22px; height: 22px; border-radius: 50%; font-style: normal; font-size: 12px; font-weight: 700; color: #fff; background: var(--c); }
.rl__streak { font-size: 12.5px; margin-left: auto; }
.rl__sec h4 { margin: 0 0 8px; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-3); }
.rl__chart { display: block; width: 100%; height: auto; }
.rl__grid { stroke: var(--border); stroke-width: 1; }
.rl__axis { font-size: 10.5px; fill: var(--text-3); }
.rl__axis--stage { font-size: 10px; opacity: .85; }
.rl__goal { stroke: var(--green); stroke-width: 1.2; stroke-dasharray: 5 4; }
.rl__goal-t { font-size: 10.5px; fill: var(--green); }
.rl__line { fill: none; stroke: var(--indigo); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.rl__pt { fill: var(--c); stroke: var(--bg-card, #fff); stroke-width: 2; }
.rl__val { font-size: 10.5px; font-weight: 600; fill: var(--text-2); }
.rl__group + .rl__group { margin-top: 12px; }
.rl__date { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; font-size: 12px; font-weight: 600; color: var(--text-3); }
.rl__date::after { content: ''; flex: 1; height: 1px; background: linear-gradient(90deg, var(--border-strong, var(--border)), transparent); }
.rl__card { --c: var(--text-3); display: flex; gap: 12px; padding: 10px 12px; border-radius: 6px; border: 1px solid var(--border); background: color-mix(in srgb, var(--c) 4%, transparent); }
.rl__card + .rl__card { margin-top: 8px; }
.rl__ic { flex-shrink: 0; display: grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; font-style: normal; font-size: 14px; font-weight: 700; color: var(--c); background: color-mix(in srgb, var(--c) 14%, transparent); }
.rl__main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.rl__row { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.rl__title { font-size: 14px; color: var(--text-1); }
.rl__time { margin-left: auto; font-size: 12px; }
.rl__meta { font-size: 12.5px; }
.rl__delta, .rl__stage { padding: 1px 8px; border-radius: 9999px; font-size: 12px; font-weight: 600; }
.is-up { color: var(--green); background: color-mix(in srgb, var(--green) 12%, transparent); }
.is-down { color: var(--amber); background: color-mix(in srgb, var(--amber) 14%, transparent); }
.rl__note { font-size: 12px; }
</style>
