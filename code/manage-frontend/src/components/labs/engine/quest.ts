import type { QuestSpec } from './spec/types'
import type { Simulation } from './solver/simulation'

export interface QuestResult { ok: boolean; text: string; summary?: string; /** 答错时的原理提示 */ hint?: string }

/** 判定一道探究题：用当前仿真状态（记录那一刻的参数 / 状态 / 派生量）求 check，> 0 为通过。
 *  没通过时说明差在哪：「你记录的入射角是 40°，目标约 50°，小了 10°」；没写 measure 就只说还不符合。不透露答案之外的东西。 */
export function judgeQuest(q: QuestSpec, sim: Simulation): QuestResult {
  const ok = sim.value(q.check) > 0
  if (ok) return { ok, text: '答对了！', summary: q.summary }
  const m = q.measure
  const hint = q.hint
  if (!m) return { ok, text: '还不符合，再调一调参数试试。', hint }
  const d = m.digits ?? 1, now = sim.value(m.expr), fmt = (v: number) => (Number.isFinite(v) ? v.toFixed(d) : '—') + (m.unit ?? '')
  if (m.target === undefined) return { ok, text: `你记录的${m.label}是 ${fmt(now)}，还不符合要求，再调一调。`, hint }
  const target = sim.value(m.target), diff = now - target
  return { ok, text: `你记录的${m.label}是 ${fmt(now)}，目标约 ${fmt(target)}，${diff > 0 ? '大了' : '小了'} ${fmt(Math.abs(diff))}，再调一调。`, hint }
}
