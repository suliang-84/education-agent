<template>
  <div class="page-root uc">
    <!-- 用户管理：学生、家长、管理员合为一个模块，用标签切换；标签上的数字是各自的总数 -->
    <nav class="uc__tabs surface" role="tablist" aria-label="用户类型">
      <button v-for="t in TABS" :key="t.key" type="button" role="tab" class="uc__tab" :class="{ on: active === t.key }" :aria-selected="active === t.key" @click="go(t.key)">
        <svg class="uc__ic" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" :d="t.icon" /></svg>
        {{ t.label }}
        <b class="uc__n wb-mono">{{ counts[t.key] ?? '-' }}</b>
      </button>
      <span class="uc__hint">{{ HINT[active] }}</span>
    </nav>

    <!-- 三个列表同时挂载（切换不丢筛选和翻页状态，标签上的数字一进来就有），只显示当前这个 -->
    <div v-show="active === 'students'" class="uc__pane"><StudentManageView @total="(n: number) => (counts.students = n)" /></div>
    <div v-show="active === 'parents'" class="uc__pane"><ParentManageView @total="(n: number) => (counts.parents = n)" /></div>
    <div v-show="active === 'admins'" class="uc__pane"><AdminManageView @total="(n: number) => (counts.admins = n)" /></div>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import StudentManageView from '@/views/students/StudentManageView.vue'
import ParentManageView from '@/views/students/ParentManageView.vue'
import AdminManageView from '@/views/students/AdminManageView.vue'

type TabKey = 'students' | 'parents' | 'admins'
const TABS: { key: TabKey; label: string; icon: string }[] = [
  { key: 'students', label: '学生', icon: 'M4.26 10.147a60.436 60.436 0 00-.491 6.347A48.627 48.627 0 0112 20.904a48.627 48.627 0 018.232-4.41 60.46 60.46 0 00-.491-6.347m-15.482 0a50.57 50.57 0 00-2.658-.813A59.905 59.905 0 0112 3.493a59.902 59.902 0 0110.399 5.84c-.896.248-1.783.52-2.658.814m-15.482 0A50.697 50.697 0 0112 13.489a50.702 50.702 0 017.74-3.342' },
  { key: 'parents', label: '家长', icon: 'M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z' },
  { key: 'admins', label: '管理员', icon: 'M9 12.75L11.25 15 15 9.75m-3-7.036A11.959 11.959 0 013.598 6 11.99 11.99 0 003 9.749c0 5.592 3.824 10.29 9 11.623 5.176-1.332 9-6.03 9-11.622 0-1.31-.21-2.571-.598-3.751h-.152c-3.196 0-6.1-1.248-8.25-3.285z' },
]
const HINT: Record<TabKey, string> = {
  students: '查看学生的五力画像、预警和 AI 助教提示词',
  parents: '查看家长绑定的学生，必要时解绑',
  admins: '管理后台账号：启用 / 停用、重置密码',
}

const route = useRoute()
const router = useRouter()
const counts = reactive<Partial<Record<TabKey, number>>>({})
const active = computed<TabKey>(() => (TABS.some((t) => t.key === route.query.tab) ? (route.query.tab as TabKey) : 'students'))
const go = (k: TabKey) => { if (k !== active.value) router.replace({ path: '/users', query: { tab: k } }) }
</script>

<style scoped>
.uc { gap: 15px; }
.uc__tabs {
  display: flex; align-items: center; gap: 2px; flex-shrink: 0; padding: 0 10px;
  border-radius: 4px !important; box-shadow: none !important; border: 1px solid rgba(96, 141, 248, 0.15) !important;
}
.uc__tab {
  position: relative; display: inline-flex; align-items: center; gap: 8px; height: 46px; padding: 0 16px;
  border: 0; background: transparent; font: inherit; font-size: 13.5px; color: var(--text-3); cursor: pointer; white-space: nowrap;
}
.uc__tab:hover { color: var(--text-1); }
.uc__tab.on { font-weight: 600; color: var(--text-1); }
.uc__tab.on .uc__ic { color: var(--indigo); }
.uc__tab.on::after { content: ''; position: absolute; left: 12px; right: 12px; bottom: -1px; height: 2px; border-radius: 2px; background: linear-gradient(90deg, #5e8df9, #7a6cf7); }
.uc__n { min-width: 22px; padding: 0 6px; border-radius: 10px; font-size: 11.5px; font-weight: 700; line-height: 18px; text-align: center; color: var(--text-2); background: color-mix(in srgb, var(--text-3) 20%, transparent); }
.uc__tab.on .uc__n { color: #fff; background: var(--indigo); }
.uc__hint { margin-left: auto; padding-right: 8px; font-size: 12.5px; color: var(--text-3); }
.uc__pane { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.uc__pane > :deep(.page-root) { padding: 0; overflow: visible; }
</style>
