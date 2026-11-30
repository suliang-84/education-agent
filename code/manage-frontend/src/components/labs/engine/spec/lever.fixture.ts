import type { LabSpec } from './types'

/** 杠杆平衡条件（第 3 个实验：刚体转动 + 限位，与弹簧、函数图像类型都不同） */
export const leverSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'lever-balance', name: '杠杆平衡条件', subject: 'physics', grade: '初二' },
  suggested_kps: ['杠杆', '力矩平衡', '动力×动力臂=阻力×阻力臂'],
  lessons: [{
    id: 'l1', title: '探究杠杆的平衡条件',
    explain: '杠杆平衡时：动力 × 动力臂 = 阻力 × 阻力臂，即 m₁·d₁ = m₂·d₂。哪边力矩大，哪边下沉；两边相等时保持水平。',
    steps: ['调整左右钩码的质量和位置', '观察杠杆倾斜方向', '找到让杠杆水平的组合，点「记录数据」'],
    task: { goal: '找出杠杆平衡时两边质量与力臂的关系', done_when: { records_at_least: 3 }, summary: '平衡时 m₁·d₁ = m₂·d₂：力臂越长越省力，质量与力臂成反比。' },
    params: [
      { key: 'm1', label: '左质量', unit: 'kg', min: 0.2, max: 3, step: 0.1, default: 1 },
      { key: 'd1', label: '左力臂', unit: 'm', min: 0.3, max: 1.8, step: 0.1, default: 1 },
      { key: 'm2', label: '右质量', unit: 'kg', min: 0.2, max: 3, step: 0.1, default: 1 },
      { key: 'd2', label: '右力臂', unit: 'm', min: 0.3, max: 1.8, step: 0.1, default: 1.5 },
    ],
    state: { th: 0, w: 0 },
    derived: [
      { name: 'tau', expr: '9.8 * (m2 * d2 - m1 * d1)' },
      { name: 'I', expr: 'm1 * d1 * d1 + m2 * d2 * d2 + 0.1' },
    ],
    equations: [
      { d: 'th', expr: 'w' },
      // 力矩驱动 + 阻尼 + 限位弹簧（±0.3 rad 外被强力拉回，模拟支座挡板）
      { d: 'w', expr: '(tau * cos(th) - 4 * w - 2000 * (th - clamp(th, -0.3, 0.3))) / I' },
    ],
    scene: [
      { part: 'grid', y: -2 },
      { part: 'lever', length: 4, angle: 'th', left: { dist: 'd1', mass: 'm1' }, right: { dist: 'd2', mass: 'm2' } },
    ],
    camera: { position: [0, 0.8, 6], target: [0, -0.6, 0] },
    readouts: [
      { label: '左力矩 m₁d₁', expr: '9.8 * m1 * d1', unit: 'N·m', digits: 2 },
      { label: '右力矩 m₂d₂', expr: '9.8 * m2 * d2', unit: 'N·m', digits: 2 },
      { label: '力矩差', expr: 'tau', unit: 'N·m', digits: 2 },
      { label: '倾角', expr: 'th * 180 / PI', unit: '°', digits: 1 },
    ],
  }],
}
