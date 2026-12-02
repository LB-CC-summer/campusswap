<script setup lang="ts">
import { computed } from 'vue'
import { useUserStore } from '@/stores/user'
import { useCampusStore } from '@/stores/campus'
import { useCompareStore } from '@/stores/compare'

const user = useUserStore()
const campus = useCampusStore()
const compare = useCompareStore()

// 后端 /users/me 不返回校区名，按 campusId 反查字典（AC-17 同一套数据源）
const campusName = computed(() => campus.nameOf(user.user?.campusId))

const stats = computed(() => [
  { label: '我的发布', value: 5, to: 'me-products' },
  { label: '我的收藏', value: 12, to: 'me-favorites' },
  { label: '买入交易', value: 1, to: 'trades' },
  { label: '卖出交易', value: 1, to: 'trades' },
])

const menu: { label: string; to: string; extra?: () => string }[] = [
  { label: '我的收藏', to: 'me-favorites' },
  { label: '我的求购', to: 'me-needs' },
  { label: '对比清单', to: 'compare', extra: () => `${compare.count} 件` },
  { label: '安全提示与防诈骗', to: 'safety' },
]
</script>

<template>
  <div class="page">
    <section class="profile card">
      <img v-if="user.user?.avatarUrl" class="profile__avatar" :src="user.user.avatarUrl ?? ''" alt="" />
      <div>
        <p class="profile__name">{{ user.user?.nickname ?? '未登录' }}</p>
        <p class="profile__sub muted">
          {{ campusName }} · 广东工业大学
          <span v-if="user.isVerified" class="tag tag--sale">已认证</span>
        </p>
      </div>
      <router-link v-if="!user.isLoggedIn" class="btn btn--primary btn--sm" :to="{ name: 'login' }">登录</router-link>
    </section>

    <section class="stats card">
      <router-link v-for="s in stats" :key="s.label" class="stats__item" :to="{ name: s.to }">
        <span class="stats__num">{{ s.value }}</span>
        <span class="stats__label">{{ s.label }}</span>
      </router-link>
    </section>

    <section class="menu card">
      <router-link v-for="m in menu" :key="m.label" class="menu__row" :to="{ name: m.to }">
        <span>{{ m.label }}</span>
        <span class="menu__right">
          <em v-if="m.extra" class="muted">{{ m.extra() }}</em>
          <span class="menu__arrow">›</span>
        </span>
      </router-link>
    </section>

    <button v-if="user.isLoggedIn" class="btn btn--ghost btn--block logout" type="button" @click="user.logout()">
      退出登录
    </button>
  </div>
</template>

<style scoped>
.profile {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px;
}

.profile__avatar {
  width: 52px;
  height: 52px;
  border-radius: 50%;
  object-fit: cover;
}

.profile__name {
  margin: 0;
  font-size: 17px;
  font-weight: 500;
}

.profile__sub {
  margin: 2px 0 0;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.profile .btn {
  margin-left: auto;
}

.stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  margin-top: 12px;
  padding: 14px 0;
}

.stats__item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  border-right: 1px solid var(--color-border);
}

.stats__item:last-child {
  border-right: 0;
}

.stats__num {
  font-size: 18px;
  font-weight: 500;
}

.stats__label {
  font-size: 11px;
  color: var(--color-text-3);
}

.menu {
  margin-top: 12px;
  padding: 4px 0;
}

.menu__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 13px 16px;
  font-size: 14px;
  border-bottom: 1px solid var(--color-border);
}

.menu__row:last-child {
  border-bottom: 0;
}

.menu__right {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}

.menu__right em {
  font-style: normal;
}

.menu__arrow {
  color: var(--color-text-3);
  font-size: 16px;
}

.logout {
  margin-top: 16px;
  color: var(--color-text-2);
}
</style>
