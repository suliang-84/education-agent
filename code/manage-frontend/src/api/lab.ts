/**
 * 学生 / 家长使用的实验室接口：只读已启用的实验
 * 接口文档：12_实验功能设计说明书.md §9.1；Base URL：/api/v1（路径 /labs/*）
 */
import { http } from './wrongBook'
import type { LabSpec } from '@/components/labs/engine'

export interface LabCard {
  id: number; code: string; name: string; subject: 'math' | 'physics' | 'chemistry'; grade: string | null; summary: string
  /** 课时数 / 第一课时的讲解 / 第一课时的探究任务 / 带探究任务的课时数 / 知识点文字 */
  lessons: number; explain: string; goal: string | null; tasks: number; kps: string[]
}

export const labApi = {
  list: (): Promise<{ items: LabCard[] }> => http.get('/labs'),
  spec: (code: string): Promise<{ spec: LabSpec }> => http.get(`/labs/${code}`),
}
