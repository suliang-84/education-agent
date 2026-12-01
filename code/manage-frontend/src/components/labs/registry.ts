import type { LabSpec } from './engine'
import { springSpec } from './engine/spec/spring.fixture'
import { functionSpec } from './engine/spec/function.fixture'
import { leverSpec } from './engine/spec/lever.fixture'
import { reflectionSpec } from './engine/spec/reflection.fixture'
import { bounceSpec, inclineSpec, projectileSpec } from './engine/spec/mechanics.fixture'
import { circuitSpec, heatingSpec, titrationSpec, precipitationSpec } from './engine/spec/kits.fixture'
import { efieldSpec, gasSpec, soundSpec } from './engine/spec/field.fixture'

/** 内置示例规格：回归测试样例 + 新增实验时的「载入示例」（学生端目录读接口，不再用它） */
export const LAB_SPECS: LabSpec[] = [springSpec, functionSpec, leverSpec, reflectionSpec, bounceSpec, inclineSpec, projectileSpec, circuitSpec, titrationSpec, precipitationSpec, heatingSpec, gasSpec, efieldSpec, soundSpec]

export const SUBJECT_LABEL: Record<string, string> = { math: '数学', physics: '物理', chemistry: '化学' }
/** 学科的展示色与图标（色条、分布条、标签共用；图标是系统已有的学科图标） */
export const SUBJECT_META: Record<string, { color: string; icon: string }> = {
  math: { color: 'var(--indigo)', icon: 'math' },
  physics: { color: 'var(--teal, var(--indigo))', icon: 'physics' },
  chemistry: { color: 'var(--purple)', icon: 'chemistry' },
}
export const findLab = (code: string) => LAB_SPECS.find(s => s.meta.code === code)
