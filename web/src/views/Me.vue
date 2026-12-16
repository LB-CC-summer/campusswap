<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { useCampusStore } from '@/stores/campus'

/**
 * 「我的」页
 * -----------------------------------------------------------------------------
 * W-4（12/16 范围裁决）：底部第四个 tab 加「我的」；原来那句「我的发布、我的收藏、
 * 交易记录与安全提示，将在 beta 阶段接入」整句删掉——beta 自己说「将在 beta 接入」，
 * 是页面对自己的一句欠条，不留。
 *
 * 当前页面是账号信息、安全提示入口（W-3）与退出登录；W-1（我的发布）/
 * W-2（我的收藏）按 scope-decisions 的排期再往这页加。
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

    <!-- W-3：安全提示静态页入口（原来 /safety 重定向回首页，点开没内容） -->
    <router-link class="menu card" :to="{ name: 'safety' }">
      <span>安全提示</span>
      <span class="menu__chev">›</span>
    </router-link>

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

.menu {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 16px;
  padding: 14px 16px;
  font-size: 14px;
  color: var(--color-text-1);
  text-decoration: none;
}

.menu__chev {
  color: var(--color-text-4);
}

.logout {
  margin-top: 16px;
  color: var(--color-text-2);
}
</style>
