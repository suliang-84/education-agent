import type { LabSpec } from './types'

/** 弹跳小球：事件（落地反弹、静止后结束）+ 拖尾轨迹 */
export const bounceSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'bouncing-ball', name: '弹性小球与反弹', subject: 'physics', grade: '高一' },
  suggested_kps: ['自由落体', '碰撞与恢复系数', '机械能损失'],
  lessons: [{
    id: 'l1', title: '恢复系数决定反弹高度',
    explain: '小球落地后以 e 倍的速度弹起（e 叫恢复系数）。反弹到的最大高度约为 e² 乘以下落高度，所以 e 越小，反弹越矮，机械能损失越多。',
    steps: ['点播放，观察小球一次次反弹', '改变恢复系数 e，比较反弹的高度', '记录不同 e 下的数据，对照「理论第一次反弹高度」'],
    quests: [
      { ask: '下落高度调到 2 m、恢复系数调到 0.5，记录理论第一次反弹高度。', check: 'min(0.25 - abs(h - 2), 0.03 - abs(e - 0.5))', measure: { label: '恢复系数 e', expr: 'e', target: 0.5, digits: 2 }, summary: '第一次反弹的最大高度约为 e²·h = 0.25 × 2 = 0.5 m。' },
      { ask: '下落高度 4 m，把恢复系数调到让理论第一次反弹高度约为 1 m。', check: 'min(0.25 - abs(h - 4), 0.06 - abs(e * e * h - 1))', measure: { label: '理论第一次反弹高度', expr: 'e * e * h', unit: ' m', target: 1, digits: 2 }, summary: 'e²·h = 1，h = 4 时 e = 0.5：反弹高度与恢复系数的平方成正比。' },
      { ask: '下落高度 3 m，想让小球反弹得尽量高，恢复系数应该调到最大。', check: 'min(0.25 - abs(h - 3), e - 0.94)', measure: { label: '恢复系数 e', expr: 'e', digits: 2 }, summary: '恢复系数越接近 1，机械能损失越少，反弹越高；e = 1 时是理想的弹性碰撞。' },
    ],
    params: [
      { key: 'e', label: '恢复系数 e', min: 0.2, max: 0.95, step: 0.05, default: 0.75 },
      { key: 'h', label: '下落高度', unit: 'm', min: 1, max: 4, step: 0.5, default: 3, resets: true },
    ],
    state: { y: 'h', v: 0, n: 0 },
    equations: [{ d: 'y', expr: 'v' }, { d: 'v', expr: '-9.8' }],
    events: [
      { when: '-y', set: { y: 0, v: 'e * sqrt(max(v * v + 19.6 * y, 0))', n: 'n + 1' } },   // 落地速度按「刚好碰到地面」的时刻修正（积分步长会让球略微陷入地面）
      { when: '0.05 - abs(v) - y', halt: true },
    ],
    scene: [
      { part: 'box', pos: [0, -0.1, 0], size: [6, 0.2, 1.5], color: '#9fb3c8' },
      { part: 'ball', id: 'b', pos: [0, 'y + 0.2', 0], radius: 0.2, color: '#e5484d', material: 'rubber', trail: 400, drag: { param: 'h', axis: 'y', at: 'h + 0.2' } },
      { part: 'label', pos: [1.6, 'h', 0], text: '起点高度', value: 'h', digits: 1, unit: 'm' },
    ],
    camera: { position: [0, 2.2, 9], target: [0, 1.8, 0] },
    readouts: [
      { label: '高度 y', expr: 'y', unit: 'm', digits: 2 },
      { label: '速度 v', expr: 'v', unit: 'm/s', digits: 2 },
      { label: '反弹次数', expr: 'n', digits: 0 },
      { label: '理论第一次反弹高度', expr: 'e * e * h', unit: 'm', digits: 2 },
    ],
    charts: [{ title: 'y-t', x: 't', y: 'y', yLabel: 'y/m', window: 8 }],
  }],
}

