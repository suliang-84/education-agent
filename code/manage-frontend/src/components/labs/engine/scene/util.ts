import * as THREE from 'three'
import type { Vec3 } from '../spec/types'
import type { Simulation } from '../solver/simulation'

const COLOR_RE = /^#[0-9a-fA-F]{6}$/
export const col = (c: string | undefined, d: string) => (c && COLOR_RE.test(c) ? c : d)
export const DEG = Math.PI / 180
export const vec = (sim: Simulation, v: Vec3) => new THREE.Vector3(sim.value(v[0]), sim.value(v[1]), sim.value(v[2]))
export type Updater = () => void

/** 线段：实线是细圆柱（有粗细），虚线是 LineDashedMaterial；arrow 在终点加圆锥箭头 */
export function segment(color: string, w: number, dashed: boolean, arrow: boolean) {
  const root = new THREE.Group()
  let body: THREE.Object3D, dashedLine: THREE.Line | null = null
  if (dashed) {
    const geo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(0, 1, 0)])
    dashedLine = new THREE.Line(geo, new THREE.LineDashedMaterial({ color, dashSize: 0.12, gapSize: 0.08 })); dashedLine.frustumCulled = false; body = dashedLine
  } else body = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, 10), new THREE.MeshBasicMaterial({ color }))
  const head = arrow ? new THREE.Mesh(new THREE.ConeGeometry(1, 1, 14), new THREE.MeshBasicMaterial({ color })) : null
  root.add(body); if (head) root.add(head)
  const up = new THREE.Vector3(0, 1, 0)
  return {
    root,
    set(a: THREE.Vector3, b: THREE.Vector3) {
      const dir = b.clone().sub(a), len = dir.length(); root.visible = len > 1e-4
      if (!root.visible) return
      dir.normalize()
      const q = new THREE.Quaternion().setFromUnitVectors(up, dir)
      const headLen = head ? Math.min(0.22, len * 0.35) : 0, bodyLen = Math.max(1e-4, len - headLen)
      if (dashedLine) {
        const pos = dashedLine.geometry.attributes.position as THREE.BufferAttribute
        pos.setXYZ(0, a.x, a.y, a.z); pos.setXYZ(1, a.x + dir.x * bodyLen, a.y + dir.y * bodyLen, a.z + dir.z * bodyLen); pos.needsUpdate = true; dashedLine.computeLineDistances()
      } else { body.position.copy(a).addScaledVector(dir, bodyLen / 2); body.quaternion.copy(q); body.scale.set(w, bodyLen, w) }
      if (head) { head.position.copy(b).addScaledVector(dir, -headLen / 2); head.quaternion.copy(q); head.scale.set(w * 3.2, headLen, w * 3.2) }
    },
  }
}

