<template>
  <div class="admin-shell" :class="{ collapsed: isCollapsed }">
    <!-- 暗色：背景光尘 -->
    <AmbientDust :active="particlesActive" />

    <!-- ── Sidebar ── -->
    <aside
      class="sidebar"
      @mousemove="onSidebarMove"
      @mouseleave="onSidebarLeave"
    >
      <!-- 暗色：鼠标跟随的光点 -->
      <SidebarSparks ref="sparksRef" :active="particlesActive" />
      <!-- Logo -->
      <div class="sidebar-logo">
        <span class="sidebar-logo__name">MESH Admin</span>
      </div>

      <!-- Nav -->
      <nav class="sidebar-nav">

        <!-- 学习者端（学生 / 家长）：只有录入错题、我的错题本、今日复习 -->
        <div v-if="authStore.isStudentOrParent" class="nav-section">
          <!-- 智能学习：仅学生（家长暂不支持） -->
          <template v-if="authStore.user?.role === 'STUDENT'">
            <div class="nav-section__label">智能学习</div>
            <router-link to="/training" class="nav-item" :class="{ active: route.path.startsWith('/training') }">
              <span class="nav-item__icon"><SvgIcon name="target" :size="16" /></span>
              <span class="nav-item__label">个性化训练</span>
            </router-link>
            <router-link to="/favorites" class="nav-item" :class="{ active: route.path === '/favorites' }">
              <span class="nav-item__icon"><SvgIcon name="star" :size="16" /></span>
              <span class="nav-item__label">我的收藏夹</span>
            </router-link>
            <router-link to="/assistant" class="nav-item" :class="{ active: route.path === '/assistant' }">
              <span class="nav-item__icon"><SvgIcon name="sparkle" :size="16" /></span>
              <span class="nav-item__label">AI 助教</span>
            </router-link>
          </template>
          <div class="nav-section__label">错题本</div>
          <router-link to="/wrong-book/entry" class="nav-item" :class="{ active: route.path.startsWith('/wrong-book/entry') }">
            <span class="nav-item__icon"><SvgIcon name="camera" :size="16" /></span>
            <span class="nav-item__label">录入错题</span>
          </router-link>
          <router-link to="/wrong-book/mine" class="nav-item" :class="{ active: route.path === '/wrong-book/mine' }">
            <span class="nav-item__icon"><SvgIcon name="detail" :size="16" /></span>
            <span class="nav-item__label">我的错题本</span>
          </router-link>
          <router-link to="/wrong-book/review" class="nav-item" :class="{ active: route.path === '/wrong-book/review' }">
            <span class="nav-item__icon"><SvgIcon name="slot_review" :size="16" /></span>
            <span class="nav-item__label">今日复习</span>
          </router-link>
          <!-- 试卷批改：仅学生（家长暂不支持） -->
          <template v-if="authStore.user?.role === 'STUDENT'">
            <div class="nav-section__label">试卷批改</div>
            <router-link to="/exam-grading/papers" class="nav-item" :class="{ active: route.path.startsWith('/exam-grading') }">
              <span class="nav-item__icon"><SvgIcon name="wb_doc" :size="16" /></span>
              <span class="nav-item__label">我的试卷</span>
            </router-link>
          </template>
          <div class="nav-section__label">实验室</div>
          <router-link to="/labs" class="nav-item" :class="{ active: route.path.startsWith('/labs') }">
            <span class="nav-item__icon"><SvgIcon name="physics" :size="16" /></span>
            <span class="nav-item__label">3D 实验室</span>
          </router-link>
        </div>

        <template v-else>

        <div class="nav-section">
          <div class="nav-section__label">题库</div>
          <router-link to="/questions/entry" class="nav-item" :class="{ active: route.name === 'QuestionEntry' || route.name === 'QuestionCreate' || route.name === 'QuestionEdit' || (route.name === 'QuestionReview' && route.query.from === 'entry') }">
            <span class="nav-item__icon">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 4.5v15m7.5-7.5h-15"/>
              </svg>
            </span>
            <span class="nav-item__label">训练题录入</span>
          </router-link>
          <router-link to="/questions" class="nav-item" :class="{ active: route.name === 'QuestionList' || (route.name === 'QuestionReview' && route.query.from !== 'entry') }">
            <span class="nav-item__icon">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z"/>
              </svg>
            </span>
            <span class="nav-item__label">训练题管理</span>
          </router-link>
          <!-- AI 标注审核已并入训练题管理（v1.2.0），此入口已移除 -->
          <router-link to="/cognitive-test" class="nav-item" :class="{ active: route.path === '/cognitive-test' }">
            <span class="nav-item__icon">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M3.75 12h16.5m-16.5 3.75h16.5M3.75 19.5h16.5M5.625 4.5h12.75a1.875 1.875 0 010 3.75H5.625a1.875 1.875 0 010-3.75z"/>
              </svg>
            </span>
            <span class="nav-item__label">测试题管理</span>
          </router-link>
        </div>

        <!-- 数据看板、审计日志暂时隐藏（训练参数管理、系统参数配置已移除，后续按「配置项清单」重新设计） -->
        <div class="nav-section">
          <div class="nav-section__label">运营</div>
          <router-link to="/users" class="nav-item" :class="{ active: route.path === '/users' || route.path.startsWith('/students/') }">
            <span class="nav-item__icon">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M15 19.128a9.38 9.38 0 002.625.372 9.337 9.337 0 004.121-.952 4.125 4.125 0 00-7.533-2.493M15 19.128v-.003c0-1.113-.285-2.16-.786-3.07M15 19.128v.106A12.318 12.318 0 018.624 21c-2.331 0-4.512-.645-6.374-1.766l-.001-.109a6.375 6.375 0 0111.964-3.07M12 6.375a3.375 3.375 0 11-6.75 0 3.375 3.375 0 016.75 0zm8.25 2.25a2.625 2.625 0 11-5.25 0 2.625 2.625 0 015.25 0z"/>
              </svg>
            </span>
            <span class="nav-item__label">用户管理</span>
          </router-link>
          <router-link to="/training-config" class="nav-item" :class="{ active: route.path === '/training-config' }">
            <span class="nav-item__icon">
              <SvgIcon name="config" :size="16" />
            </span>
            <span class="nav-item__label">配置管理</span>
          </router-link>
          <!-- 错题识别监控：菜单入口暂时隐藏（页面和路由 /wrong-book/monitor 保留，需要时取消注释即可恢复）
          <router-link to="/wrong-book/monitor" class="nav-item" :class="{ active: route.path === '/wrong-book/monitor' }">
            <span class="nav-item__icon"><SvgIcon name="analyse" :size="16" /></span>
            <span class="nav-item__label">错题识别监控</span>
          </router-link>
          -->
          <router-link to="/labs/manage" class="nav-item" :class="{ active: route.path.startsWith('/labs/manage') }">
            <span class="nav-item__icon"><SvgIcon name="physics" :size="16" /></span>
            <span class="nav-item__label">实验管理</span>
          </router-link>
          <router-link to="/exam-grading/config" class="nav-item" :class="{ active: route.path === '/exam-grading/config' }">
            <span class="nav-item__icon"><SvgIcon name="wb_doc" :size="16" /></span>
            <span class="nav-item__label">试卷批改配置</span>
          </router-link>
        </div>
        </template>
      </nav>

      <!-- Bottom controls: theme toggle + collapse -->
      <div class="sidebar-controls">
        <button class="theme-btn" @click="toggleTheme" :title="isDark ? '切换浅色模式' : '切换深色模式'">
          <!-- 月亮（当前浅色，点击切深色） -->
          <svg v-if="!isDark" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M21.752 15.002A9.718 9.718 0 0118 15.75c-5.385 0-9.75-4.365-9.75-9.75 0-1.33.266-2.597.748-3.752A9.753 9.753 0 003 11.25C3 16.635 7.365 21 12.75 21a9.753 9.753 0 009.002-5.998z"/>
          </svg>
          <!-- 太阳（当前深色，点击切浅色） -->
          <svg v-else width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 3v2.25m6.364.386l-1.591 1.591M21 12h-2.25m-.386 6.364l-1.591-1.591M12 18.75V21m-4.773-4.227l-1.591 1.591M5.25 12H3m4.227-4.773L5.636 5.636M15.75 12a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0z"/>
          </svg>
        </button>
        <button class="collapse-btn" @click="isCollapsed = !isCollapsed">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
            <path stroke-linecap="round" stroke-linejoin="round" :d="isCollapsed ? 'M13 5l7 7-7 7' : 'M11 5l-7 7 7 7'"/>
          </svg>
        </button>
      </div>

      <!-- User info -->
      <div class="sidebar-user">
        <div class="user-avatar">{{ userInitial }}</div>
        <div class="user-info" v-if="!isCollapsed">
          <div class="user-name">{{ authStore.user?.username }}</div>
          <div class="user-role">{{ roleLabel }}</div>
        </div>
        <el-dropdown @command="handleCommand" v-if="!isCollapsed">
          <button class="user-menu-btn">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 6.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 12.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 18.75a.75.75 0 110-1.5.75.75 0 010 1.5z"/>
            </svg>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="logout">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </aside>

    <!-- ── Main ── -->
    <div class="main-wrap">
      <!-- Content -->
      <main class="content-area" :class="{ 'no-shine': isSubPage }">
        <router-view />
      </main>
    </div>

  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import AmbientDust from '@/components/AmbientDust.vue'
