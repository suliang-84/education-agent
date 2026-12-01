import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { CSS2DObject, CSS2DRenderer } from 'three/examples/jsm/renderers/CSS2DRenderer.js'
import type { PartSpec, LessonSpec } from '../spec/types'
import { buildPart, type Interactive } from './parts'
import { paramRange } from '../spec/validate'
import { SoundBus, TONES } from './sound'
import type { Simulation } from '../solver/simulation'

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
  private sim?: Simulation
  private sound = new SoundBus()
  private ro: ResizeObserver
  private disposed = false
  onFrame: (dt: number) => void = () => {}
  /** 学生在场景里拖动 / 点击器具时，请求改某个参数 */
  onParam: (key: string, value: number) => void = () => {}
  private inter: Interactive[] = []
  private drag: { it: Interactive; plane: THREE.Plane; frame: THREE.Object3D; tables: { axis: number; key: string; vals: number[]; coords: number[]; off: number }[]; x: number; y: number; moved: boolean; held: boolean } | null = null
  private holdTimer = 0
  private holdIv = 0
  private ray = new THREE.Raycaster()

  constructor(private host: HTMLElement, dark: boolean) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
    this.renderer.toneMapping = THREE.NeutralToneMapping
    this.renderer.toneMappingExposure = 1.05
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    host.appendChild(this.renderer.domElement)
    this.labels.domElement.style.cssText = 'position:absolute;inset:0;pointer-events:none'
    host.appendChild(this.labels.domElement)
    this.controls = new OrbitControls(this.camera, this.renderer.domElement)
    this.controls.enableDamping = true
    this.setTheme(dark)
    // 环境反射（房间式的柔光箱）让金属 / 玻璃 / 水有真实的高光和反射；一盏主光负责投影
    const pm = new THREE.PMREMGenerator(this.renderer)
    this.scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture
    pm.dispose()
    this.scene.environmentIntensity = 0.75
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.25))
    const dir = new THREE.DirectionalLight(0xffffff, 1.6)
    dir.position.set(3, 6, 4)
    dir.castShadow = true
    dir.shadow.mapSize.set(2048, 2048)
    Object.assign(dir.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7, near: 0.5, far: 20 })
    dir.shadow.bias = -0.0004; dir.shadow.normalBias = 0.02; dir.shadow.radius = 3
    this.scene.add(dir)
    const el = this.renderer.domElement
    el.addEventListener('pointerdown', this.onDown)
    el.addEventListener('pointermove', this.onMove)
    el.addEventListener('pointerup', this.onUp)
    el.addEventListener('pointercancel', this.onUp)
    this.ro = new ResizeObserver(() => this.resize())
    this.ro.observe(host)
    this.resize()
  }

  setTheme(dark: boolean) {
    this.scene.background = new THREE.Color(dark ? 0x14171c : 0xf4f6fa)
    this.labels.domElement.style.color = dark ? '#e6e9ef' : '#1d2330'
    this.scene.environmentIntensity = dark ? 0.5 : 0.75
  }

  resetView() {
    this.camera.position.copy(this.home.pos)
    this.controls.target.copy(this.home.target)
    this.controls.update()
  }

  /** 镜头平滑移动到新的位置（演示时切换视角）；ms 内完成 */
  flyTo(pos: [number, number, number], target: [number, number, number] | undefined, ms = 900) {
    const p0 = this.camera.position.clone(), t0 = this.controls.target.clone()
    const p1 = new THREE.Vector3(...pos), t1 = target ? new THREE.Vector3(...target) : t0.clone()
    const start = performance.now()
    const step = (now: number) => {
      if (this.disposed) return
      const k = Math.min(1, (now - start) / ms), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2
      this.camera.position.lerpVectors(p0, p1, e); this.controls.target.lerpVectors(t0, t1, e); this.controls.update()
      if (k < 1) requestAnimationFrame(step)
    }
    requestAnimationFrame(step)
  }

  /** 载入一个课时的场景（先清空旧的） */
  load(lesson: LessonSpec, sim: Simulation) {
    this.clear()
    this.sim = sim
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
      this.sound.update()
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

  /** 当前课时有没有 tone 部件 / 声音是否开着 / 开关 */
  hasSound() { return !!this.sim && (TONES.get(this.sim)?.length ?? 0) > 0 }
  setSound(on: boolean) { if (on && this.sim) this.sound.start(TONES.get(this.sim) ?? []); else this.sound.stop() }
  get soundOn() { return this.sound.on }

  dispose() {
    this.sound.dispose()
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

  hasInteractive() { return this.inter.length > 0 }

  private pick(e: PointerEvent): { it: Interactive; point: THREE.Vector3 } | null {
    if (!this.inter.length) return null
    const r = this.renderer.domElement.getBoundingClientRect()
    this.ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), this.camera)
    for (const h of this.ray.intersectObjects(this.inter.map(i => i.target), true)) {
      let o: THREE.Object3D | null = h.object
      while (o) {
        const it = this.inter.find(i => i.target === o)
        if (it) return { it, point: h.point }
        o = o.parent
      }
    }
    return null
  }

  private onDown = (e: PointerEvent) => {
    if (e.button !== 0 || !this.sim) return
    const hit = this.pick(e)
    if (!hit) return
    const sim = this.sim
    const { it, point } = hit
    const specs = it.part.drag ? ([] as { param: string; axis: 'x' | 'y' | 'z'; at?: number | string }[]).concat(it.part.drag) : []
    const frame = it.wrap.parent ?? this.scene
    const local = frame.worldToLocal(point.clone())
    const tables = specs.flatMap(d => {
      const prm = sim.lesson.params.find(q => q.key === d.param)
      if (!prm) return []
      const axis = 'xyz'.indexOf(d.axis)
      const [lo, hi] = paramRange(prm)
      const n = 240
      const vals = Array.from({ length: n + 1 }, (_, k) => lo + ((hi - lo) * k) / n)
      const at = d.at ?? (it.part.pos ? it.part.pos[axis] : undefined)
      if (at === undefined) return []
      const coords = vals.map(v => sim.valueWith(at, { [d.param]: v }))
      const cur = sim.valueWith(at, {})
      return [{ axis, key: d.param, vals, coords, off: cur - local.getComponent(axis) }]
    })
    this.drag = { it, plane: new THREE.Plane().setFromNormalAndCoplanarPoint(this.camera.getWorldDirection(new THREE.Vector3()).negate(), point), frame, tables, x: e.clientX, y: e.clientY, moved: false, held: false }
    const tapPrm = it.part.tap ? sim.lesson.params.find(q => q.key === it.part.tap.param) : undefined
    if (tapPrm && tapPrm.type !== 'switch' && tapPrm.type !== 'select') {   // 滑块参数：按住不放持续增加（放液、滴加）
      this.holdTimer = window.setTimeout(() => {
        if (!this.drag || this.drag.moved) return
        this.drag.held = true
        this.holdIv = window.setInterval(() => this.applyTap(it), 110)
      }, 280)
    }
    if (tables.length || it.part.tap) { this.controls.enabled = false; this.renderer.domElement.setPointerCapture(e.pointerId) }
  }

  private onMove = (e: PointerEvent) => {
    const d = this.drag
    if (!d) {
      const el = this.renderer.domElement
      const h = this.pick(e)
      el.style.cursor = h ? (h.it.part.drag ? 'grab' : 'pointer') : ''
      return
    }
    if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > 4 && !d.held) { d.moved = true; this.stopHold() }
    if (!d.moved || !d.tables.length) return
    const r = this.renderer.domElement.getBoundingClientRect()
    this.ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), this.camera)
    const p = new THREE.Vector3()
    if (!this.ray.ray.intersectPlane(d.plane, p)) return
    const local = d.frame.worldToLocal(p)
    for (const t of d.tables) {
      const c = local.getComponent(t.axis) + t.off
      let best = 0, bd = Infinity
      t.coords.forEach((q, i) => { const dd = Math.abs(q - c); if (dd < bd) { bd = dd; best = i } })
      const prm = this.sim?.lesson.params.find(q => q.key === t.key)
      let v = t.vals[best]
      if (prm?.step && prm.step > 0) { const lo = prm.min ?? 0; v = lo + Math.round((v - lo) / prm.step) * prm.step; v = Number(v.toFixed(6)) }   // 吸附到滑块的步长，和拖滑块一致
      this.onParam(t.key, v)
    }
    this.renderer.domElement.style.cursor = 'grabbing'
  }

  private onUp = (e: PointerEvent) => {
    const d = this.drag
    this.drag = null
    this.controls.enabled = true
    this.renderer.domElement.style.cursor = ''
    try { this.renderer.domElement.releasePointerCapture(e.pointerId) } catch { /* 未捕获 */ }
    this.stopHold()
    if (!d || d.moved || d.held || !d.it.part.tap || !this.sim) return
    this.applyTap(d.it)
  }

  private stopHold() { clearTimeout(this.holdTimer); clearInterval(this.holdIv) }

  private applyTap(it: Interactive) {
    if (!this.sim) return
    const tap = it.part.tap
    if (tap.when !== undefined && this.sim.value(tap.when) <= 0) return
    const prm = this.sim.lesson.params.find(q => q.key === tap.param)
    if (!prm) return
    const cur = this.sim.params[prm.key]
    if (prm.type === 'switch') this.onParam(prm.key, cur > 0 ? 0 : 1)
    else if (prm.type === 'select' && prm.options?.length) {
      const i = prm.options.findIndex(o => o.value === cur)
      this.onParam(prm.key, prm.options[(i + 1) % prm.options.length].value)
    } else this.onParam(prm.key, cur + (tap.step ?? prm.step ?? 1))
  }

  private clear() {
    this.sound.stop()
    this.updaters = []
    this.inter = []
    this.drag = null
    this.stopHold()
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

  private addPart(p: PartSpec, sim: Simulation) {
    const obj = buildPart(p, sim, this.updaters, this.inter)
    obj.traverse(n => {
      const m = n as THREE.Mesh
      if (!m.isMesh) return
      const mat = m.material as THREE.Material
      if (mat instanceof THREE.ShadowMaterial) return
      const glassy = mat.transparent && mat.opacity < 0.9 && !(mat as THREE.MeshPhysicalMaterial).transmission
      m.castShadow = !glassy && !(mat instanceof THREE.MeshBasicMaterial)     // 玻璃壳、液体、光线不投影
      m.receiveShadow = !(mat instanceof THREE.MeshBasicMaterial)
    })
    this.scene.add(obj)
  }
}
