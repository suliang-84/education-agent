/**
 * 错题本配置（管理端）：已攻克阈值、复习间隔、每日复习上限、外部录入开关、识别额度与置信度阈值
 * 接口文档：06_接口设计说明书.md §9.11（读：全部管理员；写：仅 SUPER_ADMIN）
 */
import request from './request'   // baseURL 已是 /api/v1/admin，路径里不要再带 /admin

export interface WrongBookConfig {
  threshold: number            // 已攻克阈值（0.6 ~ 0.95）
  intervals: number[]          // 各轮复习间隔（天），6 项逐轮递增
  daily_review_cap: number     // 每日复习上限（1 ~ 200）
  external_enabled: boolean    // 外部录入总开关
  daily_recognition_cap: number // 每学生每日识别上限（1 ~ 500）
  confidence_threshold: number // 识别置信度阈值（0.3 ~ 0.95）
}
export interface WrongBookConfigView { config: WrongBookConfig; defaults: WrongBookConfig; rounds: number }

export const wrongBookConfigApi = {
  get: (): Promise<WrongBookConfigView> => request.get('/wrong-book/config'),
  save: (cfg: WrongBookConfig): Promise<WrongBookConfig> => request.put('/wrong-book/config', cfg),
}