import SidebarSparks from '@/components/SidebarSparks.vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useActingStudentStore } from '@/stores/actingStudent'
import { authApi } from '@/api'
import { ElMessage, ElMessageBox } from 'element-plus'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const isCollapsed = ref(false)

// 二级页面（详情 / 编辑 / 审核 / 分析等）：面板不显示反光，见 style.scss「二级页面去反光」
const SUB_PAGE_ROUTES = new Set([
  'QuestionCreate', 'QuestionEdit', 'QuestionReview', 'QuestionArchivedEdit',
  'CognitiveCreate', 'CognitiveEdit',
  'StudentDetail', 'StudentKpStats', 'StudentAiPrompt', 'WrongBookEntryResult',
  'DashboardUserGrowth', 'DashboardFiveForce', 'DashboardAiTeaching', 'DashboardErrorQuestions',
])
const isSubPage = computed(() => SUB_PAGE_ROUTES.has(route.name as string))

// ── 侧边栏鼠标云晕 / 高亮边框：写入 --sx --sy --sa，样式见 style.scss「侧边导航栏」──
let sidebarRaf = 0
function onSidebarMove(e: MouseEvent) {
  const el = e.currentTarget as HTMLElement
  const { clientX, clientY } = e
  if (sidebarRaf) return
  sidebarRaf = requestAnimationFrame(() => {
    sidebarRaf = 0
    const r = el.getBoundingClientRect()
    el.style.setProperty('--sx', `${clientX - r.left}px`)
    el.style.setProperty('--sy', `${clientY - r.top}px`)
    el.style.setProperty('--sa', '1')
    sparksRef.value?.burst(clientX - r.left, clientY - r.top)
  })
}
function onSidebarLeave(e: MouseEvent) {
  cancelAnimationFrame(sidebarRaf)
  sidebarRaf = 0
  ;(e.currentTarget as HTMLElement).style.setProperty('--sa', '0')
}

