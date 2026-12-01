import { describe, expect, it } from 'vitest'
import { jpgName, needsReencode } from './compressImage'

const MB = 1024 * 1024

describe('needsReencode 是否需要重新编码', () => {
  it('尺寸不超且不大的 jpg 原样上传，避免二次压缩变糊', () => {
    expect(needsReencode({ type: 'image/jpeg', size: 1 * MB }, 1600, 1200, 2000)).toBe(false)
  })
  it('png / webp / heic 要转成 jpg', () => {
    expect(needsReencode({ type: 'image/png', size: 100 * 1024 }, 800, 600, 2000)).toBe(true)
    expect(needsReencode({ type: 'image/webp', size: 100 * 1024 }, 800, 600, 2000)).toBe(true)
    expect(needsReencode({ type: 'image/heic', size: 100 * 1024 }, 800, 600, 2000)).toBe(true)
  })
  it('长边超过上限要缩小', () => {
    expect(needsReencode({ type: 'image/jpeg', size: 1 * MB }, 4000, 3000, 2000)).toBe(true)
    expect(needsReencode({ type: 'image/jpeg', size: 1 * MB }, 2000, 2000, 2000)).toBe(false)
  })
  it('jpg 文件超过 1.5MB 要重新压', () => {
    expect(needsReencode({ type: 'image/jpeg', size: 1.5 * MB }, 1800, 1200, 2000)).toBe(false)
    expect(needsReencode({ type: 'image/jpeg', size: 1.5 * MB + 1 }, 1800, 1200, 2000)).toBe(true)
  })
})

describe('jpgName 改扩展名', () => {
  it('替换扩展名为 .jpg，没有扩展名就追加', () => {
    expect(jpgName('IMG_001.PNG')).toBe('IMG_001.jpg')
    expect(jpgName('a.b.heic')).toBe('a.b.jpg')
    expect(jpgName('photo')).toBe('photo.jpg')
    expect(jpgName('')).toBe('image.jpg')
  })
})
