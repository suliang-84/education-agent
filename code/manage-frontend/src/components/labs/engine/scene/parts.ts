import * as THREE from 'three'
import { CSS2DObject } from 'three/examples/jsm/renderers/CSS2DRenderer.js'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import type { Num, PartSpec, Vec3 } from '../spec/types'
import type { Simulation } from '../solver/simulation'

import { col, DEG, segment, vec, type Updater } from './util'
import { makeKit } from './kits'
import { makeMaterial } from './materials'
export type AnyPart = Record<string, any> & { part: string }   // eslint-disable-line @typescript-eslint/no-explicit-any
/** 一个部件画出来的东西：obj 是它的根对象；primary 是「自己的中心」（旋转 / 缩放绕它）；没有 primary 的部件（线、曲线、杠杆）绕原点 */
export interface Built { obj: THREE.Object3D; primary?: THREE.Object3D }


/** 把一个部件画成 three 对象，并接上公共外观（旋转 / 缩放 / 显示 / 不透明度 / 渐变着色）；每帧的刷新函数登记到 updaters */
export interface Interactive { wrap: THREE.Object3D; target: THREE.Object3D; part: AnyPart }

export function buildPart(p: PartSpec, sim: Simulation, updaters: Updater[], inter?: Interactive[]): THREE.Object3D {
  const part = p as unknown as AnyPart
  const wrap = new THREE.Group()
  const b = make(part, sim, updaters, inter)
  wrap.add(b.obj)
  const target = b.primary ?? wrap
  if (inter && (part.drag || part.tap)) inter.push({ wrap, target: b.obj, part })
  const hasCommon = ['rot', 'scale', 'visible', 'opacity', 'colorBy'].some(k => part[k] !== undefined)
  if (hasCommon) {
    const from = part.colorBy ? new THREE.Color(part.colorBy.from) : null, to = part.colorBy ? new THREE.Color(part.colorBy.to) : null
    const tmp = new THREE.Color()
    updaters.push(() => {
      if (part.rot) target.rotation.set(sim.value(part.rot[0]) * DEG, sim.value(part.rot[1]) * DEG, sim.value(part.rot[2]) * DEG)
      if (part.scale !== undefined) target.scale.setScalar(Math.max(1e-4, sim.value(part.scale)))
      if (part.visible !== undefined) target.visible = sim.value(part.visible) > 0
      const op = part.opacity !== undefined ? Math.min(1, Math.max(0, sim.value(part.opacity))) : null
      let c: THREE.Color | null = null
      if (part.colorBy) {
        const t = Math.min(1, Math.max(0, (sim.value(part.colorBy.expr) - part.colorBy.min) / (part.colorBy.max - part.colorBy.min || 1)))
        c = tmp.copy(from!).lerp(to!, Number.isFinite(t) ? t : 0)
      }
      if (op === null && !c) return
      target.traverse(n => {
        const mat = (n as THREE.Mesh).material as (THREE.Material & { color?: THREE.Color }) | undefined
        if (!mat) return
        if (c && mat.color) mat.color.copy(c)
        if (op !== null) { mat.transparent = op < 1; mat.opacity = op }
      })
    })
  }
  return wrap
}