/** 斜面滑块：分组整体旋转、开关参数（有无摩擦）、到达底端事件 */
export const inclineSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'inclined-plane', name: '斜面上的滑块', subject: 'physics', grade: '高一' },
  suggested_kps: ['牛顿第二定律', '斜面受力分析', '滑动摩擦'],
  lessons: [{
    id: 'l1', title: '斜面倾角与摩擦对加速度的影响',
    explain: '滑块沿斜面下滑的加速度为 a = g(sinθ − μcosθ)。没有摩擦时 a = g·sinθ，只取决于倾角；有摩擦时还要减去 μ·g·cosθ。',
    steps: ['打开或关闭「摩擦」开关，比较加速度', '改变倾角，观察滑块下滑的快慢', '记录几组数据，验证公式'],
    quests: [
      { ask: '关掉摩擦开关，倾角调到 30°，记录加速度。', check: 'min(0.5 - fr, 0.5 - abs(th - 30))', measure: { label: '加速度', expr: 'a', unit: ' m/s²', target: 4.9, digits: 2 }, summary: '没有摩擦时 a = g·sinθ = 9.8 × 0.5 = 4.9 m/s²。' },
      { ask: '打开摩擦，倾角 30°，摩擦因数调到 0.2，记录加速度。', check: 'min(fr - 0.5, 0.5 - abs(th - 30), 0.03 - abs(mu - 0.2))', measure: { label: '加速度', expr: 'a', unit: ' m/s²', target: '9.8 * (0.5 - 0.2 * cos(PI / 6))', digits: 2 }, summary: '有摩擦时 a = g(sinθ − μcosθ) ≈ 3.2 m/s²，比无摩擦时小。' },
      { ask: '打开摩擦，倾角 20°，把摩擦因数调大，让滑块刚好滑不动（加速度为 0）。', check: 'min(fr - 0.5, 0.5 - abs(th - 20), 0.001 - a)', measure: { label: '加速度', expr: 'a', unit: ' m/s²', target: 0, digits: 2 }, summary: 'μ ≥ tanθ 时下滑分力小于最大静摩擦，滑块不动；20° 时 tanθ ≈ 0.36，所以 μ 要不小于 0.4。' },
    ],
    params: [
      { key: 'th', label: '斜面倾角', unit: '°', min: 10, max: 50, step: 5, default: 30 },
      { key: 'fr', label: '摩擦', type: 'switch', default: 0 },
      { key: 'mu', label: '摩擦因数 μ', min: 0.05, max: 0.5, step: 0.05, default: 0.2 },
    ],
    state: { s: 0, v: 0 },
    derived: [{ name: 'a', expr: 'max(0, 9.8 * (sin(th * PI / 180) - fr * mu * cos(th * PI / 180)))' }],
    equations: [{ d: 's', expr: 'v' }, { d: 'v', expr: 'a' }],
    events: [{ when: 's - 3.6', set: { s: 3.6, v: 'sqrt(max(v * v - 2 * a * (s - 3.6), 0))' }, halt: true }],
    scene: [
      { part: 'box', pos: [0, -0.1, 0], size: [9, 0.2, 2], color: '#b8c0cc' },
      {
        part: 'group', pos: [3, 0, 0], rot: [0, 0, '-th'],
        children: [
          { part: 'box', pos: [-2.5, -0.06, 0], size: [5, 0.12, 1.4], color: '#b08a5a' },
          { part: 'box', pos: ['-4.5 + s + 0.9', 0.2, 0], size: [0.5, 0.3, 0.5], color: '#4f7cff' },
        ],
      },
    ],
    camera: { position: [0, 2.4, 9], target: [0, 1.6, 0] },
    readouts: [
      { label: '加速度 a', expr: 'a', unit: 'm/s²', digits: 2 },
      { label: '速度 v', expr: 'v', unit: 'm/s', digits: 2 },
      { label: '位移 s', expr: 's', unit: 'm', digits: 2 },
      { label: '无摩擦时 g·sinθ', expr: '9.8 * sin(th * PI / 180)', unit: 'm/s²', digits: 2 },
    ],
    charts: [{ title: 'v-t', x: 't', y: 'v', yLabel: 'v/(m/s)', window: 6 }],
  }],
}

