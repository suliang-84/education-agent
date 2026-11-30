/** 声音：规格里的 tone 部件登记到这里，由学生点「声音」按钮后才真正发声（浏览器要求用户操作才能播放）。
 *  安全上限：频率 50～5000 Hz，总音量 ≤ 0.2；不加载任何外部资源，用浏览器自带的 Web Audio 振荡器。 */
export interface ToneEntry { freq: () => number; vol: () => number; wave: OscillatorType }
export const TONES = new WeakMap<object, ToneEntry[]>()

export class SoundBus {
  private ctx?: AudioContext
  private nodes: { osc: OscillatorNode; gain: GainNode; e: ToneEntry }[] = []
  on = false

  start(entries: ToneEntry[]) {
    this.stop()
    if (!entries.length) return
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
    this.ctx = this.ctx ?? new Ctx()
    void this.ctx.resume()
    this.nodes = entries.slice(0, 2).map(e => {
      const osc = this.ctx!.createOscillator(), gain = this.ctx!.createGain()
      osc.type = e.wave; gain.gain.value = 0; osc.connect(gain); gain.connect(this.ctx!.destination); osc.start()
      return { osc, gain, e }
    })
    this.on = true
  }

  /** 每帧跟着仿真状态调整频率和音量 */
  update() {
    if (!this.on || !this.ctx) return
    const now = this.ctx.currentTime
    for (const { osc, gain, e } of this.nodes) {
      const f = e.freq(), v = e.vol()
      osc.frequency.setTargetAtTime(Number.isFinite(f) ? Math.min(5000, Math.max(50, f)) : 440, now, 0.02)
      gain.gain.setTargetAtTime(Number.isFinite(v) ? Math.min(0.2, Math.max(0, v * 0.2)) : 0, now, 0.03)
    }
  }

  stop() {
    for (const { osc, gain } of this.nodes) { try { gain.gain.value = 0; osc.stop(); osc.disconnect(); gain.disconnect() } catch { /* 已停止 */ } }
    this.nodes = []; this.on = false
  }

  dispose() { this.stop(); void this.ctx?.close(); this.ctx = undefined }
}
