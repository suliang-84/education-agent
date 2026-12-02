/**
 * 试卷批改模块的约定检查（自动化，改动时也不会悄悄违反）：
 * 1. 样式里不写死色值，一律用系统令牌（深浅主题才能都对）
 * 2. 不用内联 <svg>、不用 <img src="*.svg">（项目约定：所有图标走 <SvgIcon>）
 * 3. 用到的图标名都有对应的 src/icons/*.svg（写错名字运行时只会显示空白，没有报错）
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { PAGE_STATUS, PAPER_STATUS, RESULT_META } from './constants'

const SRC = resolve(__dirname, '../..')
/** 模板里用 :name="变量" 绑定、正则扫不到的图标名（新增这类绑定时要补在这里） */
const EXTRA_ICONS = ['detail', 'edit', 'play', 'reset_default', 'delete']
const DIRS = ['views/exam-grading', 'components/exam-grading']

function vueFiles(): { file: string; text: string }[] {
  return DIRS.flatMap((d) =>
    readdirSync(join(SRC, d)).filter((f) => f.endsWith('.vue')).map((f) => ({ file: `${d}/${f}`, text: readFileSync(join(SRC, d, f), 'utf-8') })))
}
const styleOf = (text: string) => [...text.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map((m) => m[1]).join('\n')
const templateOf = (text: string) => text.match(/<template>([\s\S]*)<\/template>\s*<script/)?.[1] ?? ''

describe('试卷批改模块的前端约定', () => {
  it('找到了页面和组件文件（防止路径写错导致检查形同虚设）', () => {
    expect(vueFiles().length).toBeGreaterThanOrEqual(9)
  })

  it('样式里没有写死的十六进制色值（上传页缩略图上叠在照片上的白字除外）', () => {
    const bad: string[] = []
    for (const { file, text } of vueFiles()) {
      if (file.endsWith('ExamUploadView.vue')) continue      // 缩略图序号 / 删除钮是叠在照片上的半透明黑底白字，照片底色不定，有意写死
      for (const m of styleOf(text).matchAll(/#[0-9a-fA-F]{3,8}\b/g)) bad.push(`${file}: ${m[0]}`)
    }
    expect(bad).toEqual([])
  })

  it('上传页写死的色值只出现在 .thumb__no / .thumb__del 这两条叠在照片上的规则里', () => {
    const css = styleOf(readFileSync(join(SRC, 'views/exam-grading/ExamUploadView.vue'), 'utf-8'))
    const rules = css.split('}').filter((r) => /#[0-9a-fA-F]{3,8}\b/.test(r))
    expect(rules.every((r) => /\.thumb__(no|del)\b/.test(r))).toBe(true)
  })

  it('没有内联 <svg>，也没有 <img src="*.svg">', () => {
    const bad = vueFiles().filter(({ text }) => /<svg[\s>]/.test(templateOf(text)) || /<img[^>]*\.svg/.test(templateOf(text))).map((f) => f.file)
    expect(bad).toEqual([])
  })

  it('用到的图标都存在于 src/icons', () => {
    const names = new Set<string>()
    for (const { text } of vueFiles()) {
      for (const m of text.matchAll(/<SvgIcon[^>]*\sname="([\w-]+)"/g)) names.add(m[1])        // <SvgIcon name="xxx">
      for (const m of text.matchAll(/<WbTitle[^>]*\sicon="([\w-]+)"/g)) names.add(m[1])        // <WbTitle icon="xxx">
    }
    for (const m of Object.values(RESULT_META)) names.add(m.icon)                              // 判定标签 / 答题卡的图标
    for (const m of Object.values(PAPER_STATUS)) if (m.icon) names.add(m.icon)                // 试卷状态图标
    for (const m of Object.values(PAGE_STATUS)) if (m.icon) names.add(m.icon)                 // 每页识别状态图标
    for (const n of EXTRA_ICONS) names.add(n)                                                  // 页面里用变量绑定的图标名
    expect(names.size).toBeGreaterThan(5)
    const missing = [...names].filter((n) => !existsSync(join(SRC, 'icons', `${n}.svg`)))
    expect(missing).toEqual([])
  })

  it('状态和判定的颜色都是系统令牌（var(--xxx)）', () => {
    for (const v of [...Object.values(PAPER_STATUS), ...Object.values(PAGE_STATUS), ...Object.values(RESULT_META)]) expect(v.color).toMatch(/^var\(--[\w-]+\)$/)
  })
})
