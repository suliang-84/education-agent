<script setup lang="ts">
// 背景光尘：铺满父容器的一块 canvas，20~40 颗极小、极淡、缓慢上浮的光点（有景深：越小越慢越淡）。
// 只在暗色主题启用；pointer-events: none，放在内容层下面；页面不可见 / 用户设置「减少动效」时不绘制。
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'

const props = defineProps<{ active: boolean }>()
const cvs = ref<HTMLCanvasElement>()

interface Dust { x: number; y: number; r: number; d: number; vy: number; ph: number; sw: number; hue: 0 | 1 }
let ctx: CanvasRenderingContext2D | null = null
let W = 0, H = 0, dpr = 1
let dust: Dust[] = []
let raf = 0, last = 0
const sprites: HTMLCanvasElement[] = []
let ro: ResizeObserver | null = null
const reduce = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches

function makeSprite(rgb: string): HTMLCanvasElement {
  const c = document.createElement('canvas'); c.width = c.height = 64
  const g = c.getContext('2d')!
  const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32)
  grd.addColorStop(0, `rgba(${rgb},1)`); grd.addColorStop(0.25, `rgba(${rgb},0.55)`); grd.addColorStop(1, `rgba(${rgb},0)`)
  g.fillStyle = grd; g.fillRect(0, 0, 64, 64)
  return c
}

function seed() {
  const n = Math.max(16, Math.min(40, Math.round((W * H) / 42000)))
  dust = Array.from({ length: n }, () => {
    const d = 0.3 + Math.random() * 0.7                 // 景深：1 = 近（大 / 快 / 亮）
    return { x: Math.random() * W, y: Math.random() * H, r: 1.2 + d * 3.2, d, vy: -(3 + d * 9), ph: Math.random() * 6.28, sw: 4 + Math.random() * 10, hue: Math.random() < 0.7 ? 0 : 1 }
  })
}

function resize() {
  const el = cvs.value; if (!el) return
  const p = el.parentElement; if (!p) return
  W = p.clientWidth; H = p.clientHeight; dpr = Math.min(window.devicePixelRatio || 1, 1.5)
  el.width = Math.round(W * dpr); el.height = Math.round(H * dpr)
  ctx?.setTransform(dpr, 0, 0, dpr, 0, 0)
  seed()
}

function frame(t: number) {
  raf = requestAnimationFrame(frame)
  if (!ctx) return
  const dt = Math.min(0.05, (t - last) / 1000 || 0); last = t
  ctx.clearRect(0, 0, W, H)
  for (const p of dust) {
    p.y += p.vy * dt
    p.ph += dt * (0.4 + p.d * 0.5)
    if (p.y < -10) { p.y = H + 10; p.x = Math.random() * W }
    const x = p.x + Math.sin(p.ph) * p.sw
    const tw = 0.6 + 0.4 * Math.sin(p.ph * 1.7)          // 轻微闪烁
    ctx.globalAlpha = (0.10 + p.d * 0.22) * tw
    const s = p.r * 4
    ctx.drawImage(sprites[p.hue], x - s / 2, p.y - s / 2, s, s)
  }
  ctx.globalAlpha = 1
}

function start() { if (raf || reduce || !props.active || document.hidden) return; last = performance.now(); raf = requestAnimationFrame(frame) }
function stop() { if (raf) cancelAnimationFrame(raf); raf = 0; ctx?.clearRect(0, 0, W, H) }
function onVis() { document.hidden ? stop() : start() }

watch(() => props.active, v => (v ? start() : stop()))

onMounted(() => {
  ctx = cvs.value?.getContext('2d') ?? null
  sprites.push(makeSprite('222,226,255'), makeSprite('150,160,240'))
  resize()
  ro = new ResizeObserver(resize); cvs.value?.parentElement && ro.observe(cvs.value.parentElement)
  document.addEventListener('visibilitychange', onVis)
  start()
})
onBeforeUnmount(() => { stop(); ro?.disconnect(); document.removeEventListener('visibilitychange', onVis) })
</script>

<template>
  <canvas ref="cvs" class="ambient-dust" aria-hidden="true" />
</template>

<style scoped>
.ambient-dust { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 0; }
</style>
