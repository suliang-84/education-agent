import { createRouter, createWebHistory } from 'vue-router'
import { TOKEN_KEY, USER_KEY } from '@/utils/constants'

function isStudentOrParent(): boolean {
  try {
    const role = JSON.parse(localStorage.getItem(USER_KEY) || 'null')?.role
    return role === 'STUDENT' || role === 'PARENT'
  } catch {
    return false
  }
}

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'Login',
      component: () => import('@/views/login/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/',
      component: () => import('@/layouts/AdminLayout.vue'),
      redirect: () => (isStudentOrParent() ? '/wrong-book/mine' : '/questions/entry'),
      children: [
        // ── 错题本：学生 / 家长使用的页面（meta.forStudentParent 标记，按角色限制访问）：录入错题、我的错题本、今日复习 ──
        {
          path: 'wrong-book/entry',
          name: 'WrongBookEntry',
          component: () => import('@/views/wrong-book/WrongBookEntryView.vue'),
          meta: { title: '录入错题', forStudentParent: true },
        },
        {
          path: 'wrong-book/entry/:id',
          name: 'WrongBookEntryResult',
          component: () => import('@/views/wrong-book/WrongBookEntryResultView.vue'),
          meta: { title: '分析结果', forStudentParent: true },
        },
        {
          path: 'wrong-book/mine',
          name: 'WrongBookMine',
          component: () => import('@/views/wrong-book/WrongBookMineView.vue'),
          meta: { title: '我的错题本', forStudentParent: true },
        },
        {
          path: 'wrong-book/review',
          name: 'WrongBookReview',
          component: () => import('@/views/wrong-book/WrongBookReviewView.vue'),
          meta: { title: '今日复习', forStudentParent: true },
        },
        // ── 实验室（学生 / 家长）：preview 等固定路径须写在 :id 之前 ──
        {
          path: 'labs',
          name: 'LabCatalog',
          component: () => import('@/views/labs/LabCatalogView.vue'),
          meta: { title: '实验室', forStudentParent: true },
        },
        // 实验管理（管理端）：不带 forStudentParent，只有管理员能进；manage 必须写在 labs/:id 之前，否则会被当成实验 id
        {
          path: 'labs/manage',
          name: 'LabManage',
          component: () => import('@/views/labs/LabManageView.vue'),
          meta: { title: '实验管理' },
        },
        {
          path: 'labs/manage/:id/ai',
          name: 'LabAiStudio',
          component: () => import('@/views/labs/LabAiStudioView.vue'),
          meta: { title: 'AI 创建实验' },
        },
        {
          path: 'labs/manage/:id',
          name: 'LabManageDetail',
          component: () => import('@/views/labs/LabManageDetailView.vue'),
          meta: { title: '实验详情' },
        },
        {
          path: 'labs/:id',
          name: 'LabPlayer',
          component: () => import('@/views/labs/LabPlayerView.vue'),
          meta: { title: '实验', forStudentParent: true },
        },
        {
          path: 'dashboard',
          name: 'Dashboard',
          component: () => import('@/views/dashboard/DashboardView.vue'),
          meta: { title: '数据看板' },
        },
        {
          path: 'dashboard/user-growth',
          name: 'DashboardUserGrowth',
          component: () => import('@/views/dashboard/DashboardUserGrowthView.vue'),
          meta: { title: '用户增长分析' },
        },
        {
          path: 'dashboard/five-force',
          name: 'DashboardFiveForce',
          component: () => import('@/views/dashboard/DashboardFiveForceView.vue'),
          meta: { title: '五力测试分析' },
        },
        {
          path: 'dashboard/ai-teaching',
          name: 'DashboardAiTeaching',
          component: () => import('@/views/dashboard/DashboardAiTeachingView.vue'),
          meta: { title: 'AI助教效果分析' },
        },
        {
          path: 'dashboard/error-questions',
          name: 'DashboardErrorQuestions',
          component: () => import('@/views/dashboard/DashboardErrorQuestionsView.vue'),
          meta: { title: '错题集分析' },
        },
        {
          path: 'questions/entry',
          name: 'QuestionEntry',
          component: () => import('@/views/questions/QuestionEntryView.vue'),
          meta: { title: '训练题录入' },
        },
        {
          path: 'questions',
          name: 'QuestionList',
          component: () => import('@/views/questions/QuestionListView.vue'),
          meta: { title: '训练题管理' },
        },
        {
          path: 'questions/create',
          name: 'QuestionCreate',
          component: () => import('@/views/questions/QuestionFormView.vue'),
          meta: { title: '录入题目' },
        },
        {
          path: 'questions/:id/edit',
          name: 'QuestionEdit',
          component: () => import('@/views/questions/QuestionFormView.vue'),
          meta: { title: '编辑题目' },
        },
        {
          path: 'questions/:id/review',
          name: 'QuestionReview',
          component: () => import('@/views/questions/QuestionReviewView.vue'),
          meta: { title: '审核分析结果' },
        },
        {
          path: 'questions/:id/archived-edit',
          name: 'QuestionArchivedEdit',
          component: () => import('@/views/questions/QuestionArchivedEditView.vue'),
          meta: { title: '编辑训练题' },
        },
        {
          path: 'cognitive-test',
          name: 'CognitiveTest',
          component: () => import('@/views/cognitive-test/CognitiveTestView.vue'),
          meta: { title: '测试题管理' },
        },
        {
          path: 'cognitive-test/create',
          name: 'CognitiveCreate',
          component: () => import('@/views/cognitive-test/CognitiveFormView.vue'),
          meta: { title: '新增测试题目' },
        },
        {
          path: 'cognitive-test/:id/edit',
          name: 'CognitiveEdit',
          component: () => import('@/views/cognitive-test/CognitiveFormView.vue'),
          meta: { title: '编辑测试题目' },
        },
        {
          path: 'students',
          name: 'StudentManage',
          component: () => import('@/views/students/StudentManageView.vue'),
          meta: { title: '学生管理' },
        },
        {
          path: 'parents',
          name: 'ParentManage',
          component: () => import('@/views/students/ParentManageView.vue'),
          meta: { title: '家长管理' },
        },
        {
          path: 'admin-users',
          name: 'AdminManage',
          component: () => import('@/views/students/AdminManageView.vue'),
          meta: { title: '管理员管理' },
        },
        {
          path: 'training-config',
          name: 'TrainingConfig',
          component: () => import('@/views/training-config/TrainingConfigView.vue'),
          meta: { title: '配置管理' },
        },
        {
          path: 'students/:id',
          name: 'StudentDetail',
          component: () => import('@/views/students/StudentProfileView.vue'),
          meta: { title: '学生画像' },
        },
        {
          path: 'students/:id/kp-stats',
          name: 'StudentKpStats',
          component: () => import('@/views/students/StudentKpStatsView.vue'),
          meta: { title: '知识点练习统计' },
        },
        {
          path: 'students/:id/ai-prompt',
          name: 'StudentAiPrompt',
          component: () => import('@/views/students/StudentAiPromptView.vue'),
          meta: { title: 'AI助教提示词摘要' },
        },
        {
          path: 'wrong-book/monitor',
          name: 'WrongBookMonitor',
          component: () => import('@/views/wrong-book/WrongBookMonitorView.vue'),
          meta: { title: '错题识别监控' },
        },
        {
          path: 'audit-logs',
          name: 'AuditLogs',
          component: () => import('@/views/audit-logs/AuditLogView.vue'),
          meta: { title: '审计日志' },
        },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach((to) => {
  const token = localStorage.getItem(TOKEN_KEY)
  const studentOrParent = isStudentOrParent()
  if (!to.meta.public && !token) {
    return { name: 'Login' }
  }
  if (token && to.name === 'Login') {
    return { path: studentOrParent ? '/wrong-book/mine' : '/' }
  }
  // 学生 / 家长只能进标了 forStudentParent 的页面（错题本）；管理员不进这些页面
  if (token && !to.meta.public) {
    if (studentOrParent && !to.meta.forStudentParent) return { path: '/wrong-book/mine' }
    if (!studentOrParent && to.meta.forStudentParent) return { path: '/' }
  }
})

export default router
