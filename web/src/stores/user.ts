import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { CurrentUser, LoginPayload, RegisterPayload } from '@/types/api'
import { getMe, login as loginApi, logout as logoutApi, register as registerApi } from '@/api'
import { clearToken, hasSession, markAuthed, setToken } from '@/utils/token'

/**
 * 登录态与当前用户资料。
 *
 * 令牌不放在这里：Bearer 走 sessionStorage（utils/token.ts），
 * httpOnly Cookie 走浏览器，store 只保存页面展示需要的字段。
 */
export const useUserStore = defineStore('user', () => {
  const user = ref<CurrentUser | null>(null)
  const loading = ref(false)
  /** 已尝试过恢复登录态（避免每次路由跳转都请求 /users/me） */
  const restored = ref(false)

  const isLoggedIn = computed(() => user.value !== null)
  const isAdmin = computed(() => user.value?.role === 'admin')
  /** 默认发布校区取自个人资料，可在发布页临时改 */
  const defaultCampusId = computed(() => user.value?.campusId ?? null)

  function applyAuth(token: string | null, next: CurrentUser) {
    setToken(token)
    markAuthed(true)
    user.value = next
    restored.value = true
  }

  async function fetchMe() {
    loading.value = true
    try {
      user.value = await getMe()
    } catch {
      user.value = null
      clearToken()
      markAuthed(false)
    } finally {
      loading.value = false
      restored.value = true
    }
  }

  /**
   * 刷新页面后恢复登录态。
   * 只有「本会话登录过」才去问 /users/me —— 游客不请求，
   * 否则 401 会把正在逛集市的游客直接弹到登录页。
   */
  async function restore() {
    if (restored.value || user.value) return
    if (!hasSession()) {
      restored.value = true
      return
    }
    await fetchMe()
  }

  async function login(payload: LoginPayload) {
    const res = await loginApi(payload)
    applyAuth(res.token, res.user)
    return res.user
  }

  async function register(payload: RegisterPayload) {
    const res = await registerApi(payload)
    applyAuth(res.token, res.user)
    return res.user
  }

  async function logout() {
    await logoutApi().catch(() => undefined)
    clear()
  }

  /** 401 时由 request 层回调，清空本地登录态 */
  function clear() {
    clearToken()
    markAuthed(false)
    user.value = null
    restored.value = true
  }

  return {
    user,
    loading,
    isLoggedIn,
    isAdmin,
    defaultCampusId,
    fetchMe,
    restore,
    login,
    register,
    logout,
    clear,
  }
})
