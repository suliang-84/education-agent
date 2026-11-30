import type { LabSpec } from './types'

/** 分子热运动：粒子（速率随温度）+ 温度渐变色 */
export const gasSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'molecular-motion', name: '分子热运动与温度', subject: 'physics', grade: '初三' },
  suggested_kps: ['分子热运动', '温度与分子动能', '扩散现象'],
  lessons: [{
    id: 'l1', title: '温度越高，分子运动越剧烈',
    explain: '物体里的大量分子都在不停地做无规则运动。温度越高，分子运动得越快（平均速率与 √T 成正比）。盒子里的小球代表气体分子，碰到壁会反弹。',
    steps: ['拖动温度，观察小球运动快慢和颜色的变化', '比较低温和高温时的平均速率读数', '记录几组数据，找出速率与温度的关系'],
    task: { goal: '找出分子平均速率与温度的关系', done_when: { records_at_least: 3 }, summary: '温度越高，分子热运动越剧烈，平均速率越大；速率与热力学温度的平方根成正比。' },
    params: [{ key: 'T', label: '热力学温度', unit: 'K', min: 100, max: 600, step: 25, default: 300 }],
    state: {},
    derived: [{ name: 'vm', expr: 'sqrt(T) * 0.12' }],
    equations: [],
    scene: [{ part: 'particles', pos: [0, 1.5, 0], size: [5, 3, 2], count: 70, speed: 'vm', radius: 0.07, colorBy: { expr: 'T', from: '#4dabf7', to: '#ff6b6b', min: 100, max: 600 } }],
    camera: { position: [0, 1.6, 8.5], target: [0, 1.5, 0] },
    readouts: [
      { label: '热力学温度', expr: 'T', unit: 'K', digits: 0 },
      { label: '平均速率（示意）', expr: 'vm', unit: 'm/s', digits: 2 },
      { label: '摄氏温度', expr: 'T - 273', unit: '℃', digits: 0 },
    ],
  }],
}

/** 点电荷的电场：矢量场 + 开关（有无第二个电荷） */
export const efieldSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'electric-field', name: '点电荷的电场', subject: 'physics', grade: '高二' },
  suggested_kps: ['电场强度', '电场线', '等量异种电荷'],
  lessons: [{
    id: 'l1', title: '正电荷与偶极子的电场',
    explain: '箭头表示各处电场强度的方向（箭头越长，场强越大）。单个正电荷的电场向四周发散；加上一个等量的负电荷（偶极子）后，电场线从正电荷出发、汇聚到负电荷。',
    steps: ['先只看一个正电荷：箭头指向哪里？越靠近电荷场强怎样？', '打开「负电荷」开关，观察两电荷之间的场', '加大电荷量，观察箭头的变化'],
    task: { goal: '说出两个等量异种电荷之间电场的方向', done_when: { records_at_least: 2 }, summary: '电场线从正电荷出发指向负电荷；越靠近电荷场强越大；两个等量异种电荷连线中点处，电场方向由正电荷指向负电荷。' },
    params: [
      { key: 'dip', label: '放一个负电荷', type: 'switch', default: 0 },
      { key: 'q', label: '电荷量', min: 0.5, max: 3, step: 0.5, default: 1.5 },
    ],
    state: {},
    equations: [],
    scene: [
      {
        part: 'vectorfield', pos: [0, 0, 0], size: [8, 5], nx: 12, ny: 8, gain: 2.4, color: '#4f7cff',
        fx: 'q * ((px + 1.5) / ((px + 1.5) ^ 2 + py ^ 2 + 0.18) ^ 1.5 - dip * (px - 1.5) / ((px - 1.5) ^ 2 + py ^ 2 + 0.18) ^ 1.5)',
        fy: 'q * (py / ((px + 1.5) ^ 2 + py ^ 2 + 0.18) ^ 1.5 - dip * py / ((px - 1.5) ^ 2 + py ^ 2 + 0.18) ^ 1.5)',
      },
      { part: 'ball', pos: [-1.5, 0, 0.1], radius: 0.18, color: '#e5484d' },
      { part: 'label', pos: [-1.5, 0.45, 0], text: '＋ 正电荷' },
      { part: 'ball', pos: [1.5, 0, 0.1], radius: 0.18, color: '#1c7ed6', visible: 'dip' },
      { part: 'label', pos: [1.5, 0.45, 0], text: '－ 负电荷', visible: 'dip' },
    ],
    camera: { position: [0, 0, 9.5], target: [0, 0, 0] },
    readouts: [
      { label: '电荷量', expr: 'q', digits: 1 },
      { label: '负电荷', expr: 'dip', digits: 0 },
    ],
  }],
}

/** 音调与响度：声音（频率、音量）+ 波形曲线；点「声音」按钮才会发声 */
export const soundSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'pitch-and-loudness', name: '音调与响度', subject: 'physics', grade: '初二' },
  suggested_kps: ['声音的特性', '音调与频率', '响度与振幅'],
  lessons: [{
    id: 'l1', title: '频率决定音调，振幅决定响度',
    explain: '声音是物体振动产生的。频率（每秒振动的次数）越高，音调越高；振幅（振动的幅度）越大，响度越大。打开右下角的声音按钮，边听边调节。',
    steps: ['点击舞台下方的「声音」按钮', '拖动频率，听音调怎样变，波形的疏密怎样变', '拖动振幅，听响度怎样变，波形的高矮怎样变'],
    task: { goal: '分清音调与响度各由什么决定', done_when: { records_at_least: 2 }, summary: '音调由频率决定（频率越高音调越高，波形越密）；响度由振幅决定（振幅越大响度越大，波形越高）。' },
    params: [
      { key: 'f', label: '频率', unit: 'Hz', min: 200, max: 1200, step: 50, default: 440 },
      { key: 'A', label: '振幅（响度）', min: 0.1, max: 1, step: 0.1, default: 0.5 },
    ],
    state: {},
    equations: [],
    scene: [
      { part: 'tone', frequency: 'f', volume: 'A' },
      { part: 'grid', plane: 'xy', size: 12, divisions: 12 },
      { part: 'line', from: [-5, 0, 0], to: [5, 0, 0], color: '#8892a0', width: 0.015 },
      { part: 'group', pos: [-5, 0, 0], scale: 1, children: [{ part: 'curve', fn: '2.2 * A * sin(2 * PI * f * x / 1000)', from: 0, to: 10, color: '#4f7cff' }] },
      { part: 'label', pos: [0, 2.6, 0], text: '声音的波形（横轴：10 毫秒）' },
    ],
    camera: { position: [0, 0, 11], target: [0, 0, 0] },
    readouts: [
      { label: '频率', expr: 'f', unit: 'Hz', digits: 0 },
      { label: '周期', expr: '1000 / f', unit: 'ms', digits: 2 },
      { label: '振幅', expr: 'A', digits: 1 },
    ],
  }],
}