// ── 粒子特效（仅暗色）：侧栏光点 + 背景光尘；没有开关，暗色下始终开启 ──
const sparksRef = ref<InstanceType<typeof SidebarSparks>>()

// ── 主题切换 ─────────────────────────────────────────────────
const isDark = ref(false)
const particlesActive = computed(() => isDark.value)

function applyTheme(dark: boolean) {
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light')
  isDark.value = dark
}

function toggleTheme() {
  const next = !isDark.value
  applyTheme(next)
  localStorage.setItem('mesh-theme', next ? 'dark' : 'light')
}

onMounted(() => {
  const saved = localStorage.getItem('mesh-theme')
  applyTheme(saved !== 'light')
})

const userInitial = computed(() => authStore.user?.username?.[0]?.toUpperCase() || 'A')
const roleLabel = computed(() => ({ SUPER_ADMIN: '超级管理员', ADMIN: '管理员', STUDENT: '学生', PARENT: '家长' } as Record<string, string>)[authStore.user?.role || ''] || '')

async function handleCommand(cmd: string) {
  if (cmd === 'logout') {
    await ElMessageBox.confirm('确认退出登录？', '确认退出', { confirmButtonText: '确认退出', cancelButtonText: '取消', type: 'warning' })
    await authApi.logout().catch(() => {})
    authStore.clearAuth()
    useActingStudentStore().clear()
    router.push('/login')
    ElMessage.success('已退出登录')
  }
}
</script>

<style lang="scss" scoped>
// ── Shell ──────────────────────────────────────────────────
.admin-shell {
  position: relative;
  display: flex;
  height: 100dvh;
  overflow: hidden;
  background: var(--bg-page);

  // Collapsed state — controls nested element visibility
  &.collapsed {
    .sidebar            { width: var(--sidebar-w-collapsed); }
    .sidebar-logo__name { opacity: 0; pointer-events: none; }
    .nav-section__label { display: none !important; }     // 收起时不显示目录分类标题（题库 / 运营 …）
    .nav-item__label    { opacity: 0; pointer-events: none; }
    .theme-btn          { display: none !important; }     // 收起时不显示切换主题按钮，只留展开按钮
    .sidebar-controls   { padding: 6px 8px; gap: 2px; }
  }
}

