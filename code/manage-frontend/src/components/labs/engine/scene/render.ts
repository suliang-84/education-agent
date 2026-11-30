import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { CSS2DObject, CSS2DRenderer } from 'three/examples/jsm/renderers/CSS2DRenderer.js'
import type { PartSpec, LessonSpec, Num } from '../spec/types'
import type { Simulation } from '../solver/simulation'

const COLOR_RE = /^#[0-9a-fA-F]{6}$/
const col = (c: string | undefined, d: string) => (c && COLOR_RE.test(c) ? c : d)

type Updater = () => void

/** 把规格里的部件画成 three 对象；每帧调用 update() 按仿真状态刷新。 */
export class LabScene {
  readonly renderer: THREE.WebGLRenderer
  readonly labels = new CSS2DRenderer()
  private scene = new THREE.Scene()
  private camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100)
  private controls: OrbitControls
  private updaters: Updater[] = []
  private home = { pos: new THREE.Vector3(0, 1.5, 5), target: new THREE.Vector3() }
  private raf = 0
  private ro: ResizeObserver
  private disposed = false
  onFrame: (dt: number) => void = () => {}

  constructor(private host: HTMLElement, dark: boolean) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
    host.appendChild(this.renderer.domElement)
    this.labels.domElement.style.cssText = 'position:absolute;inset:0;pointer-events:none'
    host.appendChild(this.labels.domElement)
    this.controls = new OrbitControls(this.camera, this.renderer.domElement)
    this.controls.enableDamping = true
    this.setTheme(dark)
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.7))
    const dir = new THREE.DirectionalLight(0xffffff, 1.1)
    dir.position.set(3, 5, 4)
    this.scene.add(dir)
    this.ro = new ResizeObserver(() => this.resize())
    this.ro.observe(host)
    this.resize()
  }

  setTheme(dark: boolean) {
    this.scene.background = new THREE.Color(dark ? 0x14171c : 0xf4f6fa)
    this.labels.domElement.style.color = dark ? '#e6e9ef' : '#1d2330'
  }

  resetView() {
    this.camera.position.copy(this.home.pos)
    this.controls.target.copy(this.home.target)
    this.controls.update()
  }

  /** 载入一个课时的场景（先清空旧的） */
  load(lesson: LessonSpec, sim: Simulation) {
    this.clear()
    const c = lesson.camera
    this.home.pos.set(...(c?.position ?? [0, 1.5, 5]))
    this.home.target.set(...(c?.target ?? [0, 0, 0]))
    this.resetView()
    for (const p of lesson.scene) this.addPart(p, sim)
  }

  start() {
    let last = performance.now()
    const loop = (now: number) => {
      if (this.disposed) return
      this.raf = requestAnimationFrame(loop)
      const dt = (now - last) / 1000; last = now
      this.onFrame(dt)
      for (const u of this.updaters) u()
      this.controls.update()
      this.renderer.render(this.scene, this.camera)
      this.labels.render(this.scene, this.camera)
    }
    this.raf = requestAnimationFrame(loop)
  }

  /** 截图（自检与封面用） */
  snapshot(): string {
    this.renderer.render(this.scene, this.camera)
    return this.renderer.domElement.toDataURL('image/png')
  }

  /** 画面是否非空白：读取像素，统计与背景不同的比例 */
  hasContent(): boolean {
    const gl = this.renderer.getContext()
    const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight
    if (!w || !h) return false
    this.renderer.render(this.scene, this.camera)
    const buf = new Uint8Array(w * h * 4)
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, buf)
    const r0 = buf[0], g0 = buf[1], b0 = buf[2]
    let diff = 0
    for (let i = 0; i < buf.length; i += 16) {
      if (Math.abs(buf[i] - r0) + Math.abs(buf[i + 1] - g0) + Math.abs(buf[i + 2] - b0) > 24) diff++
    }
    return diff / (buf.length / 16) > 0.002
  }

  dispose() {
    this.disposed = true
    cancelAnimationFrame(this.raf)
    this.ro.disconnect()
    this.clear()
    this.controls.dispose()
    this.renderer.dispose()
    this.renderer.domElement.remove()
    this.labels.domElement.remove()
  }

  private resize() {
    const w = this.host.clientWidth || 1, h = this.host.clientHeight || 1
    this.renderer.setSize(w, h)
    this.labels.setSize(w, h)
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
  }

  private clear() {
    this.updaters = []
    for (const o of [...this.scene.children]) {
      if (o instanceof THREE.Light) continue
      this.scene.remove(o)
      o.traverse(n => {
        const m = n as THREE.Mesh
        m.geometry?.dispose()
        const mat = m.material as THREE.Material | THREE.Material[] | undefined
        ;(Array.isArray(mat) ? mat : mat ? [mat] : []).forEach(x => x.dispose())
        if (n instanceof CSS2DObject) n.element.remove()
      })
    }
  }

  private vec(sim: Simulation, v: [Num, Num, Num]): THREE.Vector3 {
    return new THREE.Vector3(sim.value(v[0]), sim.value(v[1]), sim.value(v[2]))
  }

  private addPart(p: PartSpec, sim: Simulation) {
    switch (p.part) {
      case 'grid': {
        const g = new THREE.GridHelper(p.size ?? 8, p.divisions ?? 16, 0x8892a0, 0xb8c0cc)
        if (p.plane === 'xy') { g.rotation.x = Math.PI / 2; g.position.z = p.y ?? 0 } else g.position.y = p.y ?? 0
        this.scene.add(g); break
      }
      case 'axes': {
        const size = p.size ?? 6, step = p.step ?? 1
        const pts: number[] = [-size, 0, 0, size, 0, 0, 0, -size, 0, 0, size, 0]
        for (let v = -size; v <= size; v += step) pts.push(v, -0.08, 0, v, 0.08, 0, -0.08, v, 0, 0.08, v, 0)
        const geo = new THREE.BufferGeometry()
        geo.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3))
        this.scene.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x6b7686 })))
        const mk = (text: string, x: number, y: number) => {
          const el = document.createElement('div')
          el.style.cssText = 'font:11px system-ui;opacity:.75'
          el.textContent = text
          const o = new CSS2DObject(el); o.position.set(x, y, 0); this.scene.add(o)
        }
        const labelStep = Math.max(step, Math.ceil(size / 6))
        for (let v = labelStep; v <= size; v += labelStep) { mk(String(v), v, -0.25); mk(String(-v), -v, -0.25); mk(String(v), -0.25, v); mk(String(-v), -0.25, -v) }
        mk('x', size + 0.3, 0); mk('y', 0, size + 0.3)
        break
      }
      case 'curve': {
        const N = 240, buf = new Float32Array(N * 6)
        const geo = new THREE.BufferGeometry()
        geo.setAttribute('position', new THREE.BufferAttribute(buf, 3))
        const mat = p.dashed
          ? new THREE.LineDashedMaterial({ color: col(p.color, '#4f7cff'), dashSize: 0.15, gapSize: 0.1 })
          : new THREE.LineBasicMaterial({ color: col(p.color, '#4f7cff') })
        const line = new THREE.LineSegments(geo, mat)
        line.frustumCulled = false
        const LIM = 30
        const upd = () => {
          const f = sim.curve(p.fn)
          let n = 0, prev: [number, number] | null = null
          for (let i = 0; i <= N; i++) {
            const x = p.from + ((p.to - p.from) * i) / N, y = f(x)
            const ok = Number.isFinite(y) && Math.abs(y) < LIM
            // 断点（如 tan 渐近线、定义域外）不连线
            if (ok && prev && Math.abs(y - prev[1]) < LIM / 2) { buf.set([prev[0], prev[1], 0, x, y, 0], n * 6); n++ }
            prev = ok ? [x, y] : null
          }
          geo.setDrawRange(0, n * 2)
          ;(geo.attributes.position as THREE.BufferAttribute).needsUpdate = true
          if (p.dashed) line.computeLineDistances()
        }
        upd(); this.scene.add(line); this.updaters.push(upd); break
      }
      case 'line': {
        const color = col(p.color, '#e5484d')
        const root = new THREE.Group()
        const w = p.width ?? 0.02
        let body: THREE.Object3D
        let dashedLine: THREE.Line | null = null
        if (p.dashed) {
          // 虚线：WebGL 线宽固定 1px，用 LineDashedMaterial（辅助线、法线够用）
          const geo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(0, 1, 0)])
          dashedLine = new THREE.Line(geo, new THREE.LineDashedMaterial({ color, dashSize: 0.12, gapSize: 0.08 }))
          dashedLine.frustumCulled = false
          body = dashedLine
        } else {
          // 实线：细圆柱（有粗细），沿 +Y 摆放后用四元数转到 from→to 方向
          body = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, 10), new THREE.MeshBasicMaterial({ color }))
        }
        const head = p.arrow ? new THREE.Mesh(new THREE.ConeGeometry(1, 1, 14), new THREE.MeshBasicMaterial({ color })) : null
        root.add(body); if (head) root.add(head)
        const up = new THREE.Vector3(0, 1, 0)
        const upd = () => {
          const a = this.vec(sim, p.from), b = this.vec(sim, p.to)
          const dir = b.clone().sub(a), len = dir.length()
          root.visible = len > 1e-4
          if (!root.visible) return
          dir.normalize()
          const q = new THREE.Quaternion().setFromUnitVectors(up, dir)
          const headLen = head ? Math.min(0.22, len * 0.35) : 0
          const bodyLen = Math.max(1e-4, len - headLen)
          if (dashedLine) {
            const pos = dashedLine.geometry.attributes.position as THREE.BufferAttribute
            pos.setXYZ(0, a.x, a.y, a.z); pos.setXYZ(1, a.x + dir.x * bodyLen, a.y + dir.y * bodyLen, a.z + dir.z * bodyLen); pos.needsUpdate = true
            dashedLine.computeLineDistances()
          } else {
            body.position.copy(a).addScaledVector(dir, bodyLen / 2); body.quaternion.copy(q); body.scale.set(w, bodyLen, w)
          }
          if (head) { head.position.copy(b).addScaledVector(dir, -headLen / 2); head.quaternion.copy(q); head.scale.set(w * 3.2, headLen, w * 3.2) }
        }
        upd(); this.scene.add(root); this.updaters.push(upd); break
      }
      case 'lever': {
        const pv = new THREE.Vector3(...(p.pivot ?? [0, 0, 0]))
        const beam = new THREE.Mesh(new THREE.BoxGeometry(p.length, 0.08, 0.2), new THREE.MeshStandardMaterial({ color: '#b08a5a' }))
        const fulcrum = new THREE.Mesh(new THREE.ConeGeometry(0.25, 0.6, 4), new THREE.MeshStandardMaterial({ color: '#6b7686' }))
        fulcrum.position.copy(pv).add(new THREE.Vector3(0, -0.34, 0))
        this.scene.add(beam, fulcrum)
        const mkSide = (color: string) => {
          const w = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color }))
          const el = document.createElement('div')
          el.style.cssText = 'font:12px system-ui;padding:1px 5px;border-radius:4px;background:rgba(127,127,127,.2)'
          const tag = new CSS2DObject(el)
          const stringGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()])
          const str = new THREE.Line(stringGeo, new THREE.LineBasicMaterial({ color: 0x8892a0 }))
          str.frustumCulled = false
          this.scene.add(w, tag, str)
          return { w, el, tag, str, stringGeo }
        }
        const L = mkSide('#4f7cff'), R = mkSide('#e5484d')
        const HANG = 0.7
        const upd = () => {
          const th = sim.value(p.angle)
          beam.position.copy(pv); beam.rotation.z = -th
          const place = (side: typeof L, dir: 1 | -1, spec: typeof p.left) => {
            const d = sim.value(spec.dist), m = Math.max(0.01, sim.value(spec.mass))
            const top = new THREE.Vector3(pv.x + dir * d * Math.cos(th), pv.y - dir * d * Math.sin(th), pv.z)
            const size = 0.18 + 0.12 * Math.cbrt(m)
            side.w.scale.setScalar(size)
            side.w.position.set(top.x, top.y - HANG - size / 2, top.z)
            side.tag.position.set(top.x, top.y - HANG - size - 0.2, top.z)
            side.el.textContent = `${m.toFixed(1)} kg · ${d.toFixed(1)} m`
            side.stringGeo.setFromPoints([top, new THREE.Vector3(top.x, top.y - HANG, top.z)])
          }
          place(L, -1, p.left); place(R, 1, p.right)
        }
        upd(); this.updaters.push(upd); break
      }
      case 'plane': {
        const m = new THREE.Mesh(new THREE.PlaneGeometry(...(p.size ?? [8, 8])),
          new THREE.MeshStandardMaterial({ color: col(p.color, '#c9d1dc'), side: THREE.DoubleSide }))
        m.rotation.x = -Math.PI / 2; m.position.y = p.y ?? 0
        this.scene.add(m); break
      }
      case 'box': {
        const m = new THREE.Mesh(new THREE.BoxGeometry(...p.size), new THREE.MeshStandardMaterial({ color: col(p.color, '#8892a0') }))
        m.position.copy(this.vec(sim, p.pos))
        this.scene.add(m); break
      }
      case 'ball': {
        const m = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 24), new THREE.MeshStandardMaterial({ color: col(p.color, '#4f7cff') }))
        const upd = () => { m.position.copy(this.vec(sim, p.pos)); m.scale.setScalar(Math.max(0.01, sim.value(p.radius ?? 0.15))) }
        upd(); this.scene.add(m); this.updaters.push(upd); break
      }
      case 'spring': {
        const coils = p.coils ?? 12, r = p.radius ?? 0.12
        const pts = coils * 16 + 1
        const geo = new THREE.BufferGeometry()
        geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pts * 3), 3))
        const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color: col(p.color, '#d9892b') }))
        const upd = () => {
          const a = this.vec(sim, p.from), b = this.vec(sim, p.to)
          const axis = b.clone().sub(a), len = axis.length() || 1e-6
          const u = axis.clone().divideScalar(len)
          const ref = Math.abs(u.y) < 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0)
          const n1 = new THREE.Vector3().crossVectors(u, ref).normalize(), n2 = new THREE.Vector3().crossVectors(u, n1)
          const pos = geo.attributes.position as THREE.BufferAttribute
          for (let i = 0; i < pts; i++) {
            const s = i / (pts - 1), ang = s * coils * Math.PI * 2
            const edge = Math.min(1, s * 12, (1 - s) * 12) // 两端收成直线
            const q = a.clone().addScaledVector(u, s * len).addScaledVector(n1, Math.cos(ang) * r * edge).addScaledVector(n2, Math.sin(ang) * r * edge)
            pos.setXYZ(i, q.x, q.y, q.z)
          }
          pos.needsUpdate = true
        }
        upd(); this.scene.add(line); this.updaters.push(upd); break
      }
      case 'arrow': {
        const arrow = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), new THREE.Vector3(), 1, col(p.color, '#e5484d'))
        const upd = () => {
          const v = this.vec(sim, p.vec), len = v.length()
          arrow.visible = len > 1e-3
          if (!arrow.visible) return
          arrow.position.copy(this.vec(sim, p.from))
          arrow.setDirection(v.normalize())
          arrow.setLength(len, Math.min(0.15, len * 0.4), Math.min(0.08, len * 0.2))
        }
        upd(); this.scene.add(arrow); this.updaters.push(upd); break
      }
      case 'label': {
        const el = document.createElement('div')
        el.style.cssText = 'font:12px/1.2 system-ui;padding:2px 6px;border-radius:4px;background:rgba(127,127,127,.18);white-space:nowrap'
        const o = new CSS2DObject(el)
        const upd = () => {
          o.position.copy(this.vec(sim, p.pos))
          // 一律 textContent，禁止 innerHTML（规格不可信）
          el.textContent = p.value !== undefined
            ? `${p.text} ${sim.value(p.value).toFixed(p.digits ?? 2)}${p.unit ? ' ' + p.unit : ''}`
            : p.text
        }
        upd(); this.scene.add(o); this.updaters.push(upd); break
      }
    }
  }
}
