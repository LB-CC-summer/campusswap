/**
 * 业务接口集合（视图层唯一的数据入口）
 * 字段与错误结构按《核心接口设计说明书》v1.6（冻结版）。
 *
 * 开发环境默认走本地 Mock（后端未就绪也能开发）；
 * 想连真实后端时在 .env.local 写 VITE_USE_MOCK=0。
 */
import { request, toPaged, ApiError } from './request'
import { ApiCode, AuthBizCode } from '@/types/api'
import type {
  AgentReply,
  AuthResult,
  Campus,
  Category,
  ChatMessage,
  Conversation,
  CurrentUser,
  LoginPayload,
  Paged,
  ProductDetail,
  ProductListItem,
  ProductQuery,
  RegisterPayload,
  Trade,
  TradeApplyResult,
} from '@/types/api'
import {
  mockAccounts,
  mockCampuses,
  mockCategories,
  mockConversations,
  mockMe,
  mockMessages,
  mockAgentReply,
  mockProducts,
  mockTrades,
  toListItem,
} from '@/mock/data'

/** 生产构建默认走真实接口，避免误把 Mock 发上线 */
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK !== '0'

const delay = <T>(value: T, ms = 260): Promise<T> =>
  new Promise((resolve) => setTimeout(() => resolve(value), ms))

/** 智能发布草稿（AC-07） */
export interface ListingDraft {
  draftId: string
  title: string
  price: number
  campusName: string
  deliveryModes: ('meetup' | 'mail')[]
  description: string
  /** 智能体没拿到、需要卖家补的字段；前端以「未填写」高亮，不自动补全 */
  missingFields: string[]
  followUpQuestions: string[]
}

/* ------------------------------- 校区 ------------------------------- */

/** AC-17：校区选项全部来自此接口，前端不硬编码 */
export function getCampuses(): Promise<Campus[]> {
  if (USE_MOCK)
    return delay(mockCampuses.filter((c) => c.enabled).sort((a, b) => a.sortNo - b.sortNo))
  return request<Campus[]>({ url: '/campuses', method: 'GET' })
}

export function getCategories(): Promise<Category[]> {
  if (USE_MOCK) return delay(mockCategories)
  return request<Category[]>({ url: '/categories', method: 'GET' })
}

/* ------------------------------- 账号 ------------------------------- */

/**
 * 登录 / 注册响应归一化。
 * 后端可能返回 `{token, user}`（Bearer），也可能只返回 user（Cookie 会话），
 * 这里统一成 `AuthResult`，页面只认一种结构。
 */
function normalizeAuth(raw: unknown): AuthResult {
  const d = (raw ?? {}) as { token?: string; accessToken?: string; user?: CurrentUser }
  const user = d.user ?? (raw as CurrentUser)
  const token = d.token ?? d.accessToken ?? null
  return { token, user }
}

export function getMe(): Promise<CurrentUser> {
  if (USE_MOCK) return delay(mockMe)
  return request<CurrentUser>({ url: '/users/me', method: 'GET' })
}

/** F01 登录：账号支持学号邮箱或 10 位学号 */
export function login(payload: LoginPayload): Promise<AuthResult> {
  if (USE_MOCK) {
    const account = payload.account.trim().toLowerCase()
    const hit = mockAccounts.find((a) => a.account.toLowerCase() === account)
    // 文案统一（不告诉攻击者「账号存在但密码错」），细因放在 bizCode 里给前端区分提示
    if (!hit)
      return Promise.reject(new ApiError(ApiCode.UNAUTHORIZED, '账号或密码错误', AuthBizCode.ACCOUNT_NOT_FOUND))
    if (hit.password !== payload.password)
      return Promise.reject(new ApiError(ApiCode.UNAUTHORIZED, '账号或密码错误', AuthBizCode.PASSWORD_WRONG))
    return delay({ token: `mock.${Date.now()}`, user: hit.user }, 420)
  }
  return request<unknown>({ url: '/auth/login', method: 'POST', data: payload }).then(normalizeAuth)
}

