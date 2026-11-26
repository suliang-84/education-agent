<script setup lang="ts">
// 侧栏光点：鼠标在侧栏里移动时，在指针附近生成几颗缓慢上浮、渐隐的小光点（薰衣草白）。
// canvas 铺满 <aside>，放在侧栏内容之上（pointer-events: none，不挡点击）；由父组件调用 burst(x, y) 触发。
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'

const props = defineProps<{ active: boolean }>()
const cvs = ref<HTMLCanvasElement>()

interface Spark { x: number; y: number; vx: number; vy: number; r: number; life: number; age: number; hue: 0 | 1 }
let ctx: CanvasRenderingContext2D | null = null
let W = 0, H = 0, dpr = 1
const sparks: Spark[] = []
let raf = 0, last = 0, lastEmit = 0
const sprites: HTMLCanvasElement[] = []
let ro: ResizeObserver | null = null
const reduce = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches
const MAX = 36

function makeSprite(rgb: string): HTMLCanvasElement {
  const c = document.createElement('canvas'); c.width = c.height = 32
  const g = c.getContext('2d')!
  const grd = g.createRadialGradient(16, 16, 0, 16, 16, 16)
  grd.addColorStop(0, `rgba(${rgb},1)`); grd.addColorStop(0.3, `rgba(${rgb},0.6)`); grd.addColorStop(1, `rgba(${rgb},0)`)
  g.fillStyle = grd; g.fillRect(0, 0, 32, 32)
  return c
}

function resize() {
  const el = cvs.value; const p = el?.parentElement; if (!el || !p) return
  W = p.clientWidth; H = p.clientHeight; dpr = Math.min(window.devicePixelRatio || 1, 1.5)
  el.width = Math.round(W * dpr); el.height = Math.round(H * dpr)
  ctx?.setTransform(dpr, 0, 0, dpr, 0, 0)
}

function frame(t: number) {
  const dt = Math.min(0.05, (t - last) / 1000 || 0); last = t
  if (!ctx) return
  ctx.clearRect(0, 0, W, H)
  for (let i = sparks.length - 1; i >= 0; i--) {
    const s = sparks[i]; s.age += dt
    if (s.age >= s.life) { sparks.splice(i, 1); continue }
    s.x += s.vx * dt; s.y += s.vy * dt; s.vx *= 0.99
    const k = s.age / s.life
    ctx.globalAlpha = Math.sin(Math.PI * Math.min(1, k * 1.15)) * 0.75   // 先亮后淡
    const size = s.r * 5 * (1 - k * 0.4)
    ctx.drawImage(sprites[s.hue], s.x - size / 2, s.y - size / 2, size, size)
  }
  ctx.globalAlpha = 1
  raf = sparks.length ? requestAnimationFrame(frame) : 0       // 没有光点就停，不空转
}

function burst(x: number, y: number) {
  if (!props.active || reduce || document.hidden) return
  const now = performance.now()
  if (now - lastEmit < 55) return                              // 限频：约每秒 18 次
  lastEmit = now
  for (let i = 0; i < 2 && sparks.length < MAX; i++) {
    sparks.push({
      x: x + (Math.random() - 0.5) * 26, y: y + (Math.random() - 0.5) * 18,
      vx: (Math.random() - 0.5) * 14, vy: -(10 + Math.random() * 22),
      r: 0.8 + Math.random() * 1.4, life: 0.9 + Math.random() * 0.9, age: 0, hue: Math.random() < 0.65 ? 0 : 1,
    })
  }
  if (!raf) { last = now; raf = requestAnimationFrame(frame) }
}

watch(() => props.active, v => { if (!v) { sparks.length = 0; ctx?.clearRect(0, 0, W, H) } })
defineExpose({ burst })

onMounted(() => {
  ctx = cvs.value?.getContext('2d') ?? null
  sprites.push(makeSprite('230,233,255'), makeSprite('160,170,245'))
  resize()
  ro = new ResizeObserver(resize); cvs.value?.parentElement && ro.observe(cvs.value.parentElement)
})
onBeforeUnmount(() => { if (raf) cancelAnimationFrame(raf); ro?.disconnect() })
</script>

<template>
  <canvas ref="cvs" class="sidebar-sparks" aria-hidden="true" />
</template>

<style scoped>
.sidebar-sparks { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 3; }
</style>
