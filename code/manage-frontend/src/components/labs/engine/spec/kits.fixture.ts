import type { LabSpec } from './types'

/** 串联电路：电池、电阻、灯泡、开关、电表、电流流动（电路套件） */
export const circuitSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'series-circuit', name: '串联电路与欧姆定律', subject: 'physics', grade: '初三' },
  suggested_kps: ['串联电路', '欧姆定律', '电功率'],
  lessons: [{
    id: 'l1', title: '串联电路里的电流与电压',
    explain: '电阻和灯泡串联：电流处处相等 I = U / (R + R灯)；各部分电压之和等于电源电压；灯泡的亮度取决于它的实际功率 P = I²R灯。',
    steps: ['合上开关，观察灯泡发光和电流的流动', '改变电源电压和电阻，看电流表的读数', '记录几组数据，验证两部分电压之和等于电源电压'],
    task: { goal: '验证串联电路中电压的分配关系', done_when: { records_at_least: 3 }, summary: '串联电路中电流处处相等，电阻 R 两端电压与灯泡两端电压之和等于电源电压 U；电阻越大，分到的电压越多，灯泡越暗。' },
    params: [
      { key: 'sw', label: '开关', type: 'switch', default: 1 },
      { key: 'U', label: '电源电压', unit: 'V', min: 3, max: 12, step: 1, default: 6 },
      { key: 'R', label: '定值电阻', unit: 'Ω', min: 2, max: 40, step: 2, default: 10 },
    ],
    state: {},
    equations: [],
    derived: [
      { name: 'I', expr: 'sw * U / (R + 10)' },
      { name: 'UR', expr: 'I * R' },
      { name: 'UL', expr: 'I * 10' },
      { name: 'P', expr: 'I * I * 10' },
    ],
    scene: [
      { part: 'polyline', points: [[-3, 0.6, 0], [-3, 1.6, 0], [-1.6, 1.6, 0]], width: 0.04 },
      { part: 'resistor', pos: [-1, 1.6, 0], length: 1.1 },
      { part: 'polyline', points: [[-0.45, 1.6, 0], [3, 1.6, 0], [3, 0.35, 0]], width: 0.04 },
      { part: 'bulb', pos: [3, 0, 0], radius: 0.32, brightness: 'P / 6' },
      { part: 'polyline', points: [[3, -0.35, 0], [3, -1.6, 0], [0.35, -1.6, 0]], width: 0.04 },
      { part: 'battery', pos: [0, -1.6, 0] },
      { part: 'polyline', points: [[-0.35, -1.6, 0], [-3, -1.6, 0], [-3, -0.6, 0]], width: 0.04 },
      { part: 'switch', from: [-3, -0.6, 0], to: [-3, 0.6, 0], closed: 'sw' },
      { part: 'flow', points: [[-0.35, -1.6, 0], [-3, -1.6, 0], [-3, 1.6, 0], [3, 1.6, 0], [3, -1.6, 0], [0.35, -1.6, 0]], speed: '2.2 * I', color: '#2f9e44' },
      { part: 'meter', pos: [-0.6, 0, 0], value: 'I', min: 0, max: 1.2, label: 'A', radius: 0.5 },
      { part: 'meter', pos: [1.5, 0, 0], value: 'UL', min: 0, max: 12, label: 'V', radius: 0.5 },
      { part: 'label', pos: [-1, 2.05, 0], text: '电阻 R' },
      { part: 'label', pos: [3, 0.85, 0], text: '灯泡' },
      { part: 'label', pos: [-0.6, -0.78, 0], text: '电流表' },
      { part: 'label', pos: [1.5, -0.78, 0], text: '灯泡电压表' },
    ],
    camera: { position: [0, 0, 10], target: [0, 0, 0] },
    readouts: [
      { label: '电流 I', expr: 'I', unit: 'A', digits: 3 },
      { label: 'R 两端电压', expr: 'UR', unit: 'V', digits: 2 },
      { label: '灯泡两端电压', expr: 'UL', unit: 'V', digits: 2 },
      { label: '两部分电压之和', expr: 'UR + UL', unit: 'V', digits: 2 },
      { label: '灯泡功率', expr: 'P', unit: 'W', digits: 2 },
    ],
  }],
}