// ── Sidebar ─────────────────────────────────────────────────
.sidebar {
  position: relative;
  z-index: 1;
  width: var(--sidebar-w);
  height: 100%;
  background: var(--bg-surface);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  overflow: hidden;
  transition: width var(--t-slow) var(--ease-out);
  box-shadow: 2px 0 12px rgba(79, 70, 229, 0.05);
}

// Logo
.sidebar-logo {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 16px;
  height: var(--header-h);
  border-bottom: 1px solid var(--border);
  flex-shrink: 0;
  overflow: hidden;

  &__name {
    font-size: 14px;
    font-weight: 700;
    color: var(--text-1);
    letter-spacing: -0.02em;
    white-space: nowrap;
    transition: opacity var(--t-base);
  }
}

// Nav
.sidebar-nav {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 12px 10px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.nav-section {
  display: flex;
  flex-direction: column;
  gap: 2px;

  &__label {
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-3);
    padding: 0 8px 6px;
    white-space: nowrap;
    transition: opacity var(--t-base);
  }
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
  border-radius: 6px;
  color: var(--text-2);
  text-decoration: none;
  font-size: 13.5px;
  font-weight: 500;
  transition: all var(--t-fast);
  white-space: nowrap;
  overflow: hidden;
  position: relative;

  &:hover {
    background: var(--bg-muted);
    color: var(--text-1);
  }

  &.active {
    background: var(--indigo-light);
    color: var(--indigo);
    font-weight: 600;

    // 选中指示条：左侧渐变圆角竖线（无描边）
    &::before {
      content: '';
      position: absolute;
      left: 0;
      top: 20%;
      bottom: 20%;
      width: 3px;
      border-radius: 0 3px 3px 0;
      background: linear-gradient(180deg, #8fb0ff, #4a77f0);
      box-shadow: 0 0 8px rgba(94, 141, 249, 0.45);
    }
  }

  &__icon {
    width: 20px;
    height: 20px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  &__label {
    flex: 1;
    transition: opacity var(--t-base);
  }
}

// 暗色：选中竖线用薰衣草蓝紫（同目标画像配色）
html[data-theme="dark"] .nav-item.active::before {
  background: linear-gradient(180deg, #eef0ff, #8a96e6);
  box-shadow: 0 0 8px rgba(120, 132, 214, 0.55);
}

.nav-badge {
  background: var(--pink-light);
  color: var(--pink);
  border-radius: var(--r-pill);
  font-size: 11px;
  font-weight: 700;
  padding: 0 6px;
  height: 18px;
  line-height: 18px;
  flex-shrink: 0;
  font-family: var(--font-mono);
}

// Sidebar bottom controls（主题切换 + 折叠）
.sidebar-controls {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 10px;
  flex-shrink: 0;
}

.theme-btn,
.collapse-btn {
  flex: 1;
  padding: 8px;
  background: var(--bg-muted);
  border: none;
  border-radius: 10px;
  color: var(--text-3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all var(--t-fast);

  &:hover {
    background: var(--indigo-light);
    color: var(--indigo);
  }
}

// User
.sidebar-user {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 12px 16px;
  border-top: 1px solid var(--border);
  flex-shrink: 0;
  overflow: hidden;
}

.user-avatar {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  background: var(--indigo);
  color: #fff;
  font-size: 13px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 2px 8px rgba(79, 70, 229, 0.3);

  &--sm {
    width: 28px;
    height: 28px;
    border-radius: 8px;
    font-size: 11.5px;
  }
}

.user-info {
  flex: 1;
  min-width: 0;
  overflow: hidden;
}

.user-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.user-role {
  font-size: 11.5px;
  color: var(--text-3);
  margin-top: 1px;
}

.user-menu-btn {
  background: transparent;
  border: none;
  color: var(--text-3);
  cursor: pointer;
  display: flex;
  align-items: center;
  padding: 4px;
  border-radius: var(--r-sm);
  transition: all var(--t-fast);
  flex-shrink: 0;

  &:hover {
    background: var(--bg-muted);
    color: var(--text-1);
  }
}

// ── Main ────────────────────────────────────────────────────
.main-wrap {
  position: relative;
  z-index: 1;
  flex: 1;
  min-height: 0;   // 允许 flex 子元素在垂直方向收缩
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

// Content area — flex 容器，内部页面自行决定是否滚动
.content-area {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;        // 不在此处滚动，由内部决定
  padding: 15px;
  background: var(--bg-page);
}

// 深色主题：indigo 为亮黄绿，user-avatar 文字改为深色
:global([data-theme="dark"]) .user-avatar {
  color: #1a2a3a;
}
</style>
