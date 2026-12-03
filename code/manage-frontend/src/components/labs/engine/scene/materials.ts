import * as THREE from 'three'
import type { MaterialKind } from '../spec/types'

/** 材质预设：学生看到的是「玻璃 / 金属 / 木头…」，而不是一团单色。纹理全部用 canvas 程序生成，不依赖外部图片 */
export const MATERIALS = ['plastic', 'metal', 'brushed', 'wood', 'glass', 'rubber', 'ceramic', 'water', 'matte', 'marble', 'concrete', 'tile', 'grass', 'sand', 'paper'] as const
export type { MaterialKind }

type TexKind = 'wood' | 'brushed' | 'marble' | 'concrete' | 'tile' | 'grass' | 'sand' | 'paper'
const canvases = new Map<string, HTMLCanvasElement | null>()
const textures = new Map<string, THREE.CanvasTexture>()

/** 程序生成的纹理画布（白底、深浅笔触，主色会乘在上面）。同一种只画一次，不同的重复次数共用这张画布 */
function canvasFor(kind: TexKind): HTMLCanvasElement | null {
  if (canvases.has(kind)) return canvases.get(kind)!
  let out: HTMLCanvasElement | null = null
  if (typeof document !== 'undefined') {
    const c = document.createElement('canvas'); c.width = 256; c.height = 256
    const g = c.getContext('2d')
    if (g) {
      let seed = [...kind].reduce((n, ch) => n * 31 + ch.charCodeAt(0), 7) % 2147483646 + 1
      const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
      g.fillStyle = '#fff'; g.fillRect(0, 0, 256, 256)
      if (kind === 'wood') {
        // 木纹：横向的深浅条纹 + 少量节疤式的波动
        for (let y = 0; y < 256; y++) {
          const w = 0.5 + 0.5 * Math.sin(y * 0.35 + Math.sin(y * 0.05) * 3) * (0.6 + 0.4 * rnd())
          g.fillStyle = `rgba(90,55,20,${0.06 + 0.16 * w})`; g.fillRect(0, y, 256, 1)
        }
        for (let i = 0; i < 60; i++) { g.fillStyle = `rgba(70,40,10,${0.05 + 0.08 * rnd()})`; g.fillRect(rnd() * 256, rnd() * 256, 20 + rnd() * 90, 1) }
      } else if (kind === 'brushed') {
        // 拉丝金属：细密的横向划痕
        for (let i = 0; i < 900; i++) { const v = rnd() > 0.5 ? 255 : 80; g.fillStyle = `rgba(${v},${v},${v},${0.03 + 0.07 * rnd()})`; g.fillRect(rnd() * 256, rnd() * 256, 10 + rnd() * 120, 1) }
      } else if (kind === 'marble') {
        // 大理石：几条弯曲的灰色纹路 + 细小的云状斑
        for (let i = 0; i < 9; i++) {
          let x = rnd() * 256, y = rnd() * 256; const ang = rnd() * Math.PI
          g.strokeStyle = `rgba(80,90,105,${0.12 + 0.2 * rnd()})`; g.lineWidth = 0.6 + 1.6 * rnd(); g.beginPath(); g.moveTo(x, y)
          for (let k = 0; k < 40; k++) { x += Math.cos(ang + Math.sin(k * 0.3 + i) * 0.9) * 7; y += Math.sin(ang + Math.sin(k * 0.3 + i) * 0.9) * 7; g.lineTo((x + 256) % 256, (y + 256) % 256) }
          g.stroke()
        }
        for (let i = 0; i < 160; i++) { g.fillStyle = `rgba(120,130,145,${0.02 + 0.04 * rnd()})`; g.beginPath(); g.arc(rnd() * 256, rnd() * 256, 4 + rnd() * 16, 0, 7); g.fill() }
      } else if (kind === 'concrete') {
        // 水泥：颗粒状的深浅斑点
        for (let i = 0; i < 5000; i++) { const v = rnd() > 0.5 ? 255 : 60; g.fillStyle = `rgba(${v},${v},${v},${0.04 + 0.1 * rnd()})`; g.fillRect(rnd() * 256, rnd() * 256, 1 + rnd() * 2, 1 + rnd() * 2) }
      } else if (kind === 'tile') {
        // 瓷砖：四周一圈勾缝 + 极淡的釉面反光，重复起来就是整片地砖
        g.fillStyle = 'rgba(0,0,0,0.045)'; g.fillRect(0, 0, 256, 256)
        g.fillStyle = '#fff'; g.fillRect(4, 4, 248, 248)
        g.strokeStyle = 'rgba(0,0,0,0.28)'; g.lineWidth = 4; g.strokeRect(2, 2, 252, 252)
        const gr = g.createLinearGradient(0, 0, 256, 256); gr.addColorStop(0, 'rgba(255,255,255,0.0)'); gr.addColorStop(0.5, 'rgba(0,0,0,0.04)'); gr.addColorStop(1, 'rgba(255,255,255,0)')
        g.fillStyle = gr; g.fillRect(4, 4, 248, 248)
      } else if (kind === 'grass') {
        // 草地：密集的短草叶
        for (let i = 0; i < 2600; i++) { const x = rnd() * 256, y = rnd() * 256, v = rnd() > 0.5 ? 255 : 30; g.strokeStyle = `rgba(${v},${v},${v},${0.05 + 0.12 * rnd()})`; g.lineWidth = 1; g.beginPath(); g.moveTo(x, y); g.lineTo(x + (rnd() - 0.5) * 3, y - 3 - rnd() * 6); g.stroke() }
      } else if (kind === 'sand') {
        // 沙：细小的亮暗颗粒
        for (let i = 0; i < 7000; i++) { const v = rnd() > 0.5 ? 255 : 70; g.fillStyle = `rgba(${v},${v},${v},${0.05 + 0.1 * rnd()})`; g.fillRect(rnd() * 256, rnd() * 256, 1, 1) }
      } else {
        // 纸：极淡的纤维
        for (let i = 0; i < 500; i++) { g.fillStyle = `rgba(120,120,110,${0.015 + 0.03 * rnd()})`; g.fillRect(rnd() * 256, rnd() * 256, 2 + rnd() * 10, 1) }
      }
      out = c
    }
  }
  canvases.set(kind, out)
  return out
}

