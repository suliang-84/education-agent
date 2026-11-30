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
      task: { goal: '找出顶点坐标与 h、k 的关系', done_when: { records_at_least: 3 }, summary: 'y = (x - h)² + k 的顶点是 (h, k)：h 控制左右平移（注意符号），k 控制上下平移。' },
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
        { part: 'ball', pos: ['h', 'k', 0], radius: 0.12, color: '#e5484d' },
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
      task: { goal: '找出周期与 b 的关系', done_when: { records_at_least: 3 }, summary: '周期 T = 2π / |b|：b 越大，波越密、周期越短；振幅等于 |a|。' },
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