/** F01 注册：注册即登录，返回与登录一致，页面不用分两套逻辑 */
export function register(payload: RegisterPayload): Promise<AuthResult> {
  if (USE_MOCK) {
    const account = payload.account.trim().toLowerCase()
    if (mockAccounts.some((a) => a.account.toLowerCase() === account))
      return Promise.reject(new ApiError(ApiCode.CONFLICT, '该学号邮箱已注册，请直接登录', AuthBizCode.ACCOUNT_EXISTS))
    const campus = mockCampuses.find((c) => c.id === payload.campusId && c.enabled)
    if (!campus)
      return Promise.reject(new ApiError(ApiCode.UNPROCESSABLE, '所选校区不可用，请刷新后重选', AuthBizCode.CAMPUS_DISABLED))

    const user: CurrentUser = {
      id: mockAccounts.length + 1,
      nickname: payload.nickname.trim(),
      avatarUrl: null,
      campusId: campus.id,
      campusName: campus.name,
      // 邮箱域名是校内域名，视为已认证；真实环境由后端发认证邮件
      verified: /@(mail2\.)?gdut\.edu\.cn$/i.test(account),
      role: 'user',
      school: '广东工业大学',
    }
    mockAccounts.push({ account, password: payload.password, user })
    return delay({ token: `mock.${Date.now()}`, user }, 520)
  }
  return request<unknown>({ url: '/auth/register', method: 'POST', data: payload }).then(normalizeAuth)
}

export function logout(): Promise<void> {
  if (USE_MOCK) return delay(undefined)
  return request<void>({ url: '/auth/logout', method: 'POST' })
}

/* ------------------------------- 商品 ------------------------------- */

export function getProducts(query: ProductQuery): Promise<Paged<ProductListItem>> {
  if (USE_MOCK) {
    let rows = mockProducts.filter((p) => p.status === 'on_sale') // 列表只出在售
    if (query.campusId) rows = rows.filter((p) => p.campusId === query.campusId)
    if (query.categoryId) rows = rows.filter((p) => p.categoryId === query.categoryId)
    if (query.supportMail) rows = rows.filter((p) => p.supportMail)
    if (query.priceMax != null) rows = rows.filter((p) => Number(p.price) <= query.priceMax!)
    if (query.keyword) {
      const kw = query.keyword
      rows = rows.filter((p) => p.title.includes(kw) || (p.description ?? '').includes(kw))
    }
    const pageSize = query.pageSize ?? 20
    const items = rows.slice(0, pageSize).map(toListItem)
    return delay({ items, total: rows.length, page: 1, pageSize })
  }
  return request<unknown>({ url: '/products', method: 'GET', params: query }).then((raw) =>
    toPaged<ProductListItem>(raw),
  )
}

export function getProduct(id: number): Promise<ProductDetail> {
  if (USE_MOCK) {
    const found = mockProducts.find((p) => p.id === id)
    if (!found) return Promise.reject(new ApiError(ApiCode.NOT_FOUND, '商品不存在或已下架'))
    return delay(found)
  }
  return request<ProductDetail>({ url: `/products/${id}`, method: 'GET' })
}

export function createProduct(payload: Partial<ProductDetail>): Promise<ProductDetail> {
  if (USE_MOCK) return delay({ ...mockProducts[0], ...payload } as ProductDetail)
  return request<ProductDetail>({ url: '/products', method: 'POST', data: payload })
}

/** 智能发布：图片 + 一句话 → 追问 + 可编辑草稿（AC-07） */
export function createListingDraft(payload: { images: string[]; text: string }): Promise<ListingDraft> {
  if (USE_MOCK)
    return delay({
      draftId: 'd_mock_01',
      title: '宿舍台灯转让',
      price: 25,
      campusName: '东风路校区',
      deliveryModes: ['meetup'],
      description: '台灯可以正常使用，带电源线，底座有轻微划痕。',
      missingFields: ['是否支持邮寄'],
      followUpQuestions: ['能正常使用吗？', '带电源线吗？', '有没有明显损坏？'],
    })
  return request<ListingDraft>({ url: '/listing-drafts', method: 'POST', data: payload })
}

/* ------------------------------ 智能找物 ----------------------------- */

