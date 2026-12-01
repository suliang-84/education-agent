import * as THREE from 'three'
import { INDICATORS, solutionColor } from '../spec/indicators'
import { CSS2DObject } from 'three/examples/jsm/renderers/CSS2DRenderer.js'
import type { Num, Vec3 } from '../spec/types'
import type { Simulation } from '../solver/simulation'
import type { AnyPart, Built } from './parts'
import { col, DEG, segment, vec, type Updater } from './util'
import { TONES, type ToneEntry } from './sound'

/** 学科套件：电路元件、化学仪器。返回 undefined 表示不是套件里的部件 */
export function makeKit(p: AnyPart, sim: Simulation, updaters: Updater[]): Built | undefined {
  const val = (n: Num) => sim.value(n)
  switch (p.part) {
    // ───────── 电路 ─────────
    case 'battery': {
      // 电池符号：长线 = 正极，短而粗的线 = 负极
      const g = new THREE.Group(), pv = new THREE.Group()
      const plate = (x: number, h: number, w: number, c: string) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, 0.1), new THREE.MeshStandardMaterial({ color: c })); m.position.x = x; return m }
      pv.add(plate(-0.14, 0.7, 0.05, '#e5484d'), plate(0.14, 0.4, 0.09, '#3b4252'))
      pv.add(label('+', -0.3, 0.45), label('−', 0.3, 0.45))
      g.add(pv); updaters.push(() => pv.position.copy(vec(sim, p.pos))); return { obj: g, primary: pv }
    }
    case 'resistor': {
      const pv = new THREE.Group(), len = p.length ?? 1
      pv.add(new THREE.Mesh(new THREE.BoxGeometry(len, 0.3, 0.08), new THREE.MeshStandardMaterial({ color: '#d9892b' })))
      const g = new THREE.Group(); g.add(pv); updaters.push(() => pv.position.copy(vec(sim, p.pos))); return { obj: g, primary: pv }
    }
    case 'bulb': {
      const pv = new THREE.Group(), r = p.radius ?? 0.3
      const glass = new THREE.Mesh(new THREE.SphereGeometry(r, 32, 24), new THREE.MeshStandardMaterial({ color: '#d9dee6', emissive: new THREE.Color('#ffd43b'), emissiveIntensity: 0, transparent: true, opacity: 0.9 }))
      const halo = new THREE.Mesh(new THREE.SphereGeometry(r * 2.1, 24, 18), new THREE.MeshBasicMaterial({ color: '#ffe066', transparent: true, opacity: 0, depthWrite: false }))
      pv.add(glass, halo)
      const light = new THREE.PointLight('#ffd43b', 0, 6); pv.add(light)
      const g = new THREE.Group(); g.add(pv)
      updaters.push(() => {
        pv.position.copy(vec(sim, p.pos))
        const b = Math.min(1, Math.max(0, val(p.brightness)))
        const m = glass.material as THREE.MeshStandardMaterial; m.emissiveIntensity = b * 1.6
        ;(halo.material as THREE.MeshBasicMaterial).opacity = b * 0.32; light.intensity = b * 2.2
      })
      return { obj: g, primary: pv }
    }
    case 'switch': {
      const g = new THREE.Group()
      const post = (c: string) => new THREE.Mesh(new THREE.SphereGeometry(0.07, 16, 12), new THREE.MeshStandardMaterial({ color: c }))
      const p1 = post('#3b4252'), p2 = post('#3b4252'); g.add(p1, p2)
      const lever = segment(col(p.color, '#3b4252'), 0.035, false, false); g.add(lever.root)
      updaters.push(() => {
        const a = vec(sim, p.from), b = vec(sim, p.to); p1.position.copy(a); p2.position.copy(b)
        const closed = val(p.closed) > 0, d = b.clone().sub(a)
        // 打开时刀闸以 from 为轴抬起 35°
        const tip = closed ? b.clone() : a.clone().add(d.clone().applyAxisAngle(new THREE.Vector3(0, 0, 1), 35 * DEG))
        lever.set(a, tip)
      })
      return { obj: g }
    }
    case 'meter': {
      const pv = new THREE.Group(), R = p.radius ?? 0.55
      const disc = new THREE.Mesh(new THREE.CylinderGeometry(R, R, 0.06, 40), new THREE.MeshStandardMaterial({ color: '#f1f3f7' })); disc.rotation.x = Math.PI / 2
      const rim = new THREE.Mesh(new THREE.TorusGeometry(R, 0.03, 10, 48), new THREE.MeshStandardMaterial({ color: '#3b4252' })); rim.position.z = 0.03
      const needle = segment('#e5484d', 0.025, false, false)
      pv.add(disc, rim, needle.root)
      const tag = label(p.label, 0, R * 0.5); const reading = label('', 0, -R * 0.62); pv.add(tag, reading)
      for (let i = 0; i <= 4; i++) { const a = (-60 + 30 * i) * DEG; const tick = segment('#6b7686', 0.012, false, false); tick.set(new THREE.Vector3(Math.sin(a) * R * 0.82, Math.cos(a) * R * 0.82 - R * 0.35, 0.04), new THREE.Vector3(Math.sin(a) * R * 0.95, Math.cos(a) * R * 0.95 - R * 0.35, 0.04)); pv.add(tick.root) }
      const g = new THREE.Group(); g.add(pv)
      updaters.push(() => {
        pv.position.copy(vec(sim, p.pos))
        const v = val(p.value), t = Math.min(1, Math.max(0, (v - p.min) / (p.max - p.min || 1))), a = (-60 + 120 * t) * DEG
        const o = new THREE.Vector3(0, -R * 0.35, 0.05)
        needle.set(o, new THREE.Vector3(Math.sin(a) * R * 0.78, Math.cos(a) * R * 0.78 - R * 0.35, 0.05))
        ;(reading.element as HTMLElement).textContent = Number.isFinite(v) ? v.toFixed(2) : '—'
      })
      return { obj: g, primary: pv }
    }
    case 'flow': {
      const pts = p.points as Vec3[], N = 36
      const g = new THREE.Points(new THREE.BufferGeometry(), new THREE.PointsMaterial({ color: col(p.color, '#2f9e44'), size: 0.14, sizeAttenuation: true, transparent: true, opacity: 0.95 }))
      const pos = new Float32Array(N * 3); g.geometry.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.frustumCulled = false
      updaters.push(() => {
        const v = pts.map(q => vec(sim, q)); if (p.closed) v.push(v[0])
        const seg = v.slice(1).map((b, i) => v[i].distanceTo(b)), total = seg.reduce((x, y) => x + y, 0) || 1e-6
        const spacing = total / N, speed = val(p.speed), shift = Number.isFinite(speed) ? (sim.t * speed) % total : 0
        for (let k = 0; k < N; k++) {
          let d = (((k * spacing + shift) % total) + total) % total, i = 0
          while (i < seg.length - 1 && d > seg[i]) { d -= seg[i]; i++ }
          const q = v[i].clone().lerp(v[i + 1], seg[i] ? d / seg[i] : 0); pos.set([q.x, q.y, q.z + 0.05], k * 3)
        }
        ;(g.geometry.attributes.position as THREE.BufferAttribute).needsUpdate = true
      })
      return { obj: g }
    }
    // ───────── 粒子与场 ─────────
    case 'particles': {
      const N = p.count as number, [W, H, D] = p.size as [number, number, number]
      let seed = 1234567; const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296)
      const pos = new Float32Array(N * 3), dir = new Float32Array(N * 3)
      const reset = () => {
        seed = 1234567
        for (let i = 0; i < N; i++) {
          pos.set([(rnd() - 0.5) * W, (rnd() - 0.5) * H, (rnd() - 0.5) * D], i * 3)
          const a = rnd() * Math.PI * 2, b = Math.acos(2 * rnd() - 1), sp = 0.5 + rnd()       // 每个粒子速率略有差异（0.5～1.5 倍）
          dir.set([Math.sin(b) * Math.cos(a) * sp, Math.cos(b) * sp, Math.sin(b) * Math.sin(a) * sp], i * 3)
        }
      }
      reset()
      const pts = new THREE.Points(new THREE.BufferGeometry(), new THREE.PointsMaterial({ color: col(p.color, '#e5484d'), size: (p.radius ?? 0.07) * 2, sizeAttenuation: true }))
      pts.geometry.setAttribute('position', new THREE.BufferAttribute(pos, 3)); pts.frustumCulled = false
      const box = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(W, H, D)), new THREE.LineBasicMaterial({ color: 0x8892a0 }))
      const pv = new THREE.Group(); pv.add(pts, box)
      let last = sim.t
      updaters.push(() => {
        pv.position.copy(vec(sim, p.pos))
        const dt = sim.t - last; last = sim.t
        if (dt < 0) return reset()                         // 实验被重置
        if (dt <= 0 || dt > 0.2) return
        const v = Math.max(0, val(p.speed)), half = [W / 2, H / 2, D / 2]
        for (let i = 0; i < N; i++) for (let k = 0; k < 3; k++) {
          const j = i * 3 + k; pos[j] += dir[j] * v * dt
          if (pos[j] > half[k]) { pos[j] = half[k]; dir[j] = -Math.abs(dir[j]) } else if (pos[j] < -half[k]) { pos[j] = -half[k]; dir[j] = Math.abs(dir[j]) }
        }
        ;(pts.geometry.attributes.position as THREE.BufferAttribute).needsUpdate = true
      })
      return { obj: pv, primary: pv }
    }
    case 'vectorfield': {
      const [W, H] = p.size as [number, number], nx = p.nx as number, ny = p.ny as number, cw = W / nx, ch = H / ny
      const root = new THREE.Group(), cells: ReturnType<typeof segment>[] = []
      for (let i = 0; i < nx * ny; i++) { const s = segment(col(p.color, '#4f7cff'), 0.018, false, true); root.add(s.root); cells.push(s) }
      const pv = new THREE.Group(); pv.add(root)
      updaters.push(() => {
        pv.position.copy(vec(sim, p.pos))
        const f1 = sim.bind(p.fx, ['px', 'py']), f2 = sim.bind(p.fy, ['px', 'py']), sc = p.gain ?? 0.3, maxLen = Math.min(cw, ch) * 0.95
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
          const px = -W / 2 + (i + 0.5) * cw, py = -H / 2 + (j + 0.5) * ch
          const a = f1(px, py), b = f2(px, py), mag = Math.hypot(a, b), c = cells[j * nx + i]
          // 软饱和：mag * sc 小时长度与场强成正比，大时逐渐趋近格子大小（近处不会糊成一团，远处仍看得见方向）
          const shown = maxLen * Math.tanh((mag * sc) / maxLen)
          if (!Number.isFinite(mag) || shown < 0.01) { c.set(new THREE.Vector3(px, py, 0), new THREE.Vector3(px, py, 0)); continue }
          const ux = (a / mag) * shown, uy = (b / mag) * shown
          c.set(new THREE.Vector3(px - ux / 2, py - uy / 2, 0), new THREE.Vector3(px + ux / 2, py + uy / 2, 0))
        }
      })
      return { obj: pv, primary: pv }
    }
    case 'tone': {
      const e: ToneEntry = { freq: () => val(p.frequency), vol: () => val(p.volume), wave: p.wave ?? 'sine' }
      const list = TONES.get(sim) ?? []; list.push(e); TONES.set(sim, list)
      return { obj: new THREE.Group() }
    }
    // ───────── 化学仪器 ─────────
    case 'vessel': return vessel(p, sim, updaters)
    case 'lamp': {
      const pv = new THREE.Group()
      const body = new THREE.Mesh(new THREE.LatheGeometry([[0.0, 0], [0.32, 0], [0.38, 0.12], [0.34, 0.34], [0.14, 0.46], [0.12, 0.5]].map(([r, y]) => new THREE.Vector2(r, y)), 32), new THREE.MeshPhysicalMaterial({ color: '#b9d9e8', transparent: true, opacity: 0.55, side: THREE.DoubleSide, depthWrite: false }))
      const wick = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.14, 8), new THREE.MeshStandardMaterial({ color: '#5b4636' })); wick.position.y = 0.55
      const flame = new THREE.Group(); flame.position.y = 0.62
      const outer = new THREE.Mesh(new THREE.ConeGeometry(0.13, 0.42, 16), new THREE.MeshBasicMaterial({ color: '#ff9f43', transparent: true, opacity: 0.82 })); outer.position.y = 0.21
      const inner = new THREE.Mesh(new THREE.ConeGeometry(0.07, 0.26, 16), new THREE.MeshBasicMaterial({ color: '#ffe066' })); inner.position.y = 0.13
      flame.add(outer, inner); pv.add(body, wick, flame)
      const g = new THREE.Group(); g.add(pv)
      updaters.push(() => {
        pv.position.copy(vec(sim, p.pos))
        const f = Math.min(1, Math.max(0, val(p.flame))); flame.visible = f > 0.02
        flame.scale.set(f, f * (1 + 0.08 * Math.sin(sim.t * 18)), f)
      })
      return { obj: g, primary: pv }
    }
    case 'bubbles': {
      const N = 40, R = p.radius ?? 0.4, H = p.height ?? 1
      const pts = new THREE.Points(new THREE.BufferGeometry(), new THREE.PointsMaterial({ color: '#ffffff', size: 0.08, sizeAttenuation: true, transparent: true, opacity: 0.75, depthWrite: false }))
      const pos = new Float32Array(N * 3); pts.geometry.setAttribute('position', new THREE.BufferAttribute(pos, 3)); pts.frustumCulled = false
      const seed = Array.from({ length: N }, (_, i) => [((Math.sin(i * 12.9898) * 43758.5453) % 1 + 1) % 1, ((Math.sin(i * 78.233) * 12345.6789) % 1 + 1) % 1, 0.4 + (i % 7) * 0.12])
      const pv = new THREE.Group(); pv.add(pts)
      updaters.push(() => {
        pv.position.copy(vec(sim, p.pos))
        const rate = Math.min(1, Math.max(0, val(p.rate))); pts.geometry.setDrawRange(0, Math.round(rate * N))
        for (let i = 0; i < N; i++) {
          const [a, b, sp] = seed[i], y = ((sim.t * sp * 0.6 + a) % 1) * H, ang = b * Math.PI * 2, rr = Math.sqrt(a) * R * 0.8
          pos.set([Math.cos(ang) * rr, y, Math.sin(ang) * rr], i * 3)
        }
        ;(pts.geometry.attributes.position as THREE.BufferAttribute).needsUpdate = true
      })
      return { obj: pv, primary: pv }
    }
    case 'dropper': {
      // 滴管：玻璃管 + 橡胶胶头；pos 是管口，向上延伸
      const pv = new THREE.Group()
      const glassM = new THREE.MeshPhysicalMaterial({ color: '#e4f3fa', transparent: true, opacity: 0.3, roughness: 0.03, clearcoat: 1, envMapIntensity: 1.5, depthWrite: false })
      const tip = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.022, 0.28, 20, 1, true), glassM); tip.position.y = 0.14
      const tube = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.085, 0.95, 20, 1, true), glassM); tube.position.y = 0.28 + 0.475
      const liquid = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.02, 0.62, 18), new THREE.MeshPhysicalMaterial({ color: solutionColor(p.liquid) ?? '#cfe9f5', transparent: true, opacity: 0.85, roughness: 0.05, clearcoat: 1 })); liquid.position.y = 0.3
      const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.17, 24, 18), new THREE.MeshPhysicalMaterial({ color: '#c0392b', roughness: 0.75 })); bulb.scale.set(1, 1.35, 1); bulb.position.y = 1.23 + 0.2
      const collar = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.06, 20), new THREE.MeshPhysicalMaterial({ color: '#2b2f38', roughness: 0.6 })); collar.position.y = 1.23
      pv.add(tip, tube, liquid, bulb, collar)
      const g = new THREE.Group(); g.add(pv)
      updaters.push(() => pv.position.copy(vec(sim, p.pos)))
      return { obj: g, primary: pv }
    }
    case 'stream': {
      // 液流：一股细线 + 向下掉的液滴 + 落点的涟漪；只在学生操作时出现（of 参数刚被改动）或 flow > 0
      const mat = new THREE.MeshPhysicalMaterial({ color: solutionColor(p.liquid) ?? '#cfe9f5', transparent: true, opacity: 0.85, roughness: 0.04, clearcoat: 1, envMapIntensity: 1.2 })
      const root = new THREE.Group()
      const body = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, 10), mat)
      const drops = [0, 1, 2].map(() => new THREE.Mesh(new THREE.SphereGeometry(1, 12, 10), mat))
      const ripple = new THREE.Mesh(new THREE.TorusGeometry(1, 0.04, 6, 28), new THREE.MeshBasicMaterial({ color: '#ffffff', transparent: true, opacity: 0.5, depthWrite: false })); ripple.rotation.x = Math.PI / 2
      root.add(body, ripple, ...drops)
      const up = new THREE.Vector3(0, 1, 0); let amt = 0
      updaters.push(() => {
        const gate = p.flow === undefined || val(p.flow) > 0
        const on = gate && (p.of ? sim.recentlyChanged(p.of, 260) : true)
        amt += ((on ? 1 : 0) - amt) * 0.35
        root.visible = amt > 0.03
        if (!root.visible) return
        const a = vec(sim, p.from), b = vec(sim, p.to), dir = b.clone().sub(a), len = Math.max(1e-4, dir.length()); dir.normalize()
        body.position.copy(a).addScaledVector(dir, len / 2); body.quaternion.setFromUnitVectors(up, dir); body.scale.set(0.022 * amt, len, 0.022 * amt)
        drops.forEach((d, i) => { const f = ((sim.t * 0 + performance.now() / 420 + i / 3) % 1); d.position.copy(a).addScaledVector(dir, len * f); d.scale.setScalar(0.04 * amt * (1 - 0.3 * f)) })
        const r = (performance.now() / 500) % 1
        ripple.position.copy(b); ripple.scale.setScalar(0.06 + 0.22 * r); (ripple.material as THREE.MeshBasicMaterial).opacity = 0.5 * (1 - r) * amt
      })
      return { obj: root }
    }
    case 'stand': {
      const H = p.height ?? 3, pv = new THREE.Group(), m = new THREE.MeshStandardMaterial({ color: '#4b5563' })
      const base = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.1, 0.9), m); base.position.y = 0.05
      const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, H, 12), m); rod.position.set(-0.6, H / 2, 0)
      const arm = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.06, 0.06), m); arm.position.set(-0.05, H * 0.72, 0)
      pv.add(base, rod, arm); const g = new THREE.Group(); g.add(pv)
      updaters.push(() => pv.position.copy(vec(sim, p.pos))); return { obj: g, primary: pv }
    }
  }
  return undefined
}