function make(p: AnyPart, sim: Simulation, updaters: Updater[], inter?: Interactive[]): Built {
  const val = (n: Num) => sim.value(n)
  switch (p.part) {
    case 'grid': {
      const g = new THREE.GridHelper(p.size ?? 8, p.divisions ?? 16, 0x8892a0, 0xb8c0cc)
      if (p.plane === 'xy') { g.rotation.x = Math.PI / 2; g.position.z = p.y ?? 0 } else g.position.y = p.y ?? 0
      if (p.plane !== 'xy') {   // 地面接阴影：器具落在网格上有影子，立体感强很多
        const catcher = new THREE.Mesh(new THREE.PlaneGeometry(p.size ?? 8, p.size ?? 8), new THREE.ShadowMaterial({ opacity: 0.2 }))
        catcher.rotation.x = -Math.PI / 2; catcher.position.y = (p.y ?? 0) + 0.002; catcher.receiveShadow = true
        const grp = new THREE.Group(); grp.add(g, catcher); return { obj: grp }
      }
      return { obj: g }
    }
    case 'axes': {
      const size = p.size ?? 6, step = p.step ?? 1
      const root = new THREE.Group()
      const pts: number[] = [-size, 0, 0, size, 0, 0, 0, -size, 0, 0, size, 0]
      for (let v = -size; v <= size; v += step) pts.push(v, -0.08, 0, v, 0.08, 0, -0.08, v, 0, 0.08, v, 0)
      const geo = new THREE.BufferGeometry()
      geo.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3))
      root.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x6b7686 })))
      const mk = (text: string, x: number, y: number) => {
        const el = document.createElement('div'); el.style.cssText = 'font:11px system-ui;opacity:.75'; el.textContent = text
        const o = new CSS2DObject(el); o.position.set(x, y, 0); root.add(o)
      }
      const labelStep = Math.max(step, Math.ceil(size / 6))
      for (let v = labelStep; v <= size; v += labelStep) { mk(String(v), v, -0.25); mk(String(-v), -v, -0.25); mk(String(v), -0.25, v); mk(String(-v), -0.25, -v) }
      mk('x', size + 0.3, 0); mk('y', 0, size + 0.3)
      return { obj: root }
    }
    case 'plane': {
      const pv = new THREE.Group(); pv.position.y = p.y ?? 0
      const [w, d] = p.size ?? [8, 8]
      // 地砖 / 草地 / 水泥等纹理按尺寸重复（约每 1.5 个单位重复一次），否则大平面上的纹理会被拉糊
      const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), Object.assign(makeMaterial(p.material, col(p.color, '#c9d1dc'), [Math.max(1, Math.round(w / 1.5)), Math.max(1, Math.round(d / 1.5))]), { side: THREE.DoubleSide }))
      m.scale.set(w, d, 1); m.rotation.x = -Math.PI / 2
      pv.add(m); return { obj: pv, primary: pv }
    }
    case 'box': case 'cylinder': case 'cone': case 'torus': case 'ball': return primitive(p, sim, updaters)
    case 'curve': {
      const N = 240, buf = new Float32Array(N * 6)
      const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(buf, 3))
      const mat = p.dashed ? new THREE.LineDashedMaterial({ color: col(p.color, '#4f7cff'), dashSize: 0.15, gapSize: 0.1 }) : new THREE.LineBasicMaterial({ color: col(p.color, '#4f7cff') })
      const line = new THREE.LineSegments(geo, mat); line.frustumCulled = false
      const LIM = 30
      updaters.push(() => {
        const f = sim.curve(p.fn)
        let n = 0, prev: [number, number] | null = null
        for (let i = 0; i <= N; i++) {
          const x = p.from + ((p.to - p.from) * i) / N, y = f(x)
          const ok = Number.isFinite(y) && Math.abs(y) < LIM
          if (ok && prev && Math.abs(y - prev[1]) < LIM / 2) { buf.set([prev[0], prev[1], 0, x, y, 0], n * 6); n++ }   // 断点（渐近线、定义域外）不连线
          prev = ok ? [x, y] : null
        }
        geo.setDrawRange(0, n * 2); (geo.attributes.position as THREE.BufferAttribute).needsUpdate = true
        if (p.dashed) line.computeLineDistances()
      })
      return { obj: line }
    }
    case 'path': {
      const N = 200, pos = new Float32Array((N + 1) * 3)
      const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3))
      const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color: col(p.color, '#4f7cff') })); line.frustumCulled = false
      updaters.push(() => {
        const fs = (p.fn as string[]).map(e => sim.pathVar(e))
        const last = p.closed ? N : N
        for (let i = 0; i <= last; i++) {
          const s = p.from + ((p.to - p.from) * i) / N
          const x = fs[0](s), y = fs[1](s), z = fs[2](s)
          pos.set([Number.isFinite(x) ? x : 0, Number.isFinite(y) ? y : 0, Number.isFinite(z) ? z : 0], i * 3)
        }
        geo.setDrawRange(0, N + 1); (geo.attributes.position as THREE.BufferAttribute).needsUpdate = true
      })
      return { obj: line }
    }
    case 'arc': {
      const N = 48, pos = new Float32Array((N + 1) * 3)
      const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3))
      const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color: col(p.color, '#f08c00') })); line.frustumCulled = false
      updaters.push(() => {
        const c = vec(sim, p.center), r = val(p.radius), a0 = val(p.from) * DEG, a1 = val(p.to) * DEG
        for (let i = 0; i <= N; i++) {
          const a = a0 + ((a1 - a0) * i) / N, u = Math.cos(a) * r, v = Math.sin(a) * r
          if (p.plane === 'xz') pos.set([c.x + u, c.y, c.z + v], i * 3)
          else if (p.plane === 'yz') pos.set([c.x, c.y + u, c.z + v], i * 3)
          else pos.set([c.x + u, c.y + v, c.z], i * 3)
        }
        ;(geo.attributes.position as THREE.BufferAttribute).needsUpdate = true
      })
      return { obj: line }
    }
    case 'line': {
      const seg = segment(col(p.color, '#e5484d'), p.width ?? 0.02, !!p.dashed, !!p.arrow)
      updaters.push(() => seg.set(vec(sim, p.from), vec(sim, p.to)))
      return { obj: seg.root }
    }
    case 'polyline': {
      const root = new THREE.Group()
      const pts = p.points as Vec3[], n = p.closed ? pts.length : pts.length - 1
      const segs = Array.from({ length: n }, () => { const s = segment(col(p.color, '#3b4252'), p.width ?? 0.02, false, false); root.add(s.root); return s })
      updaters.push(() => { const v = pts.map(q => vec(sim, q)); segs.forEach((s, i) => s.set(v[i], v[(i + 1) % v.length])) })
      return { obj: root }
    }
    case 'group': {
      const g = new THREE.Group()
      for (const c of p.children as PartSpec[]) g.add(buildPart(c, sim, updaters, inter))
      if (p.pos) updaters.push(() => g.position.copy(vec(sim, p.pos)))
      return { obj: g, primary: g }
    }
    case 'lever': return lever(p, sim, updaters, inter)
    case 'spring': {
      const coils = p.coils ?? 12, r = p.radius ?? 0.12, pts = coils * 16 + 1
      const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pts * 3), 3))
      const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color: col(p.color, '#d9892b') })); line.frustumCulled = false
      updaters.push(() => {
        const a = vec(sim, p.from), b = vec(sim, p.to), axis = b.clone().sub(a), len = axis.length() || 1e-6, u = axis.clone().divideScalar(len)
        const ref = Math.abs(u.y) < 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0)
        const n1 = new THREE.Vector3().crossVectors(u, ref).normalize(), n2 = new THREE.Vector3().crossVectors(u, n1)
        const pos = geo.attributes.position as THREE.BufferAttribute
        for (let i = 0; i < pts; i++) {
          const s = i / (pts - 1), ang = s * coils * Math.PI * 2, edge = Math.min(1, s * 12, (1 - s) * 12)   // 两端收成直线
          const q = a.clone().addScaledVector(u, s * len).addScaledVector(n1, Math.cos(ang) * r * edge).addScaledVector(n2, Math.sin(ang) * r * edge)
          pos.setXYZ(i, q.x, q.y, q.z)
        }
        pos.needsUpdate = true
      })
      return { obj: line }
    }
    case 'arrow': {
      const arrow = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), new THREE.Vector3(), 1, col(p.color, '#e5484d'))
      updaters.push(() => {
        const v = vec(sim, p.vec), len = v.length(); arrow.visible = len > 1e-3
        if (!arrow.visible) return
        arrow.position.copy(vec(sim, p.from)); arrow.setDirection(v.normalize()); arrow.setLength(len, Math.min(0.15, len * 0.4), Math.min(0.08, len * 0.2))
      })
      return { obj: arrow }
    }
    case 'label': {
      const el = document.createElement('div')
      el.style.cssText = 'font:12px/1.2 system-ui;padding:2px 6px;border-radius:4px;background:rgba(127,127,127,.18);white-space:nowrap'
      const o = new CSS2DObject(el)
      updaters.push(() => {
        o.position.copy(vec(sim, p.pos))
        // 一律 textContent，禁止 innerHTML（规格不可信）
        el.textContent = p.value !== undefined ? `${p.text} ${sim.value(p.value).toFixed(p.digits ?? 2)}${p.unit ? ' ' + p.unit : ''}` : p.text
      })
      return { obj: o }
    }
  }
  return makeKit(p, sim, updaters) ?? { obj: new THREE.Group() }
}

