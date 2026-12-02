import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { CurrentUser, LoginPayload, RegisterPayload } from '@/types/api'
import { getMe, login as loginApi, logout as logoutApi, register as registerApi } from '@/api'
import { clearToken, getToken, setToken } from '@/utils/token'

/**
 * 登录态与当前用户资料。
 *
 * 鉴权：登录拿 `data.token` → sessionStorage → 请求层统一加 `Authorization: Bearer`。
 * store 只保存页面展示需要的用户字段，令牌在 utils/token.ts。
 */
export const useUserStore = defineStore('user', () => {
  const user = ref<CurrentUser | null>(null)
  const loading = ref(false)
  /** 已尝试过恢复登录态，避免每次路由跳转都请求 /users/me */
  const restored = ref(false)

  const isLoggedIn = computed(() => user.value !== null)
  /** 后端 role 有三个值：user / admin / super_admin，后台入口两个都放行 */
  const isAdmin = computed(() => user.value?.role === 'admin' || user.value?.role === 'super_admin')
  /** 是否已完成校内认证（徽章用） */
  const isVerified = computed(() => user.value?.verifiedStatus === 'verified')
  /** 默认发布校区取自个人资料，可在发布页临时改 */
  const defaultCampusId = computed(() => user.value?.campusId ?? null)

  async function fetchMe() {
    loading.value = true
    try {
      user.value = await getMe()
    } catch (e) {
      // token 过期 / 被后端判无效：清掉本地令牌，交给页面跳登录
      user.value = null
      clearToken()
      throw e
    } finally {
      loading.value = false
      restored.value = true
    }
  }

  /**
   * 刷新页面后恢复登录态。
   * 只有本地还有 token 才去问 /users/me —— 游客不请求，
   * 否则 401 会把正在逛集市的游客直接弹到登录页。
   */
  async function restore() {
    if (restored.value || user.value) return
    if (!getToken()) {
      restored.value = true
      return
    }
    // 恢复失败（token 过期）不抛给守卫：静默变游客，需要登录的页面自然会跳登录页
    await fetchMe().catch(() => undefined)
  }

  /** 登录：契约只承诺 token，没带 user 就再查一次 /users/me */
  async function login(payload: LoginPayload) {
    const res = await loginApi(payload)
    setToken(res.token)
    if (res.user) {
      user.value = res.user
      restored.value = true
    } else {
      await fetchMe()
    }
    return user.value
  }

  /** 注册：契约不返 token，注册成功由页面切回登录；这里只负责转发，不改登录态 */
  async function register(payload: RegisterPayload) {
    await registerApi(payload)
  }

  async function logout() {
    await logoutApi().catch(() => undefined)
    clear()
  }

  /** 401 时由 request 层回调，清空本地登录态 */
  function clear() {
    clearToken()
    user.value = null
    restored.value = true
  }

  return {
    user,
    loading,
    isLoggedIn,
    isAdmin,
    isVerified,
    defaultCampusId,
    fetchMe,
    restore,
    login,
    register,
    logout,
    clear,
  }
})
