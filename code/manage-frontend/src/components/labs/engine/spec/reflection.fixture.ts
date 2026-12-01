import type { LabSpec } from './types'

/** 光的反射定律（第 4 个内置示例：展示 line 部件 —— 光线、法线、平面镜；纯参数驱动） */
export const reflectionSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'light-reflection', name: '光的反射定律', subject: 'physics', grade: '初二' },
  suggested_kps: ['光的反射', '反射定律', '入射角与反射角'],
  lessons: [{
    id: 'l1', title: '入射角与反射角的关系',
    explain: '光射到平面镜上会被反射：反射光线、入射光线和法线在同一平面内，反射角等于入射角。虚线是法线（垂直于镜面）。',
    steps: ['拖动入射角，观察反射光线怎么变', '比较入射角和反射角的读数', '换几个角度，点「记录数据」'],
    quests: [
      { ask: '把入射角调到 30°，记录此时的反射角。', check: '0.5 - abs(i - 30)', measure: { label: '入射角', expr: 'i', unit: '°', target: 30, digits: 0 }, summary: '入射角是 30° 时，反射角也是 30°：反射角等于入射角。' },
      { ask: '让反射光线与镜面的夹角是 40°，这时入射角是多少？调出这个状态并记录。', check: '0.5 - abs((90 - ra) - 40)', measure: { label: '反射光线与镜面的夹角', expr: '90 - ra', unit: '°', target: 40, digits: 0 }, summary: '反射光线与镜面成 40°，说明反射角是 50°，所以入射角也是 50°（夹角 = 90° − 角）。' },
      { ask: '让入射光线与反射光线之间的夹角恰好是 120°，调出来并记录。', check: '0.5 - abs(2 * ra - 120)', measure: { label: '入射光线与反射光线的夹角', expr: '2 * ra', unit: '°', target: 120, digits: 0 }, summary: '两条光线的夹角 = 入射角 + 反射角 = 2 × 入射角，所以入射角是 60°。' },
    ],
    params: [{ key: 'i', label: '入射角', unit: '°', min: 0, max: 80, step: 5, default: 40 }],
    state: {}, equations: [],
    derived: [{ name: 'sx', expr: 'sin(i * PI / 180)' }, { name: 'cy', expr: 'cos(i * PI / 180)' }, { name: 'ra', expr: 'atan(sx / cy) * 180 / PI' }],   // ra：由反射光线的端点（3sx, 3cy）反算出来的反射角
    scene: [
      { part: 'grid', plane: 'xy', size: 8, divisions: 16 },
      { part: 'box', pos: [0, -0.06, 0], size: [6, 0.12, 0.3], color: '#c8d3df', material: 'metal' },
      { part: 'line', from: [0, 0, 0.03], to: [0, 3, 0.03], color: '#f08c00', dashed: true },       // 法线：橙色虚线（略微前移，避免和网格中线重叠）
      { part: 'line', from: ['-3 * sx', '3 * cy', 0], to: [0, 0, 0], color: '#e5484d', width: 0.03, arrow: true },
      { part: 'line', from: [0, 0, 0], to: ['3 * sx', '3 * cy', 0], color: '#2f9e44', width: 0.03, arrow: true },
      { part: 'ball', pos: ['-3 * sx', '3 * cy', 0], radius: 0.12, color: '#e5484d', drag: { param: 'i', axis: 'x' } },
      { part: 'label', pos: ['-1.8 * sx - 0.5', '1.8 * cy + 0.3', 0], text: '入射光线' },
      { part: 'label', pos: ['1.8 * sx + 0.5', '1.8 * cy + 0.3', 0], text: '反射光线' },
      { part: 'label', pos: [0.45, 2.7, 0], text: '法线' },
      { part: 'label', pos: [0, -0.55, 0], text: '平面镜' },
    ],
    camera: { position: [0, 1.6, 8], target: [0, 1.4, 0] },
    readouts: [
      { label: '入射角', expr: 'i', unit: '°', digits: 0 },
      { label: '反射角', expr: 'ra', unit: '°', digits: 1 },
      { label: '两角之差', expr: 'ra - i', unit: '°', digits: 1 },
    ],
  }],
}