/** 有自己位置的基本形体：外层 pivot 放在 pos（旋转、缩放绕它），里面的网格按尺寸表达式缩放 */
function primitive(p: AnyPart, sim: Simulation, updaters: Updater[]): Built {
  const val = (n: Num) => sim.value(n)
  const pv = new THREE.Group()
  const color = col(p.color, p.part === 'ball' ? '#4f7cff' : p.part === 'torus' ? '#d9892b' : '#8892a0')
  const mat = makeMaterial(p.material, color)
  const geo = p.part === 'box' ? (p.bevel ? new RoundedBoxGeometry(1, 1, 1, 4, Math.min(0.5, Math.max(0.01, p.bevel))) : new THREE.BoxGeometry(1, 1, 1)) : p.part === 'cylinder' ? new THREE.CylinderGeometry(1, 1, 1, 32)
    : p.part === 'cone' ? new THREE.ConeGeometry(1, 1, 32) : p.part === 'torus' ? new THREE.TorusGeometry(1, p.tube ?? 0.15, 16, 48) : new THREE.SphereGeometry(1, 32, 24)
  const m = new THREE.Mesh(geo, mat); pv.add(m)
  const root = new THREE.Group(); root.add(pv)
  let trail: { line: THREE.Line; pos: Float32Array; n: number; lastT: number } | null = null
  if (p.part === 'ball' && p.trail) {
    const pos = new Float32Array(p.trail * 3)
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setDrawRange(0, 0)
    const line = new THREE.Line(g, new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.7 })); line.frustumCulled = false
    root.add(line); trail = { line, pos, n: 0, lastT: -1 }
  }
  updaters.push(() => {
    pv.position.copy(vec(sim, p.pos))
    if (p.part === 'box') m.scale.set(...(p.size as Num[]).map(val) as [number, number, number])
    else if (p.part === 'ball') m.scale.setScalar(Math.max(0.01, val(p.radius ?? 0.15)))
    else if (p.part === 'torus') m.scale.setScalar(Math.max(0.01, val(p.radius)))
    else m.scale.set(Math.max(0.01, val(p.radius)), Math.max(0.01, val(p.height)), Math.max(0.01, val(p.radius)))
    if (trail) {
      const t = sim.t
      if (t < trail.lastT - 1e-9) trail.n = 0                // 重置了实验：清掉轨迹
      if (Math.abs(t - trail.lastT) > 1e-9) {
        const cap = trail.pos.length / 3
        if (trail.n >= cap) { trail.pos.copyWithin(0, 3); trail.n = cap - 1 }
        trail.pos.set([pv.position.x, pv.position.y, pv.position.z], trail.n * 3); trail.n++
        trail.line.geometry.setDrawRange(0, trail.n); (trail.line.geometry.attributes.position as THREE.BufferAttribute).needsUpdate = true
        trail.lastT = t
      }
    }
  })
  return { obj: root, primary: pv }
}

