import type { LabSpec } from './types'

/** 弹簧振子规格（第 1 个实验，也是框架回归样例） */
export const springSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'spring-oscillator', name: '弹簧振子', subject: 'physics', grade: '高一' },
  suggested_kps: ['简谐运动', '周期与频率'],
  lessons: [{
    id: 'l1', title: '认识弹簧振子',
    explain: '水平弹簧振子在回复力 F = -kx 作用下做简谐运动，周期 T = 2π√(m/k)。',
    steps: ['观察钩码左右振动', '改变质量和弹簧系数', '点击「记录数据」比较周期'],
    quests: [
      { ask: '把质量调到 0.5 kg、弹簧系数调到 20 N/m，记录理论周期。', check: 'min(0.05 - abs(m - 0.5), 0.5 - abs(k - 20))', measure: { label: '质量', expr: 'm', unit: ' kg', target: 0.5, digits: 1 }, summary: '质量 0.5 kg、弹簧系数 20 N/m 时，周期 T = 2π√(m/k) ≈ 0.99 s。' },
      { ask: '弹簧系数保持 20 N/m，让周期变成上一题的 2 倍，质量要调到多少？调出来并记录。', check: 'min(0.5 - abs(k - 20), 0.03 - abs(2 * PI * sqrt(m / k) - 1.987))', measure: { label: '理论周期', expr: '2 * PI * sqrt(m / k)', unit: ' s', target: 1.99, digits: 2 }, summary: '周期变成 2 倍，质量要变成 4 倍：周期与质量的平方根成正比。' },
      { ask: '质量保持 0.5 kg，增大弹簧系数，让周期缩短到 0.7 s 左右。', check: 'min(0.05 - abs(m - 0.5), 0.03 - abs(2 * PI * sqrt(m / k) - 0.7))', measure: { label: '理论周期', expr: '2 * PI * sqrt(m / k)', unit: ' s', target: 0.7, digits: 2 }, summary: '弹簧越硬，周期越短：周期与弹簧系数的平方根成反比。' },
    ],
    params: [
      { key: 'm', label: '质量', unit: 'kg', min: 0.1, max: 2, step: 0.1, default: 0.5 },
      { key: 'k', label: '弹簧系数', unit: 'N/m', min: 5, max: 50, step: 1, default: 20 },
      { key: 'A', label: '初始位移', unit: 'm', min: 0.1, max: 0.8, step: 0.05, default: 0.4, resets: true },
    ],
    state: { x: 'A', v: 0 },
    derived: [{ name: 'F', expr: '-k * x' }],
    equations: [{ d: 'x', expr: 'v' }, { d: 'v', expr: '-k * x / m' }],
    measures: [{ name: 'Tm', type: 'period', of: 'x' }],
    scene: [
      { part: 'grid', y: -0.3 },
      { part: 'box', id: 'wall', pos: [-1.6, 0, 0], size: [0.1, 0.8, 0.8], color: '#8892a0' },
      { part: 'spring', from: [-1.55, 0, 0], to: ['x', 0, 0] },
      { part: 'ball', id: 'b', pos: ['x', 0, 0], radius: 0.18, color: '#4f7cff', material: 'metal', drag: { param: 'A', axis: 'x', at: 'A' } },
      { part: 'arrow', from: ['x', 0.3, 0], vec: ['F / 40', 0, 0], color: '#e5484d' },
      { part: 'label', pos: [0, 0.8, 0], text: '位移', value: 'x', digits: 2, unit: 'm' },
    ],
    camera: { position: [0, 1.2, 4.5], target: [0, 0, 0] },
    readouts: [
      { label: '位移 x', expr: 'x', unit: 'm', digits: 2 },
      { label: '速度 v', expr: 'v', unit: 'm/s', digits: 2 },
      { label: '理论周期', expr: '2 * PI * sqrt(m / k)', unit: 's', digits: 3 },
      { label: '测得周期', expr: 'Tm', unit: 's', digits: 3 },
    ],
    charts: [{ title: 'x-t', x: 't', y: 'x', yLabel: 'x/m' }, { title: 'v-t', x: 't', y: 'v', yLabel: 'v/(m/s)' }],
  }],
}
