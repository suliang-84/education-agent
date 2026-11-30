import type { LabSpec } from './engine'
import { springSpec } from './engine/spec/spring.fixture'
import { functionSpec } from './engine/spec/function.fixture'
import { leverSpec } from './engine/spec/lever.fixture'

/** 实验目录（PoC 阶段：前端内置，P0 数据表与接口就绪后改为接口读取） */
export const LAB_SPECS: LabSpec[] = [springSpec, functionSpec, leverSpec]

export const SUBJECT_LABEL: Record<string, string> = { math: '数学', physics: '物理', chemistry: '化学' }
export const findLab = (code: string) => LAB_SPECS.find(s => s.meta.code === code)
