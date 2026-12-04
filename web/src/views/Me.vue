<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { useCampusStore } from '@/stores/campus'

/**
 * 「我的」页
 * -----------------------------------------------------------------------------
 * 本期唯一的实际用途：**退出登录**。
 * 演示现场要换账号（比如试注册、看游客态），没有入口就只能清缓存或开无痕，
 * 所以这一页虽然不在 PM 的页面清单里，但退出登录这个动作必须能走通。
 *
 * 原来这里有「统计四格（发布 5 / 收藏 12 / 买 1 / 卖 1）」和四项菜单，
 * 全部指向不存在的路由，数字也是写死的。本期既然不做这些页面，
 * 就不该摆出来——点进去 404 或者看到假数字，比没有入口更糟。
 */
const user = useUserStore()
const campus = useCampusStore()
const router = useRouter()

// 后端 /users/me 不返回校区名，按 campusId 反查字典（AC-17 同一套数据源）
const campusName = computed(() => campus.nameOf(user.user?.campusId))

async function handleLogout() {
  await user.logout()
  // 退出后停在原页会变成一个「未登录的个人中心」，直接回登录页更符合预期
  router.replace({ name: 'login' })
}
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

    <p class="hint">
      本期只开放<b>集市、找物、发布</b>三个入口。我的发布、我的收藏、交易记录与安全提示，将在 beta 阶段接入。
    </p>

    <button v-if="user.isLoggedIn" class="btn btn--ghost btn--block logout" type="button" @click="handleLogout">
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

.hint {
  margin: var(--space-12) 0 0;
  padding: var(--space-12) var(--space-16);
  border-radius: var(--radius-md);
  background: var(--color-surface-subtle);
  color: var(--color-text-3);
  font-size: var(--font-size-sm);
  line-height: var(--leading-normal);
}

.hint b {
  font-weight: var(--font-weight-medium);
  color: var(--color-text-2);
}

.logout {
  margin-top: 16px;
  color: var(--color-text-2);
}
</style>
