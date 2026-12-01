/** 语音讲解：浏览器自带的语音合成（免费、无需后台）。不支持语音或关闭语音时，按字数估算时长再继续，演示照常进行 */
export interface Narrator {
  supported: boolean
  speak(text: string, opt: { rate: number; voice: boolean }, done: () => void): void
  cancel(): void
}

export function createNarrator(): Narrator {
  const supported = typeof window !== 'undefined' && !!window.speechSynthesis && typeof SpeechSynthesisUtterance !== 'undefined'
  let token = 0
  let timer = 0
  let current: SpeechSynthesisUtterance | null = null           // 保持引用，避免某些浏览器回收后收不到 onend
  const pickVoice = () => {
    const vs = window.speechSynthesis.getVoices()
    return vs.find(v => v.lang === 'zh-CN' && v.localService) ?? vs.find(v => v.lang === 'zh-CN') ?? vs.find(v => v.lang.startsWith('zh'))
  }
  function cancel() {
    token++
    clearTimeout(timer)
    current = null
    if (supported) window.speechSynthesis.cancel()
  }
  function speak(text: string, opt: { rate: number; voice: boolean }, done: () => void) {
    cancel()
    const my = token
    const finish = () => { if (my === token) { clearTimeout(timer); done() } }
    if (!supported || !opt.voice) { timer = window.setTimeout(finish, Math.max(2200, (text.length * 230) / opt.rate)); return }
    const u = new SpeechSynthesisUtterance(text)
    u.lang = 'zh-CN'; u.rate = opt.rate
    const v = pickVoice(); if (v) u.voice = v
    u.onend = finish; u.onerror = finish
    current = u
    timer = window.setTimeout(finish, (text.length * 420) / opt.rate + 5000)      // 兜底：个别浏览器可能收不到 onend
    window.speechSynthesis.speak(u)
  }
  return { supported, speak, cancel }
}