function label(text: string, x: number, y: number) {
  const el = document.createElement('div'); el.style.cssText = 'font:12px/1.2 system-ui;font-weight:600;color:#3b4252'; el.textContent = text
  const o = new CSS2DObject(el); o.position.set(x, y, 0.05); return o
}

/** 玻璃仪器的轮廓（从瓶底到瓶口的 [半径, 高度]），尺寸以「米」为单位，调用方用 scale 放缩 */
const PROFILES: Record<string, [number, number][]> = {
  beaker: [[0, 0], [0.5, 0], [0.52, 0.02], [0.55, 0.95], [0.6, 1.0]],
  tube: [[0, 0], [0.1, 0.02], [0.17, 0.12], [0.18, 0.2], [0.18, 1.3], [0.2, 1.34]],
  flask: [[0, 0], [0.62, 0], [0.64, 0.03], [0.22, 0.95], [0.2, 1.05], [0.2, 1.3], [0.26, 1.34]],
  cylinder: [[0, 0], [0.4, 0], [0.4, 0.04], [0.14, 0.1], [0.14, 1.45], [0.17, 1.5]],
  burette: [[0, 0], [0.025, 0.0], [0.05, 0.2], [0.09, 0.3], [0.09, 2.4], [0.11, 2.45]],
  bottle: [[0, 0], [0.4, 0], [0.42, 0.03], [0.42, 0.78], [0.2, 0.95], [0.2, 1.05], [0.26, 1.1]],
}