/**
 * 发送需求。首次不传 sessionId，续聊回传上一次的 sessionId（AC-04 多轮）。
 * 5xx / 超时会抛 isAgentUnavailable 的 ApiError；但后端降级成功时返回 200 + degraded=true。
 */
export function searchByAgent(
  query: string,
  sessionId?: string,
  page = 1,
  pageSize = 20,
): Promise<AgentReply> {
  if (USE_MOCK) return delay(mockAgentReply(query), 700)
  return request<AgentReply>({
    url: '/ai/search',
    method: 'POST',
    data: { query, sessionId: sessionId ?? null, page, pageSize },
  })
}

/* ------------------------------ 站内沟通 ----------------------------- */

export function getConversations(): Promise<Paged<Conversation>> {
  if (USE_MOCK)
    return delay({ items: mockConversations, total: mockConversations.length, page: 1, pageSize: 20 })
  return request<unknown>({ url: '/conversations', method: 'GET' }).then((raw) =>
    toPaged<Conversation>(raw),
  )
}

export function createConversation(productId: number): Promise<Conversation> {
  if (USE_MOCK) return delay(mockConversations[0])
  return request<Conversation>({ url: '/conversations', method: 'POST', data: { productId } })
}

/** 聊天记录：后端返回 { conversationId, list }，按 conversationId 取最近 50 条 */
export function getMessages(conversationId: number): Promise<Paged<ChatMessage>> {
  if (USE_MOCK) return delay({ items: mockMessages, total: mockMessages.length, page: 1, pageSize: 50 })
  return request<unknown>({
    url: '/message/list',
    method: 'GET',
    params: { conversationId },
  }).then((raw) => toPaged<ChatMessage>(raw))
}

export function applyContactExchange(conversationId: number): Promise<void> {
  if (USE_MOCK) return delay(undefined)
  return request<void>({ url: `/conversations/${conversationId}/contact-exchanges`, method: 'POST' })
}

export function acceptContactExchange(exchangeId: number): Promise<void> {
  if (USE_MOCK) return delay(undefined)
  return request<void>({ url: `/contact-exchanges/${exchangeId}/accept`, method: 'POST' })
}

export function revokeContactExchange(exchangeId: number): Promise<void> {
  if (USE_MOCK) return delay(undefined)
  return request<void>({ url: `/contact-exchanges/${exchangeId}`, method: 'DELETE' })
}

export function blockUser(userId: number): Promise<void> {
  if (USE_MOCK) return delay(undefined)
  return request<void>({ url: `/users/${userId}/block`, method: 'POST' })
}

/* ------------------------------ 交易 ------------------------------- */

export function getTrades(role: 'buyer' | 'seller'): Promise<Paged<Trade>> {
  if (USE_MOCK) {
    const items = role === 'buyer' ? mockTrades : mockTrades.slice().reverse()
    return delay({ items, total: items.length, page: 1, pageSize: 20 })
  }
  return request<unknown>({ url: '/trades', method: 'GET', params: { role } }).then((raw) =>
    toPaged<Trade>(raw),
  )
}

/**
 * 申请交易：v1.6 为「先到先得」，成功即返回 status=confirmed、productStatus=reserved。
 * 被抢 409 PRODUCT_LOCKED；自己重复提交 409 ORDER_DUPLICATED（AC-10）。
 */
export function applyTrade(productId: number): Promise<TradeApplyResult> {
  if (USE_MOCK) {
    return Promise.reject(new ApiError(ApiCode.CONFLICT, '手慢了，该商品已被预订', 'PRODUCT_LOCKED'))
  }
  return request<TradeApplyResult>({ url: '/trade/apply', method: 'POST', data: { productId } })
}

/** 成交后查看联系方式（v1.6 新增，仅交易双方、仅 confirmed 之后） */
export function getTradeContact(tradeId: number): Promise<{ phone: string }> {
  if (USE_MOCK) return delay({ phone: '138****1234' })
  return request<{ phone: string }>({ url: `/trade/contact/${tradeId}`, method: 'GET' })
}

export function completeTrade(tradeId: number): Promise<Trade> {
  if (USE_MOCK) return delay({ ...mockTrades[0], status: 'completed' } as Trade)
  return request<Trade>({ url: `/trades/${tradeId}/complete`, method: 'POST' })
}