/** 纹理贴图：repeat 是在 x / y 方向重复的次数（大平面的地砖 / 草地要重复才不会被拉糊） */
function texture(kind: TexKind, repeat: [number, number] = [1, 1]): THREE.CanvasTexture | null {
  const c = canvasFor(kind)
  if (!c) return null
  const key = `${kind}:${repeat[0]}x${repeat[1]}`
  let tex = textures.get(key)
  if (!tex) {
    tex = new THREE.CanvasTexture(c); tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.repeat.set(repeat[0], repeat[1]); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4
    textures.set(key, tex)
  }
  return tex
}

/** 按预设生成材质；color 是主色（木头 / 拉丝金属的纹理叠在主色上） */
export function makeMaterial(kind: MaterialKind | undefined, color: string, repeat?: [number, number]): THREE.Material {
  const c = new THREE.Color(color)
  switch (kind) {
    case 'metal': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 1, roughness: 0.22, envMapIntensity: 1.3 })
    case 'brushed': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0.95, roughness: 0.4, map: texture('brushed', repeat), anisotropy: 0.6 })
    case 'wood': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.62, map: texture('wood', repeat) })
    case 'rubber': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.92 })
    case 'marble': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.14, clearcoat: 1, clearcoatRoughness: 0.06, map: texture('marble', repeat) })
    case 'concrete': return new THREE.MeshStandardMaterial({ color: c, metalness: 0, roughness: 0.96, map: texture('concrete', repeat) })
    case 'tile': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.22, clearcoat: 0.7, clearcoatRoughness: 0.12, map: texture('tile', repeat) })
    case 'grass': return new THREE.MeshStandardMaterial({ color: c, metalness: 0, roughness: 1, map: texture('grass', repeat) })
    case 'sand': return new THREE.MeshStandardMaterial({ color: c, metalness: 0, roughness: 1, map: texture('sand', repeat) })
    case 'paper': return new THREE.MeshStandardMaterial({ color: c, metalness: 0, roughness: 0.9, map: texture('paper', repeat) })
    case 'matte': return new THREE.MeshStandardMaterial({ color: c, metalness: 0, roughness: 0.85 })
    case 'ceramic': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.18, clearcoat: 0.8, clearcoatRoughness: 0.1 })
    case 'glass': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.03, transmission: 1, thickness: 0.6, ior: 1.5, specularIntensity: 1, envMapIntensity: 1.4, attenuationColor: c, attenuationDistance: 3 })
    case 'water': return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0, roughness: 0.04, transparent: true, opacity: 0.72, ior: 1.33, clearcoat: 1, clearcoatRoughness: 0.03, envMapIntensity: 1.2 })
    default: return new THREE.MeshPhysicalMaterial({ color: c, metalness: 0.05, roughness: 0.42, clearcoat: 0.35, clearcoatRoughness: 0.35 })   // plastic：默认
  }
}
