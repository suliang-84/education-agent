/**
 * 公共接口模块
 * 包含：认证登录（POST /auth/login、/auth/logout）
 *       健康检查（GET /health）
 * 接口文档：§1、§2（管理后台认证部分）、§9.10
 *
 * 登录入口统一：管理员（账号 + 密码）、学生 / 家长（手机号 + 验证码）共用 POST /api/v1/web-auth/login，
 * 返回角色，之后的菜单和接口权限都按角色区分。
 */
import request from './request'

export interface LoginResult {
  access_token: string
  expires_in: number
  role: 'SUPER_ADMIN' | 'ADMIN' | 'STUDENT' | 'PARENT'
  user: { id: number; username: string; display_name: string }
  /** 学生：本人；家长：已绑定的子女；管理员：空 */
  students: { student_id: number; nickname: string; grade: string | null; semester: string | null }[]
}

// ── 认证接口 ─────────────────────────────────────────────────

export const authApi = {
  /**
   * 账号 + 密码登录，验证通过后直接返回 access_token（8小时有效）
   * POST /api/v1/admin/auth/login
   */
  login: (data: { login_type: 'password'; username: string; password: string } | { login_type: 'sms'; phone: string; code: string }) =>
    request.post<unknown, LoginResult>('/web-auth/login', data, { baseURL: '/api/v1' }),

  /** 发送登录验证码（学生 / 家长，POST /api/v1/web-auth/sms/send） */
  sendSms: (phone: string) =>
    request.post<unknown, { expire_seconds: number }>('/web-auth/sms/send', { phone }, { baseURL: '/api/v1' }),

  /**
   * 退出登录，吊销当前 Token
   * POST /api/v1/admin/auth/logout
   */
  logout: () =>
    request.post('/web-auth/logout', null, { baseURL: '/api/v1' }),
}

// ── 健康检查 ─────────────────────────────────────────────────

export const healthApi = {
  /**
   * 服务健康检查（无需 Token）
   * GET /health
   */
  check: () =>
    request.get<unknown, { status: string; checks: Record<string, string>; timestamp: string }>('/health'),
}