function lever(p: AnyPart, sim: Simulation, updaters: Updater[], inter?: Interactive[]): Built {
  const root = new THREE.Group()
  const pv = new THREE.Vector3(...((p.pivot ?? [0, 0, 0]) as [number, number, number]))
  const beam = new THREE.Mesh(new THREE.BoxGeometry(p.length, 0.08, 0.2), makeMaterial('wood', '#d2a46a'))
  const fulcrum = new THREE.Mesh(new THREE.ConeGeometry(0.25, 0.6, 4), makeMaterial('brushed', '#8a95a5'))
  fulcrum.position.copy(pv).add(new THREE.Vector3(0, -0.34, 0)); root.add(beam, fulcrum)
  const mkSide = (color: string) => {
    const w = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), makeMaterial('plastic', color))
    const el = document.createElement('div'); el.style.cssText = 'font:12px system-ui;padding:1px 5px;border-radius:4px;background:rgba(127,127,127,.2)'
    const tag = new CSS2DObject(el)
    const stringGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()])
    const str = new THREE.Line(stringGeo, new THREE.LineBasicMaterial({ color: 0x8892a0 })); str.frustumCulled = false
    root.add(w, tag, str); return { w, el, tag, stringGeo }
  }
  const L = mkSide('#4f7cff'), R = mkSide('#e5484d'), HANG = 0.7
  // 钩码可沿杠杆拖：水平位置 = 支点 x + 方向 × 力臂 × cos(倾角)，拖动改力臂所绑的参数
  for (const [side, dir, spec] of [[L, -1, p.left], [R, 1, p.right]] as const) {
    if (!spec.drag) continue
    const at = `${pv.x} + ${dir} * (${spec.dist}) * cos(${p.angle})`
    inter?.push({ wrap: root, target: side.w, part: { part: 'weight', drag: { param: spec.drag, axis: 'x', at } } })
  }
  updaters.push(() => {
    const th = sim.value(p.angle)
    beam.position.copy(pv); beam.rotation.z = -th
    const place = (side: typeof L, dir: 1 | -1, spec: { dist: Num; mass: Num }) => {
      const d = sim.value(spec.dist), m = Math.max(0.01, sim.value(spec.mass))
      const top = new THREE.Vector3(pv.x + dir * d * Math.cos(th), pv.y - dir * d * Math.sin(th), pv.z), size = 0.18 + 0.12 * Math.cbrt(m)
      side.w.scale.setScalar(size); side.w.position.set(top.x, top.y - HANG - size / 2, top.z); side.tag.position.set(top.x, top.y - HANG - size - 0.2, top.z)
      side.el.textContent = `${m.toFixed(1)} kg · ${d.toFixed(1)} m`; side.stringGeo.setFromPoints([top, new THREE.Vector3(top.x, top.y - HANG, top.z)])
    }
    place(L, -1, p.left); place(R, 1, p.right)
  })
  return { obj: root }
}
