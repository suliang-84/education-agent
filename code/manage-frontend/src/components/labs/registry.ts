import type { LabSpec } from './engine'
import { springSpec } from './engine/spec/spring.fixture'
import { functionSpec } from './engine/spec/function.fixture'
import { leverSpec } from './engine/spec/lever.fixture'

/** 实验目录（PoC 阶段：前端内置，P0 数据表与接口就绪后改为接口读取） */
export const LAB_SPECS: LabSpec[] = [springSpec, functionSpec, leverSpec]

export const SUBJECT_LABEL: Record<string, string> = { math: '数学', physics: '物理', chemistry: '化学' }
/** 学科的展示色与图标（色条、分布条、标签共用；图标是系统已有的学科图标） */
export const SUBJECT_META: Record<string, { color: string; icon: string }> = {
  math: { color: 'var(--indigo)', icon: 'math' },
  physics: { color: 'var(--teal, var(--indigo))', icon: 'physics' },
  chemistry: { color: 'var(--purple)', icon: 'chemistry' },
}
export const findLab = (code: string) => LAB_SPECS.find(s => s.meta.code === code)
