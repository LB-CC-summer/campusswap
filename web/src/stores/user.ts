import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { CurrentUser } from '@/types/api'
import { getMe, login as loginApi, logout as logoutApi } from '@/api'

/** 登录态与当前用户资料；令牌存于 httpOnly Cookie，此 store 只保存展示所需字段 */
export const useUserStore = defineStore('user', () => {
  const user = ref<CurrentUser | null>(null)
  const loading = ref(false)

  const isLoggedIn = computed(() => user.value !== null)
  const isAdmin = computed(() => user.value?.role === 'admin')
  /** 默认发布校区取自个人资料，可在发布页临时改 */
  const defaultCampusId = computed(() => user.value?.campusId ?? null)

  async function fetchMe() {
    loading.value = true
    try {
      user.value = await getMe()
    } catch {
      user.value = null
    } finally {
      loading.value = false
    }
  }

  async function login(account: string, password: string) {
    user.value = await loginApi({ account, password })
  }

  async function logout() {
    await logoutApi().catch(() => undefined)
    user.value = null
  }

  /** 401 时由 request 层回调，清空本地登录态 */
  function clear() {
    user.value = null
  }

  return { user, loading, isLoggedIn, isAdmin, defaultCampusId, fetchMe, login, logout, clear }
})
