/**
 * 业务接口集合（视图层唯一的数据入口）
 * 字段与错误结构按《核心接口设计说明书》v1.6（冻结版）。
 *
 * 开发环境默认走本地 Mock（后端未就绪也能开发）；
 * 想连真实后端时在 .env.local 写 VITE_USE_MOCK=0。
 */
import { request, toPaged, ApiError } from './request'
import { getToken } from '@/utils/token'
import { ApiCode, AuthBizCode } from '@/types/api'
import type {
  AgentReply,
  AttributeValue,
  Campus,
  Category,
  ChatMessage,
  ConditionLevel,
  Conversation,
  CopyDraft,
  CurrentUser,
  LoginPayload,
  LoginResult,
  Paged,
  PricingSuggest,
  ProductDetail,
  ProductListItem,
  ProductQuery,
  RegisterPayload,
  ReportPayload,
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
import { mockCopyDraft, mockPricingSuggest } from '@/mock/beta'

/** 生产构建默认走真实接口，避免误把 Mock 发上线 */
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK !== '0'

const delay = <T>(value: T, ms = 260): Promise<T> =>
  new Promise((resolve) => setTimeout(() => resolve(value), ms))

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

/** 校内邮箱：学号@mail2.gdut.edu.cn（也接受 @gdut.edu.cn，研究生邮箱是后者） */
const SCHOOL_MAIL = /^[\w.+-]+@(mail2\.)?gdut\.edu\.cn$/i

export function getMe(): Promise<CurrentUser> {
  if (USE_MOCK) {
    // 与真实后端一致：没令牌就是 401，不能凭 Mock 把游客当成已登录
    if (!getToken()) return Promise.reject(new ApiError(ApiCode.UNAUTHORIZED, '未登录'))
    return delay(mockMe)
  }
  return request<CurrentUser>({ url: '/users/me', method: 'GET' })
}

/**
 * F01 登录。契约：`data.token`，之后所有请求带 `Authorization: Bearer <token>`。
 * 失败统一 401 `UNAUTHORIZED`，前端只有一句「账号或密码错误」，不做账号枚举。
 */
export function login(payload: LoginPayload): Promise<LoginResult> {
  if (USE_MOCK) {
    const account = payload.account.trim().toLowerCase()
    const hit = mockAccounts.find((a) => a.account.toLowerCase() === account)
    if (!hit || hit.password !== payload.password)
      return Promise.reject(new ApiError(ApiCode.UNAUTHORIZED, '账号或密码错误', AuthBizCode.UNAUTHORIZED))
    if (hit.disabled)
      return Promise.reject(new ApiError(ApiCode.FORBIDDEN, '该账号已被禁用，请联系管理员', AuthBizCode.ACCOUNT_DISABLED))
    return delay({ token: `mock.${Date.now()}`, user: hit.user }, 420)
  }
  return request<LoginResult>({ url: '/auth/login', method: 'POST', data: payload })
}

/**
 * F01 注册。契约：成功**不返回 token**，页面收到成功后切回登录态让用户登录一次。
 * 这样注册与登录只有一条发令牌的路径，少一处漏改的地方。
 */
export function register(payload: RegisterPayload): Promise<void> {
  if (USE_MOCK) {
    const account = payload.account.trim().toLowerCase()
    if (!SCHOOL_MAIL.test(account) || payload.password.length < 8 || !payload.nickname.trim())
      return Promise.reject(new ApiError(ApiCode.BAD_REQUEST, '填写内容不符合要求', AuthBizCode.INVALID_PARAM))
    if (mockAccounts.some((a) => a.account.toLowerCase() === account))
      return Promise.reject(new ApiError(ApiCode.CONFLICT, '该邮箱已注册，请直接登录', AuthBizCode.ACCOUNT_EXISTS))
    const campus = mockCampuses.find((c) => c.id === payload.campusId && c.enabled)
    if (!campus)
      return Promise.reject(new ApiError(ApiCode.BAD_REQUEST, '所选校区不可用', AuthBizCode.CAMPUS_DISABLED))

    mockAccounts.push({
      account,
      password: payload.password,
      user: {
        userId: mockAccounts.length + 1,
        email: account,
        nickname: payload.nickname.trim(),
        avatarUrl: null,
        campusId: campus.id,
        role: 'user',
        // 与后端一致：注册后是未认证（verified_status 默认 none），认证由后续流程完成
        verifiedStatus: 'none',
        allowContact: true,
      },
    })
    return delay(undefined, 520)
  }
  return request<void>({ url: '/auth/register', method: 'POST', data: payload })
}

export function logout(): Promise<void> {
  if (USE_MOCK) return delay(undefined)
  return request<void>({ url: '/auth/logout', method: 'POST' })
}

/* ------------------------------- 商品 ------------------------------- */

export function getProducts(query: ProductQuery): Promise<Paged<ProductListItem>> {
  if (USE_MOCK) {
    // 集市列表：在售 + 已预订（保留已预订是为了让卡片能展示「已预订」角标；
    // 契约若最终只返在售，这里删一半即可）
    let rows = mockProducts.filter((p) => p.status === 'on_sale' || p.status === 'reserved')
    if (query.campusId) rows = rows.filter((p) => p.campusId === query.campusId)
    /*
     * 类目筛选口径（12/04 后端确认，前后端一致）：
     *   传父类 → 展开成「自身 + 所有直接子类」，如 categoryId=1（数码）→ 1 / 6 / 7
     *   传叶子 → 精确匹配，如 categoryId=6（电脑外设）只出 6
     *   不传   → 不限类目
     *
     * 商品都挂在叶子类目上，所以少了「带子类」这一步，选一级必然是 0 件。
     * 后端（products 模块，赖声雄）按同一口径改 `list_products`，前端逻辑不用动。
     */
    if (query.categoryId) {
      const cid = query.categoryId
      const ids = new Set<number>([
        cid,
        ...mockCategories.filter((c) => c.parentId === cid).map((c) => c.id),
      ])
      rows = rows.filter((p) => ids.has(p.categoryId))
    }
    if (query.supportMail) rows = rows.filter((p) => p.supportMail)
    if (query.priceMax != null) rows = rows.filter((p) => Number(p.price) <= query.priceMax!)
    if (query.keyword) {
      const kw = query.keyword.trim().toLowerCase()
      rows = rows.filter(
        (p) =>
          p.title.toLowerCase().includes(kw) || (p.description ?? '').toLowerCase().includes(kw),
      )
    }
    // 排序口径与契约一致：latest / price_asc / price_desc / popular
    const sort = query.sort ?? 'latest'
    rows = rows.sort((a, b) => {
      if (sort === 'price_asc') return Number(a.price) - Number(b.price)
      if (sort === 'price_desc') return Number(b.price) - Number(a.price)
      if (sort === 'popular') return (b.viewCount ?? 0) - (a.viewCount ?? 0)
      return new Date(b.publishedAt ?? 0).getTime() - new Date(a.publishedAt ?? 0).getTime()
    })

    const page = query.page ?? 1
    const pageSize = query.pageSize ?? 20
    const start = (page - 1) * pageSize
    const items = rows.slice(start, start + pageSize).map(toListItem)
    return delay({ items, total: rows.length, page, pageSize })
  }
  return request<unknown>({ url: '/products', method: 'GET', params: query }).then((raw) =>
    toPaged<ProductListItem>(raw),
  )
}

/**
 * 我的发布（W-1）：当前登录用户自己的商品（含草稿、在售），按更新时间倒序。
 * 后端入口 `GET /api/products/mine`（PR #21，777555a）；未登录 401。
 */
export function getMyProducts(
  query: { page?: number; pageSize?: number; status?: string } = {},
): Promise<Paged<ProductListItem>> {
  if (USE_MOCK) {
    if (!getToken()) return Promise.reject(new ApiError(ApiCode.UNAUTHORIZED, '未登录'))
    // S-1：与线上一致，只返回草稿与在售（下架后不再出现）
    const rows = mockProducts.filter(
      (p) => p.isOwner && (p.status === 'draft' || p.status === 'on_sale'),
    )
    const page = query.page ?? 1
    const pageSize = query.pageSize ?? 20
    const start = (page - 1) * pageSize
    return delay({
      items: rows.slice(start, start + pageSize).map(toListItem),
      total: rows.length,
      page,
      pageSize,
    })
  }
  return request<unknown>({ url: '/products/mine', method: 'GET', params: query }).then((raw) =>
    toPaged<ProductListItem>(raw),
  )
}

/**
 * 下架商品：`PATCH /products/{id}` 传 `{ status: 'removed' }`。
 * 后端仅允许卖家本人、仅在售（`on_sale`）商品下架，且 `removed` 不可逆（PR #26 分支）。
 * 下架后 `GET /products/mine` 不再返回它（S-1 只回 draft / on_sale）。
 */
export function delistProduct(productId: number): Promise<void> {
  if (USE_MOCK) {
    if (!getToken()) return Promise.reject(new ApiError(ApiCode.UNAUTHORIZED, '未登录'))
    const found = mockProducts.find((p) => p.id === productId)
    if (!found) return Promise.reject(new ApiError(ApiCode.NOT_FOUND, '商品不存在'))
    if (!found.isOwner) return Promise.reject(new ApiError(ApiCode.FORBIDDEN, '无权修改他人发布的商品'))
    if (found.status !== 'on_sale')
      return Promise.reject(new ApiError(ApiCode.CONFLICT, '只有在售商品可以下架'))
    found.status = 'removed'
    return delay(undefined, 300)
  }
  return request<unknown>({
    url: `/products/${productId}`,
    method: 'PATCH',
    data: { status: 'removed' },
  }).then(() => undefined)
}

export function getProduct(id: number): Promise<ProductDetail> {
  if (USE_MOCK) {
    const found = mockProducts.find((p) => p.id === id)
    if (!found) return Promise.reject(new ApiError(ApiCode.NOT_FOUND, '商品不存在或已下架'))
    // isFavorited / isOwner 都由后端按当前用户算。Mock 用内存集合 + 登录态模拟，
    // 否则未登录点开自己的商品也会显示「这是我发布的商品」。
    const loggedIn = !!getToken()
    return delay({
      ...found,
      isFavorited: mockFavoriteIds.has(id),
      isOwner: found.isOwner && loggedIn,
    })
  }
  return request<ProductDetail>({ url: `/products/${id}`, method: 'GET' })
}

/* ------------------------------ 收藏 / 举报 ----------------------------- */

/**
 * 收藏：路径与请求体按契约，页面不直接拼 URL。
 *   POST   /favorites              body `{ productId }`
 *   DELETE /favorites/{productId}
 *   GET    /favorites              当前用户的收藏列表（商品卡字段）
 * 后端 PR #21（777555a）已合入，FAVORITE_READY 打开；Mock 用内存集合，刷新回到初始值。
 */
const FAVORITE_READY = true
/** 页面用它决定收藏入口是否可用（后端已上线，恒为 true） */
export const favoriteReady = USE_MOCK || FAVORITE_READY

const mockFavoriteIds = new Set<number>(
  mockProducts.filter((p) => p.isFavorited).map((p) => p.id),
)

export function addFavorite(productId: number): Promise<void> {
  if (USE_MOCK) {
    mockFavoriteIds.add(productId)
    return delay(undefined, 260)
  }
  return request<void>({ url: '/favorites', method: 'POST', data: { productId } })
}

export function removeFavorite(productId: number): Promise<void> {
  if (USE_MOCK) {
    mockFavoriteIds.delete(productId)
    return delay(undefined, 260)
  }
  return request<void>({ url: `/favorites/${productId}`, method: 'DELETE' })
}

/**
 * 我的收藏（W-2）：当前用户的收藏列表，字段同集市商品卡；未登录 401。
 */
export function getFavorites(
  query: { page?: number; pageSize?: number } = {},
): Promise<Paged<ProductListItem>> {
  if (USE_MOCK) {
    if (!getToken()) return Promise.reject(new ApiError(ApiCode.UNAUTHORIZED, '未登录'))
    const rows = mockProducts.filter((p) => mockFavoriteIds.has(p.id))
    const page = query.page ?? 1
    const pageSize = query.pageSize ?? 20
    const start = (page - 1) * pageSize
    return delay({
      items: rows.slice(start, start + pageSize).map(toListItem),
      total: rows.length,
      page,
      pageSize,
    })
  }
  return request<unknown>({ url: '/favorites', method: 'GET', params: query }).then((raw) =>
    toPaged<ProductListItem>(raw),
  )
}

/**
 * 举报：**本期不接**（不在清单里），真实模式同样不发请求。
 *
 * 现存口径与文档 03 对不上，接入前必须先统一，别照着现在的字段发：
 *   | 项     | 文档 03 / 库表                                   | 当前前端         |
 *   | 路径   | POST /api/report/create                          | /reports         |
 *   | 字段   | targetType / targetId / reason / evidence / conversationId | detail  |
 *   | 原因   | fake_info / prohibited / harassment / fraud / contact_leak / other | banned_item / price_fraud 两档不同 |
 * 真正做的时候改 ReportPayload、reportReasonText 和弹层五档，再把 REPORT_READY 打开。
 */
const REPORT_READY = false
export const reportReady = USE_MOCK || REPORT_READY

/**
 * 举报商品。「其他」必须写补充说明，否则后台无从处理——这条前端先挡，后端也要校验。
 */
export function createReport(payload: ReportPayload): Promise<void> {
  if (USE_MOCK) {
    if (payload.reason === 'other' && !payload.detail?.trim())
      return Promise.reject(new ApiError(ApiCode.UNPROCESSABLE, '选择「其他」时请补充说明'))
    return delay(undefined, 420)
  }
  if (!REPORT_READY) return Promise.reject(new Error('举报入口当前不可用'))
  return request<void>({ url: '/reports', method: 'POST', data: payload })
}

/**
 * 发布商品。
 * 字段对齐后端 `CreateProductIn`（server/modules/products/schemas.py）：
 * 价格可传数字，后端统一转两位小数字符串；`images` 是上传接口返回的 url 数组。
 *
 * ⚠️ 后端规则：**上架必须至少 1 张图**（400「发布需要至少 1 张图片」），
 * 所以发布页把图片设为必填，不能等后端报错再提示。
 *
 * Mock 会真的追加一条商品并返回新 id——否则发布页跳详情会落到别人的商品上。
 */
export interface CreateProductPayload {
  title: string
  price: number | string
  categoryId: number
  campusId: number
  description?: string | null
  supportMail?: boolean
  images?: string[]
  /**
   * 商品属性。成色固定用英文键 `condition`，值取六档中文（见 types/api.ts）。
   * 后端不校验键名，传错不会报错，只会静默失效——所以这个键由前端写死，不让调用方自定义。
   */
  attributes?: Record<string, AttributeValue>
}

export function createProduct(payload: CreateProductPayload): Promise<ProductDetail> {
  if (USE_MOCK) {
    const campus = mockCampuses.find((c) => c.id === payload.campusId) ?? mockCampuses[0]
    const category = mockCategories.find((c) => c.id === payload.categoryId) ?? mockCategories[0]
    const now = new Date().toISOString()
    const modes: ProductDetail['deliveryModes'] = payload.supportMail ? ['meetup', 'mail'] : ['meetup']
    const urls = payload.images ?? []
    const created: ProductDetail = {
      id: Math.max(0, ...mockProducts.map((p) => p.id)) + 1,
      title: payload.title,
      price: Number(payload.price ?? 0),
      coverUrl: urls[0] ?? null,
      status: 'on_sale',
      campusId: campus.id,
      campusName: campus.name,
      campusShortName: campus.shortName,
      categoryId: category.id,
      categoryName: category.name,
      supportMail: !!payload.supportMail,
      publishedAt: now,
      viewCount: 0,
      // Mock 里当前登录用户固定是阿青同学（userId=1）
      seller: { id: 1, nickname: '阿青同学', verified: true, avatarUrl: null },
      description: payload.description ?? null,
      deliveryModes: modes,
      campus,
      category: { id: category.id, name: category.name },
      attributes: payload.attributes ?? {},
      // 后端 `_missing_fields` 认 condition / 成色 / condition_description 三种键，
      // 这里按「有没有带 condition」简化判断，与详情页口径一致
      missingFields: payload.attributes?.condition ? [] : ['成色'],
      images: urls.map((url, index) => ({ id: index + 1, url, sortNo: index })),
      isFavorited: false,
      isOwner: true,
      canContact: false,
      createdAt: now,
      updatedAt: now,
    }
    mockProducts.unshift(created)
    return delay(created, 380)
  }
  return request<ProductDetail>({ url: '/products', method: 'POST', data: payload })
}

/* --------------------------- 发布辅助（beta） --------------------------- */

/**
 * 定价建议：`GET /api/products/pricing-suggest`。
 *
 * `categoryId` 必须是**二级类目**，传一级后端直接 400 INVALID_PARAM（不自动下钻）。
 * 所以调用方要先判断：用户只选了大类没选细分时，不要发这个请求。
 */
export function getPricingSuggest(params: {
  categoryId: number
  campusId: number
  condition?: ConditionLevel | null
}): Promise<PricingSuggest> {
  if (USE_MOCK) return delay(mockPricingSuggest(params), 460)
  return request<PricingSuggest>({
    url: '/products/pricing-suggest',
    method: 'GET',
    params: {
      categoryId: params.categoryId,
      campusId: params.campusId,
      // 不传或传空都按全部成色算，所以空值直接不发这个参数
      ...(params.condition ? { condition: params.condition } : {}),
    },
  })
}

/**
 * 文案生成：`POST /api/ai/copy`，只产草稿，**不落库**。
 * 失败（含 400 INPUT_TOO_VAGUE）不能影响发布，调用方要兜住。
 */
export function generateCopy(payload: {
  text: string
  categoryId: number
  campusId?: number | null
  attributes?: Record<string, AttributeValue>
}): Promise<CopyDraft> {
  if (USE_MOCK) return delay(mockCopyDraft(payload), 900)
  return request<CopyDraft>({
    url: '/ai/copy',
    method: 'POST',
    data: {
      text: payload.text,
      categoryId: payload.categoryId,
      ...(payload.campusId ? { campusId: payload.campusId } : {}),
      ...(payload.attributes ? { attributes: payload.attributes } : {}),
    },
  })
}

/* ------------------------------ 图片上传 ----------------------------- */

/**
 * 图片上传：`POST /api/upload`，multipart 字段名 `file`，返回 `{ url, path }`。
 * 限 5MB、仅 jpg/png/webp（后端校验，前端也先挡一次，省一个来回）。
 *
 * Mock 用 FileReader 转 data URI：断网也能演示，刷新后仍在内存里。
 */
export const UPLOAD_MAX_BYTES = 5 * 1024 * 1024
export const UPLOAD_ACCEPT = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp']

export function uploadImage(file: File): Promise<string> {
  if (USE_MOCK) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.onerror = () => reject(new Error('图片读取失败，请重试'))
      reader.readAsDataURL(file)
    })
  }
  const form = new FormData()
  form.append('file', file)
  // 不手动设 Content-Type，交给浏览器带 boundary
  return request<{ url: string; path?: string }>({
    url: '/upload',
    method: 'POST',
    data: form,
    timeout: 20000,
  }).then((res) => res.url)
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
/** Mock 已申请记录：同一商品再点就是「重复提交」，换一件才能成功 */
const mockApplied = new Set<number>()

export function applyTrade(productId: number): Promise<TradeApplyResult> {
  if (USE_MOCK) {
    const p = mockProducts.find((x) => x.id === productId)
    if (!p) return Promise.reject(new ApiError(ApiCode.NOT_FOUND, '商品不存在或已下架'))
    // 先到先得：已被别人锁定 / 已售出 / 已下架 → 409，与后端 PRODUCT_LOCKED 同一套话术
    if (p.status !== 'on_sale') {
      return Promise.reject(new ApiError(ApiCode.CONFLICT, '手慢了，该商品已被预订', 'PRODUCT_LOCKED'))
    }
    if (mockApplied.has(productId)) {
      return Promise.reject(new ApiError(ApiCode.CONFLICT, '你已申请过该商品', 'ORDER_DUPLICATED'))
    }

    mockApplied.add(productId)
    p.status = 'reserved' // 申请即锁定，详情页刷新后变「已预订」
    return delay<TradeApplyResult>(
      {
        tradeId: 9000 + mockApplied.size,
        productId,
        status: 'confirmed',
        productStatus: 'reserved',
        confirmedAt: new Date().toISOString(),
      },
      420,
    )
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
