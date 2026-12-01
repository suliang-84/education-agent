import * as THREE from 'three'
import type { MaterialKind } from '../spec/types'

/** 材质预设：学生看到的是「玻璃 / 金属 / 木头…」，而不是一团单色。纹理全部用 canvas 程序生成，不依赖外部图片 */
export const MATERIALS = ['plastic', 'metal', 'brushed', 'wood', 'glass', 'rubber', 'ceramic', 'water', 'matte'] as const
export type { MaterialKind }

const cache = new Map<string, THREE.CanvasTexture | null>()

function texture(kind: 'wood' | 'brushed'): THREE.CanvasTexture | null {
  if (cache.has(kind)) return cache.get(kind)!
  let tex: THREE.CanvasTexture | null = null
  if (typeof document !== 'undefined') {
    const c = document.createElement('canvas'); c.width = 256; c.height = 256
    const g = c.getContext('2d')
    if (g) {
      let seed = kind === 'wood' ? 7 : 13
      const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
      g.fillStyle = '#fff'; g.fillRect(0, 0, 256, 256)
      if (kind === 'wood') {
        // 木纹：横向的深浅条纹 + 少量节疤式的波动
        for (let y = 0; y < 256; y++) {
          const w = 0.5 + 0.5 * Math.sin(y * 0.35 + Math.sin(y * 0.05) * 3) * (0.6 + 0.4 * rnd())
          g.fillStyle = `rgba(90,55,20,${0.06 + 0.16 * w})`; g.fillRect(0, y, 256, 1)
        }
        for (let i = 0; i < 60; i++) { g.fillStyle = `rgba(70,40,10,${0.05 + 0.08 * rnd()})`; g.fillRect(rnd() * 256, rnd() * 256, 20 + rnd() * 90, 1) }
      } else {
        // 拉丝金属：细密的横向划痕
        for (let i = 0; i < 900; i++) { const v = rnd() > 0.5 ? 255 : 80; g.fillStyle = `rgba(${v},${v},${v},${0.03 + 0.07 * rnd()})`; g.fillRect(rnd() * 256, rnd() * 256, 10 + rnd() * 120, 1) }
      }
      tex = new THREE.CanvasTexture(c); tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4
    }
  }
  cache.set(kind, tex)
  return tex
}

/** 按预设生成材质；color 是主色（木头 / 拉丝金属的纹理叠在主色上） */
export function makeMaterial(kind: MaterialKind | undefined, color: string): THREE.Material {
  const c = new THREE.Color(color)
  switch (kind) {
    case 'metal': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 1, roughness: 0.22, envMapIntensity: 1.3 })
    case 'brushed': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0.95, roughness: 0.4, map: texture('brushed'), anisotropy: 0.6 })
    case 'wood': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.62, map: texture('wood') })
    case 'rubber': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.92 })
    case 'matte': return new THREE.MeshStandardMaterial({ color: c, metalness: 0, roughness: 0.85 })
    case 'ceramic': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.18, clearcoat: 0.8, clearcoatRoughness: 0.1 })
    case 'glass': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.03, transmission: 1, thickness: 0.6, ior: 1.5, specularIntensity: 1, envMapIntensity: 1.4, attenuationColor: c, attenuationDistance: 3 })
    case 'water': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.04, transparent: true, opacity: 0.72, ior: 1.33, clearcoat: 1, clearcoatRoughness: 0.03, envMapIntensity: 1.2 })
    default: return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0.05, roughness: 0.42, clearcoat: 0.35, clearcoatRoughness: 0.35 })   // plastic：默认
  }
}
