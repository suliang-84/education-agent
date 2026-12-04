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

function isParent(): boolean {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null')?.role === 'PARENT'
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
        // ── 智能学习（仅学生）：个性化训练（6 种方式）、收藏夹、AI 助教；与小程序共用同一批后端接口 ──
        { path: 'training', name: 'TrainingHome', component: () => import('@/views/training/TrainingHomeView.vue'), meta: { title: '个性化训练', forStudentParent: true, studentOnly: true } },
        { path: 'training/scope', name: 'TrainingScope', component: () => import('@/views/training/TrainingScopeView.vue'), meta: { title: '选择训练范围', forStudentParent: true, studentOnly: true } },
        { path: 'training/favorites', name: 'TrainingFavorites', component: () => import('@/views/training/FavoritesView.vue'), meta: { title: '收藏夹', forStudentParent: true, studentOnly: true } },
        { path: 'training/session', name: 'TrainingSession', component: () => import('@/views/training/TrainingSessionView.vue'), meta: { title: '训练中', forStudentParent: true, studentOnly: true } },
        { path: 'favorites', name: 'FavoritesMine', component: () => import('@/views/favorites/FavoritesMineView.vue'), meta: { title: '我的收藏夹', forStudentParent: true, studentOnly: true } },
        { path: 'assistant', name: 'Assistant', component: () => import('@/views/assistant/AssistantView.vue'), meta: { title: 'AI 助教', forStudentParent: true, studentOnly: true } },
        // ── 试卷批改（仅学生，家长看不到）：上传整卷 → AI 识别 → 学生校对 → AI 判分 → 逐题入错题本 ──
        {
          path: 'exam-grading',
          redirect: '/exam-grading/papers',
        },
        {
          path: 'exam-grading/papers',
          name: 'ExamPaperList',
          component: () => import('@/views/exam-grading/ExamPaperListView.vue'),
          meta: { title: '试卷批改', forStudentParent: true, studentOnly: true },
        },
        {
          path: 'exam-grading/upload',
          name: 'ExamUpload',
          component: () => import('@/views/exam-grading/ExamUploadView.vue'),
          meta: { title: '上传试卷', forStudentParent: true, studentOnly: true },
        },
        {
          path: 'exam-grading/papers/:id',
          name: 'ExamResult',
          component: () => import('@/views/exam-grading/ExamResultView.vue'),
          meta: { title: '批改结果', forStudentParent: true, studentOnly: true },
        },
        {
          path: 'exam-grading/papers/:id/check',
          name: 'ExamCheck',
          component: () => import('@/views/exam-grading/ExamCheckView.vue'),
          meta: { title: '校对试卷', forStudentParent: true, studentOnly: true },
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
        // 我的实验（学生自建，仅本人可见）：mine 写在 labs/:id 之前
        {
          path: 'labs/mine/:id/ai',
          name: 'LabMineStudio',
          component: () => import('@/views/labs/LabMineStudioView.vue'),
          meta: { title: '创建我的实验', forStudentParent: true, studentOnly: true },
        },
        {
          path: 'labs/mine/:id',
          name: 'LabMinePlayer',
          component: () => import('@/views/labs/LabPlayerView.vue'),
          meta: { title: '我的实验', forStudentParent: true, studentOnly: true, mine: true },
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
          path: 'users',
          name: 'UserCenter',
          component: () => import('@/views/users/UserCenterView.vue'),
          meta: { title: '用户管理' },
        },
        // 试卷批改配置（管理端）：不带 forStudentParent，只有管理员能进（改配置仅超级管理员）
        {
          path: 'exam-grading/config',
          name: 'ExamGradingConfig',
          component: () => import('@/views/exam-grading/ExamGradingConfigView.vue'),
          meta: { title: '试卷批改配置' },
        },
        // 旧地址：学生管理 / 家长管理 / 管理员管理已合并为「用户管理」，书签和外部链接仍可用
        { path: 'students', redirect: '/users?tab=students' },
        { path: 'parents', redirect: '/users?tab=parents' },
        { path: 'admin-users', redirect: '/users?tab=admins' },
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
    // 试卷批改只给学生用：家长登录后台也进不去（暂不支持家长）
    if (isParent() && to.meta.studentOnly) return { path: '/wrong-book/mine' }
  }
})

export default router
