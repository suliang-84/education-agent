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
    quests: [
      { ask: '合上开关，让电流表的读数约为 0.3 A。', check: 'min(sw - 0.5, 0.01 - abs(I - 0.3))', measure: { label: '电流', expr: 'I', unit: ' A', target: 0.3, digits: 2 }, summary: '电流 I = U ÷ (R + R灯)：电压不变时，总电阻越大电流越小。' },
      { ask: '让灯泡两端的电压恰好是 3 V。', check: 'min(sw - 0.5, 0.05 - abs(UL - 3))', measure: { label: '灯泡两端电压', expr: 'UL', unit: ' V', target: 3, digits: 2 }, summary: '串联电路中电压按电阻大小分配：灯泡分到的电压 = 电源电压 × R灯 ÷ (R + R灯)。' },
      { ask: '电源电压调到 12 V，再把电阻调到最小，让灯泡最亮。', check: 'min(sw - 0.5, U - 11.5, 2.5 - R)', measure: { label: '灯泡功率', expr: 'P', unit: ' W', digits: 2 }, summary: '灯泡的功率 P = I²R灯：电压越大、串联电阻越小，电流越大，灯泡越亮。' },
    ],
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
      { part: 'switch', from: [-3, -0.6, 0], to: [-3, 0.6, 0], closed: 'sw', tap: { param: 'sw' } },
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
const phOf = (v: string) => {
  const d = `((20 - ${v}) * 0.1 / (20 + ${v}))`            // 过量的 H⁺（负值表示过量 OH⁻）的浓度 mol/L
  return `-ln((${d} + sqrt(${d}^2 + 4e-14)) / 2) / 2.302585`   // [H⁺]² − d·[H⁺] − Kw = 0（Kw = 1e-14），终点处恰好 pH = 7
}
export const titrationSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'acid-base-titration', name: '酸碱中和滴定', subject: 'chemistry', grade: '高二' },
  suggested_kps: ['酸碱中和滴定', 'pH 的计算', '指示剂变色'],
  lessons: [{
    id: 'l1', title: '用 NaOH 滴定 20 mL 盐酸',
    explain: '锥形瓶里是 20 mL 0.1 mol/L 的盐酸（滴入酚酞），滴定管里是 0.1 mol/L 的 NaOH。接近终点（滴入 20 mL）时 pH 会突然跃升，酚酞由无色变成粉红。',
    steps: ['拖动滴入体积，观察锥形瓶里溶液的颜色', '注意 19～21 mL 之间 pH 变化最快', '记录几个点，画出你自己的滴定曲线'],
    quests: [
      { ask: '滴入 10 mL NaOH，记录此时的 pH。', check: '0.25 - abs(V - 10)', measure: { label: '滴入体积 V', expr: 'V', unit: ' mL', target: 10, digits: 1 }, summary: '滴入 10 mL 时盐酸还剩一半，溶液仍呈强酸性，pH ≈ 1.5。' , hint: '滴入 10 mL NaOH 只中和了一半的盐酸，剩下的 H⁺ 浓度 = (20 − 10) × 0.1 ÷ 30 mol/L，溶液仍是强酸性，pH = −lg[H⁺]。先把滴入体积调准，再读 pH。', level: 'basic', setup: { set: { V: 3 }, note: '器材已备好：锥形瓶里是 20 mL 盐酸（无色，已滴酚酞），滴定管已放出 3 mL。点击或按住滴定管继续放液，也可以拖动「滴入体积」滑块。' } },
      { ask: '继续滴定，找到恰好完全中和的点（pH = 7）并记录。', check: '0.25 - abs(V - 20)', measure: { label: '溶液 pH', expr: 'pH', target: 7, digits: 2 }, summary: '恰好完全反应（滴入 20 mL）时，强酸强碱滴定的 pH = 7。' , hint: '恰好完全中和时 n(H⁺) = n(OH⁻)：20 mL × 0.1 mol/L = V × 0.1 mol/L，由此得到需要的 NaOH 体积。强酸强碱完全反应后只剩水和 NaCl，所以 pH = 7。', level: 'advanced', setup: { set: { V: 15 }, note: '器材已备好：已经滴入 15 mL，接近终点。想一想：恰好完全中和时 pH 是多少，对应滴入多少毫升？' } },
      { ask: '找到指示剂刚刚变红（pH 超过 8.2）时，滴入的最少体积。', check: 'min(pH - 8.2, 20.6 - V)', measure: { label: '溶液 pH', expr: 'pH', digits: 2 }, summary: '终点附近 pH 突变，多滴半毫升就从 7 跳到 11 以上，酚酞立刻由无色变红。' , hint: '酚酞在 pH 超过 8.2 时才变红。终点前 pH 小于 7，必须多滴一点点 NaOH 使 OH⁻ 过量，pH 才会跃升过 8.2。终点附近 pH 变化极快，多滴半毫升就够了，要一滴一滴地加。', level: 'challenge', setup: { set: { V: 12 }, note: '器材已备好：已经滴入 12 mL。越接近终点要放得越慢，找到酚酞刚刚变红的那一刻。' } },
    ],
    intro: {
      purpose: '用已知浓度的氢氧化钠溶液测定盐酸的浓度：找到恰好完全中和的滴定终点，并理解终点附近 pH 为什么会突然跃升、指示剂为什么会突然变色。',
      principle: 'H⁺ + OH⁻ = H₂O，恰好完全反应时 n(H⁺) = n(OH⁻)，即 c(酸)·V(酸) = c(碱)·V(碱)。20 mL 0.1 mol/L 盐酸需要 0.1 mol/L NaOH 20 mL，此时 pH = 7。酚酞在 pH 8.2 以下无色，8.2～10 由粉红变红。',
      materials: ['滴定管（装 NaOH 溶液）', '锥形瓶（盐酸 + 酚酞）', '铁架台', 'pH 曲线坐标图'],
    },
    demo: [
      { say: '这是酸碱中和滴定。锥形瓶里是 20 毫升 0.1 摩尔每升的盐酸，滴了酚酞，溶液是无色的；滴定管里是同样浓度的氢氧化钠。', set: { V: 0 } },
      { say: '打开滴定管放出氢氧化钠，滴入 10 毫升。盐酸只被中和了一半，溶液仍然是酸性，pH 大约是 1.5，酚酞还是无色。', set: { V: 10 }, wait: 1.5 },
      { say: '继续滴到 19.5 毫升，接近终点。pH 开始快速上升，但酚酞依然无色。看右边的曲线，这里已经很陡了。', set: { V: 19.5 }, wait: 1.5 },
      { say: '滴到 20 毫升，氢氧化钠和盐酸恰好完全反应，pH 等于 7，这就是滴定终点。酚酞在 pH 小于 8.2 时无色，所以此刻颜色还没变。', set: { V: 20 }, wait: 1.5 },
      { say: '再多滴半毫升，pH 一下子跳到 11 左右，酚酞立刻变成红色。终点附近一滴溶液就能让 pH 变化很大，所以滴定时要一滴一滴地加。', set: { V: 20.5 }, wait: 1.5 },
      { say: '继续滴到 30 毫升，氢氧化钠过量，溶液碱性越来越强，颜色变深，pH 趋近 13。现在点开始做题，亲手完成滴定。', set: { V: 30 }, wait: 1.5 },
    ],
    params: [{ key: 'V', label: '滴入 NaOH 体积', unit: 'mL', min: 0, max: 30, step: 0.5, default: 0 }],
    state: {},
    equations: [],
    derived: [{ name: 'pH', expr: phOf('V') }],
    scene: [
      { part: 'plane', y: -0.02, size: [9, 6], color: '#e3e8ef' },
      { part: 'stand', pos: [-1.9, 0, 0], height: 4.4 },
      { part: 'vessel', kind: 'burette', pos: [0, 1.55, 0], level: '1 - V / 30', liquid: 'water', tap: { param: 'V', step: 0.5 } },   // 点一下放 0.5 mL，按住不放持续放液
      { part: 'stream', from: [0, 1.55, 0], to: [0, '(0.32 + 0.0045 * V) * 1.3 * 0.92', 0], liquid: 'water', of: 'V' },
      { part: 'vessel', kind: 'flask', pos: [0, 0, 0], level: '0.32 + 0.0045 * V', liquid: 'water', liquidBy: { expr: 'pH', indicator: 'phenolphthalein' } },
      { part: 'label', pos: [0.8, 2.7, 0], text: 'NaOH 溶液（点击或按住滴定管放液）' },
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
    explain: '用酒精灯给烧杯里的水加热，温度不断升高；达到沸点（约 100 ℃）后开始沸腾，继续加热但温度不再升高，吸收的热量用来使水汽化。（为了便于观察，实验里的加热时间做了加快。）',
    steps: ['点燃酒精灯，观察温度计的读数', '调大或调小火焰，比较升温快慢', '记录升温过程，找出沸腾时的温度'],
    quests: [
      { ask: '把火焰调到最大，记录刚开始加热时的水温。', check: 'min(fl - 0.95, 30 - T)', measure: { label: '水温 T', expr: 'T', unit: ' ℃', digits: 1 }, summary: '刚开始加热时水温是室温（约 20 ℃），火焰越大升温越快。' },
      { ask: '等水沸腾（温度到达 100 ℃ 后不再升高），记录这时的温度。', check: 'T - 99.5', measure: { label: '水温 T', expr: 'T', unit: ' ℃', target: 100, digits: 1 }, summary: '水在标准大气压下沸点约 100 ℃，沸腾时温度保持不变。' },
      { ask: '水沸腾后，把火焰调到最小继续加热，记录：水温还是 100 ℃ 吗？', check: 'min(T - 99.5, 0.25 - fl)', measure: { label: '水温 T', expr: 'T', unit: ' ℃', target: 100, digits: 1 }, summary: '沸腾时吸收的热量用来使水汽化，而不是升温，所以火焰变小水温仍是 100 ℃（只是汽化变慢）。' },
    ],
    params: [{ key: 'fl', label: '火焰大小', min: 0.2, max: 1, step: 0.1, default: 0.6 }],
    state: { T: 20 },
    equations: [{ d: 'T', expr: 'if(100 - T, 9 * fl - 0.02 * (T - 20), 0)' }],
    derived: [{ name: 'boil', expr: 'step(T - 99)' }],
    scene: [
      { part: 'plane', y: -0.02, size: [8, 5], color: '#e3e8ef' },
      { part: 'stand', pos: [-1.5, 0, 0], height: 3.4 },
      { part: 'lamp', pos: [0, 0, 0], flame: 'fl' },
      { part: 'vessel', kind: 'beaker', pos: [0, 1.15, 0], level: 0.6, liquid: 'water' },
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

/** 硫酸铜与氢氧化钠：CuSO₄ + 2NaOH = Cu(OH)₂↓ + Na₂SO₄。拖动滴管到烧杯上方，点击或按住滴加，看蓝色溶液变浅、出现蓝色絮状沉淀 */
export const precipitationSpec: LabSpec = {
  schema_version: '1.0',
  meta: { code: 'cuso4-naoh', name: '硫酸铜与氢氧化钠的反应', subject: 'chemistry', grade: '初三' },
  suggested_kps: ['复分解反应', '沉淀', '化学方程式', '物质的量'],
  lessons: [{
    id: 'l1', title: '蓝色絮状沉淀是怎么出现的',
    explain: '烧杯里是 10 mL 0.1 mol/L 的硫酸铜溶液（蓝色，含 1 mmol Cu²⁺），滴管里是 0.2 mol/L 的 NaOH。反应：CuSO₄ + 2NaOH = Cu(OH)₂↓ + Na₂SO₄。1 mmol Cu²⁺ 需要 2 mmol OH⁻，即滴入 10 mL NaOH 时恰好完全反应：蓝色的 Cu²⁺ 全部变成蓝色絮状沉淀，上层清液变为无色。',
    steps: ['把滴管拖到烧杯正上方', '点击滴管滴加一次，按住不放持续滴加', '观察溶液颜色、沉淀量和下方读数的变化'],
    quests: [
      { ask: '往烧杯里滴入 5 mL NaOH 溶液，观察现象并记录。', check: '0.3 - abs(V - 5)', measure: { label: '滴入 NaOH', expr: 'V', unit: ' mL', target: 5, digits: 1 }, summary: '5 mL 0.2 mol/L NaOH 含 1 mmol OH⁻，只能使一半的 Cu²⁺ 沉淀：蓝色变浅，出现少量蓝色絮状沉淀。' },
      { ask: '继续滴加，到恰好完全反应（上层清液变无色，沉淀量最多）时记录。', check: '0.25 - abs(V - 10)', measure: { label: '滴入 NaOH', expr: 'V', unit: ' mL', target: 10, digits: 1 }, summary: 'CuSO₄ + 2NaOH = Cu(OH)₂↓ + Na₂SO₄：1 mmol Cu²⁺ 需要 2 mmol OH⁻，即 10 mL NaOH；此时 Cu²⁺ 全部沉淀，溶液不再是蓝色。' },
      { ask: '再多滴几毫升（滴入超过 14 mL），观察沉淀还会增加吗？记录沉淀质量。', check: 'V - 13.9', measure: { label: '沉淀质量', expr: 'm', unit: ' mg', digits: 1 }, summary: 'Cu²⁺ 已经全部沉淀，NaOH 过量，沉淀质量不再增加（约 97.6 mg），多出来的 OH⁻ 留在溶液里。' },
    ],
    params: [
      { key: 'dx', label: '滴管位置', min: -2.4, max: 0, step: 0.05, default: -2.2 },
      { key: 'V', label: '滴入 NaOH 体积', unit: 'mL', min: 0, max: 15, step: 0.5, default: 0 },
    ],
    state: {},
    equations: [],
    // ext：反应进行的程度（Cu²⁺ 被沉淀的比例）；m：Cu(OH)₂ 的质量（1 mmol × 97.56 g/mol = 97.56 mg）
    derived: [{ name: 'ext', expr: 'min(V / 10, 1)' }, { name: 'm', expr: '97.56 * ext' }, { name: 'cu', expr: '100 * (1 - ext)' }],
    scene: [
      { part: 'plane', y: -0.02, size: [9, 5], color: '#e3e8ef' },
      { part: 'vessel', kind: 'beaker', pos: [0, 0, 0], level: '0.3 + 0.012 * V', liquid: 'cuso4', liquidBy: { expr: 'ext', stops: [[0, '#1b7fe8'], [1, '#e6f3f8']] }, turbid: { expr: '3 * ext * (1 - ext)', color: '#6fb3ee' }, sediment: { color: '#3b8fe0', amount: 'ext' } },
      { part: 'dropper', pos: ['dx', 1.9, 0], liquid: 'water', drag: { param: 'dx', axis: 'x' }, tap: { param: 'V', step: 0.5, when: 'step(0.4 - abs(dx))' } },
      { part: 'stream', from: ['dx', 1.9, 0], to: ['dx', '(0.3 + 0.012 * V) * 0.92', 0], liquid: 'water', of: 'V', flow: 'step(0.4 - abs(dx))' },
      { part: 'label', pos: [0, -0.3, 0], text: 'CuSO₄ 溶液' },
      { part: 'label', pos: ['dx', 3.5, 0], text: 'NaOH 滴管（拖到烧杯上方，点击 / 按住滴加）' },
    ],
    camera: { position: [0, 1.7, 6.5], target: [0, 1.4, 0] },
    readouts: [
      { label: '滴入 NaOH', expr: 'V', unit: 'mL', digits: 1 },
      { label: '剩余 Cu²⁺', expr: 'cu', unit: '%', digits: 0 },
      { label: '沉淀 Cu(OH)₂', expr: 'm', unit: 'mg', digits: 1 },
    ],
  }],
}
