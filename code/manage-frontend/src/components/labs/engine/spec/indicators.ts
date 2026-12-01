/** 真实化学数据：指示剂在不同 pH 下的颜色，以及常见溶液的颜色。
 *  变色范围取教材标准值（酚酞 8.2～10.0、甲基橙 3.1～4.4、石蕊 5.0～8.0、溴麝香草酚蓝 6.0～7.6、甲基红 4.4～6.2），
 *  规格里写名字即可，不让 AI 凭感觉编颜色。 */
export type Stops = [number, string][]

export const INDICATORS: Readonly<Record<string, Stops>> = {
  phenolphthalein: [[0, '#eef6f9'], [8.2, '#eef6f9'], [9.1, '#f6bdd8'], [10, '#e0338f'], [14, '#c2185b']],                 // 酚酞：无色 → 粉红 → 红
  methyl_orange: [[0, '#e03131'], [3.1, '#e03131'], [3.75, '#f08a1c'], [4.4, '#f7c928'], [14, '#f7c928']],                   // 甲基橙：红 → 橙 → 黄
  litmus: [[0, '#e03a3e'], [5, '#e03a3e'], [6.5, '#7e57c2'], [8, '#3f6fd6'], [14, '#3f6fd6']],                                // 石蕊：红 → 紫 → 蓝
  bromothymol_blue: [[0, '#f2d024'], [6, '#f2d024'], [6.8, '#4caf50'], [7.6, '#2f6fd0'], [14, '#2f6fd0']],                   // 溴麝香草酚蓝：黄 → 绿 → 蓝
  methyl_red: [[0, '#e03131'], [4.4, '#e03131'], [5.3, '#f08a1c'], [6.2, '#f7d21f'], [14, '#f7d21f']],                       // 甲基红：红 → 橙 → 黄
  universal: [[1, '#e03131'], [3, '#f08c00'], [5, '#f5d90a'], [7, '#43a047'], [9, '#1e6fd0'], [11, '#4527a0'], [13, '#6a1b9a']], // 广泛 pH 试纸 / 万能指示剂
}

/** 常见溶液的颜色（稀溶液的目测色）；`liquid` 可直接写这些名字 */
export const SOLUTIONS: Readonly<Record<string, string>> = {
  water: '#cfe9f5',            // 水 / 无色溶液（盐酸、NaOH、NaCl 等）
  colorless: '#cfe9f5',
  cuso4: '#2f8fe6',            // 硫酸铜：蓝色
  cucl2: '#2fa98c',            // 氯化铜：蓝绿
  kmno4: '#8a1f8f',            // 高锰酸钾：紫红
  k2cr2o7: '#f08a1c',          // 重铬酸钾：橙色
  k2cro4: '#f2d41f',           // 铬酸钾：黄色
  fecl3: '#e3a21d',            // 氯化铁：棕黄
  feso4: '#b8dca0',            // 硫酸亚铁：浅绿
  niso4: '#5cb868',            // 硫酸镍：绿色
  coso4: '#e0708f',            // 硫酸钴：粉红
  iodine: '#9a5a2a',           // 碘水：棕褐
  bromine: '#e8862a',          // 溴水：橙黄
  fescn: '#b3121f',            // 硫氰化铁：血红
  limewater: '#f2f3ee',        // 石灰水变浑浊：乳白
  starch_iodine: '#2a2a6a',    // 淀粉遇碘：蓝黑
  milk: '#f6f4ee',
}

export const isHex = (c: unknown): c is string => typeof c === 'string' && /^#[0-9a-fA-F]{6}$/.test(c)
/** 液体颜色：#rrggbb 或 SOLUTIONS 里的名字；都不是则返回 undefined */
export const solutionColor = (c: unknown): string | undefined => (isHex(c) ? c : typeof c === 'string' && Object.prototype.hasOwnProperty.call(SOLUTIONS, c) ? SOLUTIONS[c] : undefined)
