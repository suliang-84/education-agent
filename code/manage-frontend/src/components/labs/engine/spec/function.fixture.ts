import type { LabSpec } from './types'

/** 函数图像变换（第 2 个实验：数学、无动力学，纯参数驱动） */
export const functionSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'function-transform', name: '函数图像变换', subject: 'math', grade: '高一' },
  suggested_kps: ['函数图像平移', '二次函数', '三角函数图像'],
  lessons: [
    {
      id: 'l1', title: '二次函数的平移',
      explain: '把 y = x² 向右平移 h、向上平移 k，得到 y = (x - h)² + k，顶点从原点移到 (h, k)。虚线是原函数 y = x²。',
      steps: ['拖动 h，观察顶点左右移动', '拖动 k，观察顶点上下移动', '换几组 (h, k)，点「记录数据」'],
      quests: [
        { ask: '把抛物线的顶点移到 (2, 0)。', check: 'min(0.25 - abs(h - 2), 0.25 - abs(k))', measure: { label: '水平平移 h', expr: 'h', target: 2, digits: 1 }, summary: '顶点是 (h, k)：h = 2、k = 0 时，顶点在 (2, 0)。' },
        { ask: '让抛物线的顶点落在 (-1.5, 3)。', check: 'min(0.25 - abs(h + 1.5), 0.25 - abs(k - 3))', measure: { label: '水平平移 h', expr: 'h', target: -1.5, digits: 1 }, summary: 'h 控制左右（向左移 h 取负），k 控制上下，顶点就是 (h, k)。' },
        { ask: '让抛物线的对称轴是直线 x = 1，并且最小值是 -2。', check: 'min(0.25 - abs(h - 1), 0.25 - abs(k + 2))', measure: { label: '最小值', expr: 'k', target: -2, digits: 1 }, summary: '对称轴是 x = h，最小值是 k：h = 1、k = -2。' },
      ],
      params: [
        { key: 'h', label: '水平平移 h', min: -4, max: 4, step: 0.5, default: 0 },
        { key: 'k', label: '竖直平移 k', min: -4, max: 4, step: 0.5, default: 0 },
      ],
      state: {}, equations: [],
      scene: [
        { part: 'grid', plane: 'xy', size: 12, divisions: 12 },
        { part: 'axes', size: 6 },
        { part: 'curve', fn: 'x^2', from: -6, to: 6, color: '#8892a0', dashed: true },
        { part: 'curve', fn: '(x - h)^2 + k', from: -6, to: 6, color: '#4f7cff' },
        { part: 'ball', pos: ['h', 'k', 0], radius: 0.12, color: '#e5484d', drag: [{ param: 'h', axis: 'x' }, { param: 'k', axis: 'y' }] },
        { part: 'label', pos: ['h', '(k) - 0.6', 0], text: '顶点', value: 'h', digits: 1 },
      ],
      camera: { position: [0, 1, 13], target: [0, 1, 0] },
      readouts: [
        { label: '顶点横坐标', expr: 'h', digits: 1 },
        { label: '顶点纵坐标', expr: 'k', digits: 1 },
        { label: '最小值', expr: 'k', digits: 1 },
      ],
    },
    {
      id: 'l2', title: '正弦函数的振幅与周期',
      explain: 'y = a·sin(b·x)：a 决定振幅（负数则上下翻转），b 决定周期 T = 2π / |b|。虚线是 y = sin x。',
      steps: ['改变 a，观察高度和翻转', '改变 b，观察波的疏密', '对照读数里的振幅与周期'],
      quests: [
        { ask: '让振幅是 2（a 取正数）。', check: '0.05 - abs(a - 2)', measure: { label: '振幅系数 a', expr: 'a', target: 2, digits: 2 }, summary: '振幅等于 |a|：a = 2 时波峰高度是 2。' },
        { ask: '让周期等于 π（约 3.14）。', check: '0.05 - abs(b - 2)', measure: { label: '周期 T', expr: '2 * PI / abs(b)', target: 'PI', digits: 2 }, summary: '周期 T = 2π / |b|：b = 2 时周期是 π，b 越大波越密。' },
        { ask: '让波形上下翻转，同时振幅是 1.5、周期是 2π / 3。', check: 'min(0.05 - abs(a + 1.5), 0.05 - abs(b - 3))', measure: { label: '振幅系数 a', expr: 'a', target: -1.5, digits: 2 }, summary: 'a 为负数时波形上下翻转；振幅是 |a| = 1.5，b = 3 时周期是 2π / 3。' },
      ],
      params: [
        { key: 'a', label: '振幅系数 a', min: -3, max: 3, step: 0.25, default: 1 },
        { key: 'b', label: '频率系数 b', min: 0.5, max: 4, step: 0.25, default: 1 },
      ],
      state: {}, equations: [],
      scene: [
        { part: 'grid', plane: 'xy', size: 12, divisions: 12 },
        { part: 'axes', size: 6 },
        { part: 'curve', fn: 'sin(x)', from: -6, to: 6, color: '#8892a0', dashed: true },
        { part: 'curve', fn: 'a * sin(b * x)', from: -6, to: 6, color: '#4f7cff' },
      ],
      camera: { position: [0, 0, 13], target: [0, 0, 0] },
      readouts: [
        { label: '振幅 |a|', expr: 'abs(a)', digits: 2 },
        { label: '周期 T', expr: '2 * PI / abs(b)', unit: '', digits: 3 },
      ],
    },
  ],
}
