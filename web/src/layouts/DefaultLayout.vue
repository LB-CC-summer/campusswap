<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'

/**
 * 窄屏单列外壳：≤480px 时铺满，更宽时居中显示（不做桌面多列布局）。
 * 版式对齐 CampusS-11 的 375 宽手机稿，演示时用 375 视口。
 */
const route = useRoute()
const router = useRouter()
const user = useUserStore()

// 第四个 tab「我的」：W-4 范围决定（scope-decisions 12/16），加入口后删掉 Me.vue 里的欠条
const tabs = [
  { name: 'market', label: '集市', icon: '▤' },
  { name: 'agent', label: '找物', icon: '◎' },
  { name: 'publish', label: '发布', icon: '＋' },
  { name: 'me', label: '我的', icon: '◉' },
] as const

const activeTab = computed(() => {
  const n = String(route.name ?? '')
  if (n === 'agent') return 'agent'
  if (n === 'publish') return 'publish'
  // 我的发布 / 我的收藏 / 安全提示都从「我的」进入，底部仍高亮「我的」
  if (n === 'me' || n === 'my-publish' || n === 'my-favorites' || n === 'safety') return 'me'
  return 'market'
})

function go(name: string) {
  if (activeTab.value === name) return
  router.push({ name })
}
</script>

<template>
  <div class="layout">
    <header class="header">
      <router-link to="/" class="brand">
        <span class="brand__mark">校</span>
        <span class="brand__text">校易集</span>
      </router-link>
      <div class="header__right">
        <router-link v-if="!user.isLoggedIn" :to="{ name: 'login' }" class="header__link">登录</router-link>
        <!-- 昵称也点进「我的」；W-4 起底部第四个 tab 也是「我的」 -->
        <router-link v-else :to="{ name: 'me' }" class="header__user" title="我的账号">
          {{ user.user?.nickname }}<span class="header__chev">›</span>
        </router-link>
      </div>
    </header>

    <main class="main">
      <router-view />
    </main>

    <nav class="tabbar">
      <button
        v-for="t in tabs"
        :key="t.name"
        class="tabbar__item"
        :class="{ 'is-active': activeTab === t.name }"
        type="button"
        @click="go(t.name)"
      >
        <span class="tabbar__icon">{{ t.icon }}</span>
        <span class="tabbar__label">{{ t.label }}</span>
      </button>
    </nav>
  </div>
</template>

<style scoped>
.layout {
  min-height: 100%;
  max-width: var(--layout-max-width);
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  background: var(--color-bg-page);
  /* 桌面居中时给一点边界感；窄屏下这两条不生效 */
  box-shadow: 0 0 0 1px var(--color-border-subtle);
}

.header {
  position: sticky;
  top: 0;
  z-index: var(--z-nav);
  height: var(--header-h);
  padding: var(--padding-nav);
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--space-8);
}

.brand__mark {
  width: 26px;
  height: 26px;
  border-radius: var(--radius-sm);
  background: var(--color-primary);
  color: var(--color-on-primary);
  display: grid;
  place-items: center;
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-bold);
}

.brand__text {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-1);
}

.header__right {
  display: flex;
  align-items: center;
  gap: var(--space-12);
}

.header__link {
  font-size: var(--font-size-md);
  color: var(--color-primary);
}

.header__user {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: var(--font-size-md);
  color: var(--color-text-2);
}

.header__chev {
  color: var(--color-text-3);
}

.main {
  flex: 1;
}

.tabbar {
  position: sticky;
  bottom: 0;
  z-index: var(--z-nav);
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  height: calc(var(--tabbar-h) + env(safe-area-inset-bottom));
  padding-bottom: env(safe-area-inset-bottom);
  background: var(--color-surface);
  border-top: 1px solid var(--color-border);
}

.tabbar__item {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  border: 0;
  background: none;
  color: var(--color-text-3);
  font-size: var(--font-size-2xs);
  cursor: pointer;
}

.tabbar__item.is-active {
  color: var(--color-primary);
}

.tabbar__icon {
  font-size: var(--font-size-xl);
  line-height: 1;
}
</style>
