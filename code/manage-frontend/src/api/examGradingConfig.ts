/**
 * 试卷批改配置（管理端）：总开关、上传限额、AI 重判与识别参数
 * 接口文档：06_接口设计说明书.md §9.12（读：全部管理员；写：仅 SUPER_ADMIN，只改传入的项，热更新）
 */
import request from './request'   // baseURL 已是 /api/v1/admin，路径里不要再带 /admin

export interface ExamGradingConfig {
  enabled: boolean              // 总开关
  max_pages: number             // 单份试卷最多图片数（1 ~ 20）
  max_image_mb: number          // 单张图片大小上限 MB（1 ~ 20）
  max_questions: number         // 单份试卷最多题目数（10 ~ 200）
  daily_upload_limit: number    // 每个学生每日最多上传份数（1 ~ 50）
  rejudge_limit: number         // 每道题 AI 重判次数上限（0 ~ 10）
  attention_threshold: number   // 低于此把握度标「建议核对」/ 判为无法判定（0.5 ~ 0.95）
  recognize_thinking: boolean   // 识别（看图）时是否启用模型长思考
  figure_redraw: boolean        // 题图重画：含图题的图（几何 / 简单电路）重画成系统风格展示，校验不过兜底看原图
  figure_grading: boolean       // 带图判题：含图题连同页图交给视觉模型判分（关闭则含图题标「无法判定」由学生自评）
}
export interface ExamGradingConfigView { config: ExamGradingConfig; defaults: ExamGradingConfig }

export const examGradingConfigApi = {
  get: (): Promise<ExamGradingConfigView> => request.get('/exam-grading/config'),
  save: (cfg: ExamGradingConfig): Promise<ExamGradingConfig> => request.put('/exam-grading/config', cfg),
}