/** 酸碱中和滴定：滴定管、锥形瓶、指示剂变色、滴定曲线（化学仪器套件，纯参数驱动） */
/** 强酸强碱滴定的 pH：v 是滴入体积（mL）的表达式；20 mL 0.1 mol/L 盐酸 + 0.1 mol/L NaOH，终点 20 mL */
const phOf = (v: string) => `if(20 - ${v}, -ln(max((20 - ${v}) * 0.1 / (20 + ${v}), 1e-14)) / 2.302585, if(${v} - 20, 14 + ln(max((${v} - 20) * 0.1 / (20 + ${v}), 1e-14)) / 2.302585, 7))`
export const titrationSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'acid-base-titration', name: '酸碱中和滴定', subject: 'chemistry', grade: '高二' },
  suggested_kps: ['酸碱中和滴定', 'pH 的计算', '指示剂变色'],
  lessons: [{
    id: 'l1', title: '用 NaOH 滴定 20 mL 盐酸',
    explain: '锥形瓶里是 20 mL 0.1 mol/L 的盐酸（滴入酚酞），滴定管里是 0.1 mol/L 的 NaOH。接近终点（滴入 20 mL）时 pH 会突然跃升，酚酞由无色变成粉红。',
    steps: ['拖动滴入体积，观察锥形瓶里溶液的颜色', '注意 19～21 mL 之间 pH 变化最快', '记录几个点，画出你自己的滴定曲线'],
    task: { goal: '找到滴定终点，说出此时的 pH', done_when: { records_at_least: 3 }, summary: '强酸强碱互相滴定，终点（滴入 20 mL）时恰好完全反应，pH = 7；终点附近 pH 突变，所以可以用指示剂指示终点。' },
    params: [{ key: 'V', label: '滴入 NaOH 体积', unit: 'mL', min: 0, max: 30, step: 0.5, default: 0 }],
    state: {},
    equations: [],
    derived: [{ name: 'pH', expr: phOf('V') }],
    scene: [
      { part: 'plane', y: -0.02, size: [9, 6], color: '#e3e8ef' },
      { part: 'stand', pos: [-1.9, 0, 0], height: 4.4 },
      { part: 'vessel', kind: 'burette', pos: [0, 1.55, 0], level: '1 - V / 30', liquid: '#bcd9ff' },
      { part: 'vessel', kind: 'flask', pos: [0, 0, 0], level: '0.32 + 0.0045 * V', liquid: '#e9f2fb', liquidBy: { expr: 'pH', from: '#eef6fc', to: '#ff5d9e', min: 7.6, max: 9.6 } },
      { part: 'label', pos: [0.8, 2.7, 0], text: 'NaOH 溶液' },
      { part: 'label', pos: [0, -0.25, 0], text: '盐酸 + 酚酞' },
      {
        part: 'group', pos: [2.2, 0.4, 0],
        children: [
          { part: 'line', from: [0, 0, 0], to: [30, 0, 0], color: '#6b7686', width: 0.2 },
          { part: 'line', from: [0, 0, 0], to: [0, 14, 0], color: '#6b7686', width: 0.2 },
          { part: 'line', from: [20, 0, 0], to: [20, 14, 0], color: '#f08c00', dashed: true },
          { part: 'curve', fn: phOf('x'), from: 0, to: 30, color: '#4f7cff' },
          { part: 'ball', pos: ['V', 'pH', 0], radius: 0.9, color: '#e5484d' },
        ],
        scale: 0.13,
      },
      { part: 'label', pos: [4.2, 0.1, 0], text: '滴入体积 V / mL' },
      { part: 'label', pos: [2.0, 2.4, 0], text: 'pH' },
      { part: 'label', pos: [4.8, 2.1, 0], text: '终点 20 mL' },
    ],
    camera: { position: [0.8, 2.3, 9.5], target: [0.8, 1.9, 0] },
    readouts: [
      { label: '滴入体积 V', expr: 'V', unit: 'mL', digits: 1 },
      { label: '溶液 pH', expr: 'pH', digits: 2 },
      { label: '离终点还差', expr: '20 - V', unit: 'mL', digits: 1 },
    ],
  }],
}

/** 加热水：酒精灯、烧杯、气泡、温度计、铁架台；温度随时间变化，沸腾时保持 100 ℃ */
export const heatingSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'heating-water', name: '加热水与沸腾', subject: 'chemistry', grade: '初三' },
  suggested_kps: ['物质的三态变化', '沸腾', '热量与温度'],
  lessons: [{
    id: 'l1', title: '水的升温与沸腾',
    explain: '用酒精灯给烧杯里的水加热，温度不断升高；达到沸点（约 100 ℃）后开始沸腾，继续加热但温度不再升高，吸收的热量用来使水汽化。',
    steps: ['点燃酒精灯，观察温度计的读数', '调大或调小火焰，比较升温快慢', '记录升温过程，找出沸腾时的温度'],
    task: { goal: '找出水沸腾时的温度，并说明沸腾时温度为什么不再变化', done_when: { records_at_least: 4 }, summary: '水在标准大气压下沸点约 100 ℃；沸腾时继续吸热，但温度保持不变，热量用于使水变成水蒸气。' },
    params: [{ key: 'fl', label: '火焰大小', min: 0.2, max: 1, step: 0.1, default: 0.6 }],
    state: { T: 20 },
    equations: [{ d: 'T', expr: 'if(100 - T, 9 * fl - 0.02 * (T - 20), 0)' }],
    derived: [{ name: 'boil', expr: 'step(T - 99)' }],
    scene: [
      { part: 'plane', y: -0.02, size: [8, 5], color: '#e3e8ef' },
      { part: 'stand', pos: [-1.5, 0, 0], height: 3.4 },
      { part: 'lamp', pos: [0, 0, 0], flame: 'fl' },
      { part: 'vessel', kind: 'beaker', pos: [0, 1.15, 0], level: 0.6, liquid: '#74c0fc', liquidBy: { expr: 'T', from: '#a5d8ff', to: '#4dabf7', min: 20, max: 100 } },
      { part: 'bubbles', pos: [0, 1.2, 0], radius: 0.5, height: 0.6, rate: 'boil' },
      { part: 'meter', pos: [2, 1.4, 0], value: 'T', min: 20, max: 100, label: '℃', radius: 0.6 },
      { part: 'label', pos: [2, 0.62, 0], text: '温度计' },
      { part: 'label', pos: [0, -0.3, 0], text: '酒精灯' },
    ],
    camera: { position: [0.4, 1.6, 7.5], target: [0.4, 1.3, 0] },
    readouts: [
      { label: '水温 T', expr: 'T', unit: '℃', digits: 1 },
      { label: '状态', expr: 'boil', digits: 0 },
    ],
    charts: [{ title: 'T-t（升温曲线）', x: 't', y: 'T', yLabel: 'T/℃', window: 60 }],
  }],
}