/** 抛体运动：圆弧标出抛射角、拖尾画轨迹、落地事件结束 */
export const projectileSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'projectile-motion', name: '抛体运动', subject: 'physics', grade: '高一' },
  suggested_kps: ['抛体运动', '运动的合成与分解', '射程与射高'],
  lessons: [{
    id: 'l1', title: '抛射角与射程',
    explain: '小球以速度 v₀、与水平方向成 θ 角抛出。水平方向匀速，竖直方向匀变速，射程 R = v₀²·sin2θ / g，θ = 45° 时射程最远。',
    steps: ['拖动抛射角，观察轨迹形状', '比较 30° 与 60°、45° 的射程', '记录数据，找射程最远的角度'],
    quests: [
      { ask: '初速度 9 m/s、抛射角 30°，记录理论射程。', check: 'min(0.5 - abs(v0 - 9), 0.5 - abs(ang - 30))', measure: { label: '抛射角', expr: 'ang', unit: '°', target: 30, digits: 0 }, summary: '射程 R = v₀²·sin2θ / g，30° 时 R ≈ 7.2 m。' },
      { ask: '初速度保持 9 m/s，找到射程最远的抛射角。', check: 'min(0.5 - abs(v0 - 9), 0.5 - abs(ang - 45))', measure: { label: '理论射程', expr: 'v0 * v0 * sin(2 * ang * PI / 180) / 9.8', unit: ' m', digits: 2 }, summary: '不计空气阻力时，抛射角为 45° 时 sin2θ = 1，射程最远。' },
      { ask: '初速度保持 9 m/s，找一个和 30° 射程相同的另一个抛射角。', check: 'min(0.5 - abs(v0 - 9), 0.5 - abs(ang - 60))', measure: { label: '抛射角', expr: 'ang', unit: '°', target: 60, digits: 0 }, summary: '与 45° 对称的两个角（30° 和 60°）射程相同，因为 sin2θ 相等。' },
    ],
    params: [
      { key: 'v0', label: '初速度', unit: 'm/s', min: 4, max: 12, step: 1, default: 9 },
      { key: 'ang', label: '抛射角', unit: '°', min: 15, max: 75, step: 5, default: 45, resets: true },
    ],
    state: { x: 0, y: 0, vx: 'v0 * cos(ang * PI / 180)', vy: 'v0 * sin(ang * PI / 180)' },
    equations: [{ d: 'x', expr: 'vx' }, { d: 'y', expr: 'vy' }, { d: 'vy', expr: '-9.8' }],
    events: [{ when: '-y', set: { y: 0, x: 'x - vx * y / vy' }, halt: true }],   // 落点按「刚好落地」的时刻插值，射程与理论值吻合,
    scene: [
      { part: 'box', pos: [5, -0.1, 0], size: [16, 0.2, 1.5], color: '#9fb3c8' },
      { part: 'arc', center: [0, 0, 0], radius: 1.1, from: 0, to: 'ang', color: '#f08c00' },
      { part: 'label', pos: [1.5, 0.5, 0], text: '抛射角', value: 'ang', digits: 0, unit: '°' },
      { part: 'line', from: [0, 0, 0], to: ['1.6 * cos(ang * PI / 180)', '1.6 * sin(ang * PI / 180)', 0], color: '#f08c00', width: 0.03, arrow: true },
      { part: 'ball', id: 'b', pos: ['x', 'y + 0.15', 0], radius: 0.15, color: '#e5484d', trail: 500 },
      { part: 'label', pos: ['v0 * v0 * sin(2 * ang * PI / 180) / 9.8', -0.55, 0], text: '理论落点', value: 'v0 * v0 * sin(2 * ang * PI / 180) / 9.8', digits: 1, unit: 'm' },
    ],
    camera: { position: [5.5, 3, 14], target: [5.5, 2.2, 0] },
    readouts: [
      { label: '水平位移 x', expr: 'x', unit: 'm', digits: 2 },
      { label: '高度 y', expr: 'y', unit: 'm', digits: 2 },
      { label: '理论射程', expr: 'v0 * v0 * sin(2 * ang * PI / 180) / 9.8', unit: 'm', digits: 2 },
      { label: '理论射高', expr: '(v0 * sin(ang * PI / 180)) ^ 2 / 19.6', unit: 'm', digits: 2 },
    ],
    charts: [{ title: 'y-x（轨迹）', x: 'x', y: 'y', yLabel: 'y/m' }],
  }],
}
