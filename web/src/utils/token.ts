/**
 * 登录令牌存取。
 *
 * 为什么用 sessionStorage 而不是 localStorage：
 * - localStorage 在页面一直开着，XSS 一旦注入就能长期窃取；close 标签页即销毁更安全。
 * - 代价是「新开标签页要重新登录」，校内二手场景可接受。
 *
 * 为什么保留 token 为 null 的可能：
 * 契约 v1.3 写的是 Bearer JWT，但后端也可能改用 httpOnly Cookie（浏览器自动携带、
 * JS 读不到，更安全）。所以这里只是「有就带上」，没有就走 Cookie，两种都能跑。
 * 等柯燕纯定稿后，只留一种，删掉另一个分支即可。
 */
const KEY = 'cs.token'
/** 会话标记：不存敏感信息，只用于判断「刷新后要不要去问 /users/me」 */
const HINT = 'cs.authed'

export function getToken(): string | null {
  try {
    return sessionStorage.getItem(KEY)
  } catch {
    // 隐私模式 / 禁用存储时降级为无 token（退回 Cookie 鉴权）
    return null
  }
}

export function setToken(token: string | null | undefined) {
  try {
    if (token) sessionStorage.setItem(KEY, token)
    else sessionStorage.removeItem(KEY)
  } catch {
    /* 忽略：存不了就退回 Cookie */
  }
}

export function clearToken() {
  setToken(null)
}

/**
 * 标记「本会话登录过」。
 * 后端若用 httpOnly Cookie，JS 读不到 token，只能靠这个标记决定刷新后是否请求 /users/me；
 * 不请求的话，刷新页面就会把已登录用户当游客，发布页立刻被踢回登录页。
 */
export function markAuthed(on: boolean) {
  try {
    if (on) sessionStorage.setItem(HINT, '1')
    else sessionStorage.removeItem(HINT)
  } catch {
    /* 忽略 */
  }
}

export function hasSession(): boolean {
  if (getToken()) return true
  try {
    return sessionStorage.getItem(HINT) === '1'
  } catch {
    return false
  }
}
