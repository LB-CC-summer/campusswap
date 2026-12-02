/**
 * 登录令牌存取。
 *
 * 契约：登录返回 `data.token`，后续请求一律 `Authorization: Bearer <token>`。
 * 没有 Cookie 会话，所以「存不存得住」直接决定登录能不能维持。
 *
 * 为什么用 sessionStorage 而不是 localStorage：
 * localStorage 一直留到手动清，XSS 一旦注入就能长期窃取；关标签页即销毁更安全。
 * 代价是新开标签页要重新登录，校内二手场景可接受。
 */
const KEY = 'cs.token'

export function getToken(): string | null {
  try {
    return sessionStorage.getItem(KEY)
  } catch {
    // 隐私模式等禁用存储的情况：拿不到就是未登录，页面会正常跳登录页
    return null
  }
}

export function setToken(token: string) {
  try {
    sessionStorage.setItem(KEY, token)
  } catch {
    /* 存不了就只能本次会话内有效，不阻断使用 */
  }
}

export function clearToken() {
  try {
    sessionStorage.removeItem(KEY)
  } catch {
    /* 忽略 */
  }
}
