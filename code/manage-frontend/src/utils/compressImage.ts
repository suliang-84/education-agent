/**
 * 上传试卷前在浏览器里压缩图片：长边缩到 2000px、统一转 jpg（后端只认 jpg / png / webp，手机的 HEIC 也靠这一步变成 jpg）。
 * 判断逻辑（needsReencode / jpgName）是纯函数可单测；canvas 部分只能在浏览器里跑，靠人工验收。
 */
import { fitSize } from '@/views/exam-grading/examLogic'

const MAX_KEEP_BYTES = 1.5 * 1024 * 1024

/** 是否需要重新编码：已经是尺寸不超、不大的 jpg 就原样上传（避免二次压缩变糊） */
export function needsReencode(file: { type: string; size: number }, w: number, h: number, maxEdge: number): boolean {
  if (file.type !== 'image/jpeg') return true
  return Math.max(w, h) > maxEdge || file.size > MAX_KEEP_BYTES
}

export function jpgName(name: string): string {
  const base = name.replace(/\.[^./\\]+$/, '')
  return `${base || 'image'}.jpg`
}

/** 压缩一张图；读不了（格式不支持、文件损坏）抛带提示的 Error，由调用方告诉学生是哪张图 */
export async function compressImage(file: File, maxEdge = 2000, quality = 0.85): Promise<File> {
  let bitmap: ImageBitmap
  try {
    bitmap = await createImageBitmap(file)
  } catch {
    throw new Error('无法读取这张图片，请换成 JPG 或 PNG')
  }
  try {
    if (!needsReencode(file, bitmap.width, bitmap.height, maxEdge)) return file
    const { w, h } = fitSize(bitmap.width, bitmap.height, maxEdge)
    const canvas = document.createElement('canvas')
    canvas.width = w
    canvas.height = h
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('浏览器不支持图片处理')
    ctx.fillStyle = '#fff'                  // png 透明底转 jpg 会变黑，先铺白
    ctx.fillRect(0, 0, w, h)
    ctx.drawImage(bitmap, 0, 0, w, h)
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality))
    if (!blob) throw new Error('图片压缩失败')
    return new File([blob], jpgName(file.name), { type: 'image/jpeg', lastModified: Date.now() })
  } finally {
    bitmap.close()
  }
}