/** 玻璃仪器：半透明玻璃壳 + 按 level 填充的液体（同一轮廓截断到液面高度，顶面封口） */
function vessel(p: AnyPart, sim: Simulation, updaters: Updater[]): Built {
  const prof = PROFILES[p.kind] ?? PROFILES.beaker, H = prof[prof.length - 1][1]
  const pv = new THREE.Group()
  const glass = new THREE.Mesh(new THREE.LatheGeometry(prof.map(([r, y]) => new THREE.Vector2(r, y)), 48), new THREE.MeshPhysicalMaterial({ color: '#e4f3fa', transparent: true, opacity: 0.22, side: THREE.DoubleSide, roughness: 0.03, metalness: 0, ior: 1.5, specularIntensity: 1, clearcoat: 1, clearcoatRoughness: 0.02, envMapIntensity: 1.6, depthWrite: false }))
  pv.add(glass)
  const liquidMat = new THREE.MeshPhysicalMaterial({ color: solutionColor(p.liquid) ?? '#74c0fc', transparent: true, opacity: p.sediment ? 0.55 : 0.8, roughness: 0.05, ior: 1.33, clearcoat: 1, clearcoatRoughness: 0.03, envMapIntensity: 1.1 })
  const liquid = new THREE.Mesh(new THREE.BufferGeometry(), liquidMat); pv.add(liquid)
  const surface = new THREE.Mesh(new THREE.CircleGeometry(1, 40), liquidMat); surface.rotation.x = -Math.PI / 2; pv.add(surface)   // 液面：法线朝上（旋转体的顶盖法线朝下会发黑）
  const ramp = p.liquidBy ? liquidRamp(p.liquidBy) : null
  const tmp = new THREE.Color(); let lastLevel = -1
  const turbidColor = p.turbid ? new THREE.Color(solutionColor(p.turbid.color) ?? '#f2f3ee') : null
  let sediment: THREE.Mesh | null = null; const flocs: THREE.Mesh[] = []
  if (p.sediment) {
    const sm = new THREE.MeshStandardMaterial({ color: solutionColor(p.sediment.color) ?? '#4fa3e0', roughness: 0.9 })
    sediment = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, 28), sm); pv.add(sediment)
    for (let i = 0; i < 16; i++) { const f = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 0), sm); flocs.push(f); pv.add(f) }
  }
  /** 在轮廓上取高度 y 处的内半径（线性插值），略小于外壁 */
  const radiusAt = (y: number) => { for (let i = 1; i < prof.length; i++) if (y <= prof[i][1]) { const [r0, y0] = prof[i - 1], [r1, y1] = prof[i]; return (r0 + (r1 - r0) * ((y - y0) / ((y1 - y0) || 1))) * 0.93 } return prof[prof.length - 1][0] * 0.93 }
  updaters.push(() => {
    pv.position.copy(vec(sim, p.pos))
    const lv = Math.min(1, Math.max(0, sim.value(p.level)))
    if (Math.abs(lv - lastLevel) > 0.002) {
      lastLevel = lv
      liquid.geometry.dispose()
      const top = Math.max(0.0001, lv * H * 0.92), pts: THREE.Vector2[] = [new THREE.Vector2(0, 0.01)]
      for (const [, y] of prof) if (y > 0.01 && y < top) pts.push(new THREE.Vector2(radiusAt(y), y))
      pts.push(new THREE.Vector2(radiusAt(top), top))
      surface.position.y = top; surface.scale.setScalar(radiusAt(top))
      liquid.geometry = new THREE.LatheGeometry(pts.sort((a, b) => a.y - b.y || b.x - a.x), 48); liquid.visible = surface.visible = lv > 0.005
    }
    if (p.liquidBy) {
      const v = sim.value(p.liquidBy.expr)
      liquidMat.color.copy(ramp!(Number.isFinite(v) ? v : 0, tmp))
    }
    if (p.turbid) {   // 浑浊：悬浮的细小沉淀让溶液向沉淀色过渡、变得不透明
      const t = Math.min(1, Math.max(0, sim.value(p.turbid.expr) || 0))
      liquidMat.color.lerp(turbidColor!, t); liquidMat.opacity = (p.sediment ? 0.55 : 0.8) + 0.3 * t
    }
    if (sediment) {   // 沉淀：沉在容器底部的一层，越多越厚
      const amt = Math.min(1, Math.max(0, sim.value(p.sediment.amount) || 0))
      sediment.visible = amt > 0.01
      const r = radiusAt(0.03) * 0.97, hgt = 0.02 + amt * 0.22 * H
      sediment.scale.set(r, hgt, r); sediment.position.y = hgt / 2
      flocs.forEach((f, i) => { f.visible = amt > 0.01; const a = i * 2.399, rr = r * 0.75 * Math.sqrt((i + 0.5) / flocs.length); f.position.set(Math.cos(a) * rr, hgt + 0.01, Math.sin(a) * rr); f.scale.setScalar(0.02 + 0.05 * amt * (0.5 + ((i * 7) % 5) / 8)) })
    }
  })
  const g = new THREE.Group(); g.add(pv)
  return { obj: g, primary: pv }
}

/** 液体变色曲线：按数值在多个色标之间线性插值（超出范围取两端颜色） */
function liquidRamp(b: { indicator?: string; stops?: [number, string][]; from?: string; to?: string; min?: number; max?: number }): (v: number, out: THREE.Color) => THREE.Color {
  const stops: [number, string][] = (b.indicator && INDICATORS[b.indicator]) || b.stops || [[b.min ?? 0, b.from ?? '#ffffff'], [b.max ?? 1, b.to ?? '#ffffff']]
  const cs = stops.map(([v, c]) => ({ v, c: new THREE.Color(c) }))
  const a = new THREE.Color()
  return (v, out) => {
    if (v <= cs[0].v) return out.copy(cs[0].c)
    for (let i = 1; i < cs.length; i++) {
      if (v <= cs[i].v) { const t = (v - cs[i - 1].v) / ((cs[i].v - cs[i - 1].v) || 1); return out.copy(a.copy(cs[i - 1].c)).lerp(cs[i].c, t) }
    }
    return out.copy(cs[cs.length - 1].c)
  }
}
