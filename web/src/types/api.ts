/**
 * 前后端字段契约
 * 依据：《核心接口设计说明书》v1.6（冻结版）+《03_接口契约》v0.1
 * 两者冲突时以 v1.6 为准。
 *
 * 约定：
 * 1. JSON 一律 camelCase、库内 snake_case，后端用 Pydantic alias 映射，前端不做字段转换。
 * 2. 金额用 number（两位小数）；Money 保留 string 兼容早期口径。
 * 3. 空值用 null，不返回 ''。
 * 4. 状态用字面量联合类型——后端新增枚举值时在此处编译报错，不会静默显示空白。
 */

export type Money = string | number

/**
 * 统一响应包装。
 * v1.6 裁决：数字 `code`（=HTTP 状态码）+ `msg` + `bizCode`。
 * `message` / `code:0` 是早期需求文档口径，保留兼容，契约定稿后删。
 */
export interface ApiResp<T> {
  code: number
  msg?: string
  message?: string
  data: T
  /** PRODUCT_LOCKED / ORDER_DUPLICATED 等细分原因 */
  bizCode?: string
  traceId?: string
}

export const ApiCode = {
  OK: 200,
  BAD_REQUEST: 400,
  UNAUTHORIZED: 401,
  FORBIDDEN: 403,
  NOT_FOUND: 404,
  CONFLICT: 409,
  UNPROCESSABLE: 422,
  TOO_MANY_REQUESTS: 429,
  SERVER_ERROR: 500,
  UPSTREAM_ERROR: 502,
  UNAVAILABLE: 503,
  UPSTREAM_TIMEOUT: 504,
} as const

/** 分页外壳：v1.6 用 items + total + page + pageSize */
export interface Paged<T> {
  items: T[]
  total: number
  page: number
  pageSize: number
}

/* ------------------------------- 校区 ------------------------------- */

/**
 * 双字段口径（schema v1.1 已加 short_name + 唯一索引）：
 * - `name`     全称「大学城校区」→ 详情页、个人中心、发布表单、后台列表
 * - `shortName` 简称「大学城」   → 首页筛选、卡片角标、消息列表、我的发布
 * 禁止截取 name 前 3 字（「揭阳校区」会截成「揭阳校」）。
 */
export interface Campus {
  id: number
  /** 后端同时下发 campusId（与 id 同值），两个取哪个都行 */
  campusId?: number
  name: string
  shortName: string
  city: string
  isCrossCity: boolean
  sortNo: number
  /** 后台管理用；GET /campuses 只返回已启用的，前端一般拿不到 false */
  enabled?: boolean
}

/* ------------------------------- 商品 ------------------------------- */

export type ProductStatus = 'draft' | 'on_sale' | 'reserved' | 'sold' | 'removed'
export type TradeStatus = 'pending' | 'confirmed' | 'completed' | 'cancelled' | 'rejected' | 'aborted'
/** 履约方式：面交 / 邮寄；详情页由后端用 supportMail + 校区 isCrossCity 推导成数组 */
export type DeliveryMode = 'meetup' | 'mail'

/** 两级类目：parentId 为 null 是顶级，其余挂在顶级下 */
export interface Category {
  id: number
  /** 后端同时下发 categoryId（与 id 同值） */
  categoryId?: number
  name: string
  parentId: number | null
  sortNo?: number
}

export interface SellerBrief {
  id: number
  nickname: string
  avatarUrl: string | null
  verified: boolean
}

export type AttributeValue = string | number | boolean

/** 列表项：扁平结构（契约第 2 节），不含 description / images */
export interface ProductListItem {
  id: number
  title: string
  price: Money
  /** 无图返回 null，前端用占位图 */
  coverUrl: string | null
  status: ProductStatus
  campusId: number
  campusName: string
  campusShortName: string
  categoryId: number
  categoryName: string
  supportMail: boolean
  /** 草稿为 null，列表里不会出现草稿 */
  publishedAt: string | null
  viewCount: number
  seller: SellerBrief
}

export interface ProductImage {
  id: number
  url: string
  sortNo: number
}

/* ------------------------------- 举报 ------------------------------- */

/**
 * 举报原因（**临时口径：本期未接后端**）。
 * 库表真实枚举是 fake_info / prohibited / harassment / fraud / contact_leak / other，
 * 与这里的两档（banned_item / price_fraud）对不上；接入时按文档 03 与库表统一，
 * 五档文案要一起重排，别只改 key。
 */
export type ReportReason = 'fake_info' | 'banned_item' | 'price_fraud' | 'harassment' | 'other'

export const reportReasonText: Record<ReportReason, string> = {
  fake_info: '虚假信息：商品不存在、图文不符',
  banned_item: '违禁物品：违禁品、危险品',
  price_fraud: '价格欺诈：诱导加价、私下转账',
  harassment: '骚扰辱骂：言语攻击、恶意骚扰',
  other: '其他问题',
}

/**
 * 举报请求体（临时口径）。文档 03 是
 * `targetType / targetId / reason / evidence / conversationId` + `POST /api/report/create`，
 * 接入前按 03 改，别让这个 `detail` 混进最终契约。
 */
export interface ReportPayload {
  targetType: 'product'
  targetId: number
  reason: ReportReason
  /** 选填补充说明，后端限 200 字，前端同步限长 */
  detail?: string
}

/** 详情：在列表字段基础上扩展（契约第 3 节） */
export interface ProductDetail extends ProductListItem {
  description: string | null
  deliveryModes: DeliveryMode[]
  campus: Campus
  category: { id: number; name: string }
  /** 只包含卖家**已填**的键，缺失的键不出现 */
  attributes: Record<string, AttributeValue>
  /**
   * 缺失的关键字段，中文 label（成色 / 接口 / 屏幕…）。
   * attributes 缺键不返回，所以「未填写」只能靠这个字段表达。
   */
  missingFields: string[]
  images: ProductImage[]
  isFavorited: boolean
  isOwner: boolean
  /** 非本人、在售或已预订、未被拉黑、未被禁用 */
  canContact: boolean
  createdAt: string
  updatedAt: string
}

/** 列表筛选；campusId 为 null 表示不限校区（v1.6 裁决，不用 'all'） */
export interface ProductQuery {
  keyword?: string
  categoryId?: number | null
  campusId?: number | null
  supportMail?: boolean
  priceMin?: number | null
  priceMax?: number | null
  sort?: 'latest' | 'price_asc' | 'price_desc' | 'popular'
  page?: number
  pageSize?: number
}

/* ---------------------- 成色与发布辅助（beta） ---------------------- */

/**
 * 成色六档（`docs/beta/api-pricing-copy.md` 2.2.1）。
 * **值是中文，键是英文 `condition`**：存进 `attributes.condition`，
 * 只认这六个字面量，不接受自由填写，否则后端聚合时同义词会散成十几组。
 */
export type ConditionLevel = '全新' | '几乎全新' | '九成新' | '八成新' | '七成新' | '有使用痕迹'

export const CONDITION_LEVELS: readonly ConditionLevel[] = [
  '全新',
  '几乎全新',
  '九成新',
  '八成新',
  '七成新',
  '有使用痕迹',
]

/**
 * 属性键 → 界面 label。
 * 写入一律用英文键，但详情页把键名当标签直出，不映射会显示成 `condition`。
 * 存量数据里的中文键 `成色` 与 `condition_description` 一并认。
 */
export const attributeLabel: Record<string, string> = {
  condition: '成色',
  condition_description: '成色',
}

/** 定价接口的参照商品，最多 3 条 */
export interface PricingComparable {
  productId: number
  title: string
  price: number
  status: string
}

/** `GET /api/products/pricing-suggest`（12/09 冻结） */
export interface PricingSuggest {
  /** 建议价，整数元；样本不足为 null */
  suggested: number | null
  low: number | null
  high: number | null
  /** 实际参与计算的条数，如实返回不凑数 */
  sampleSize: number
  scope: 'campus' | 'global'
  /** 实际参与计算的成色；未传条件时为 null */
  condition: ConditionLevel | null
  /** true 表示成色维度样本不够，退回了全部成色 */
  conditionFallback: boolean
  comparable: PricingComparable[]
  reason?: 'SAMPLE_TOO_SMALL' | 'UNAVAILABLE'
}

/** 文案接口要追问的项，按顺序渲染，最多 3 个 */
export type CopyAsk = 'condition' | 'model' | 'usage' | 'defect' | 'accessory'

export const copyAskText: Record<CopyAsk, { label: string; placeholder: string }> = {
  condition: { label: '成色', placeholder: '选一个成色档位' },
  model: { label: '型号', placeholder: '例如 M185、第七版' },
  usage: { label: '使用情况', placeholder: '用了多久，有没有磕碰' },
  defect: { label: '瑕疵', placeholder: '有明显划痕或功能问题吗' },
  accessory: { label: '配件', placeholder: '带电源线、包装盒吗' },
}

/** `POST /api/ai/copy`：只产草稿，不落库 */
export interface CopyDraft {
  title: string
  description: string
  /**
   * 只含识别到的键；不返回的键前端不要清空已填值。
   * `condition` 一定是六档字面量之一（契约 3.2.1），可直接塞进下拉，不需要再映射；
   * 表单已选成色时后端不回传这一项，避免覆盖用户的选择。
   */
  prefill: {
    price?: number
    campus?: string
    supportMail?: boolean
    condition?: ConditionLevel
  }
  asks: CopyAsk[]
  /** true 表示走的模板兜底，不是模型输出 */
  degraded: boolean
}

/* ------------------------------ 智能体 ------------------------------ */

/** 已确认条件标签（由后端的 conditions 对象派生，用于界面展示与删除） */
export interface AgentCondition {
  key: 'category' | 'priceMax' | 'campus' | 'purpose' | 'keyword'
  label: string
  /** 用于回传给后端做条件更新 */
  value: string
}

/** 后端返回的条件对象（v1.6） */
export interface AgentConditions {
  campusId: number | null
  campusName: string | null
  categoryId: number | null
  priceMax: number | null
  keyword: string | null
  /** 用途：编程 / 考研 / 设计 / 游戏 / 日常；只做排序加权与解释，不参与 SQL 过滤 */
  purpose: string | null
}

/** 找物结果卡片：商品精简字段 + 可解释性三件套 */
export interface AgentCard {
  productId: number
  title: string
  price: Money
  coverUrl: string | null
  campusId: number
  campusName: string
  campusShortName: string
  /** 卡片角标要显示「仅面交 / 可邮寄」，所以找物结果也要带这个字段（AC-18） */
  supportMail: boolean
  status: ProductStatus
  /** 符合什么，如 ['符合预算','大学城'] */
  matchedTags: string[]
  /** 缺什么，如 ['成色','实拍图'] */
  missingFields: string[]
  /** 一句话推荐理由，≤60 字 */
  explanation: string
}

export interface AgentReply {
  /** 首次由后端生成，续聊必须回传（AC-04 多轮） */
  sessionId: string
  reply: string
  conditions: AgentCondition[]
  rawConditions: AgentConditions
  cards: AgentCard[]
  missingFields: string[]
  /** true 表示走了关键词降级，卡片信息会变少（AC-13） */
  degraded: boolean
}

/* ------------------------------ 沟通交易 ----------------------------- */

export type ContactExchangeStatus = 'none' | 'pending' | 'accepted' | 'closed'

export interface Conversation {
  id: number
  product: {
    id: number
    title: string
    price: Money
    status: ProductStatus
    coverUrl: string | null
  }
  peer: SellerBrief
  lastMessage: { content: string; createdAt: string } | null
  unreadCount: number
  contactExchangeStatus: ContactExchangeStatus
  blocked: boolean
}

export interface ChatMessage {
  id: number
  senderId: number
  type: 'text' | 'image'
  /** 服务端写入时已打码，库里即 [已打码] 文本，前端不再处理 */
  content: string
  createdAt: string
  read: boolean
  localState?: 'sending' | 'failed'
}

export interface Trade {
  id: number
  tradeNo: string
  product: { id: number; title: string; price: Money; coverUrl: string | null; campusName: string }
  buyer: SellerBrief
  seller: SellerBrief
  agreedPrice: Money
  status: TradeStatus
  buyerConfirmed: boolean
  sellerConfirmed: boolean
  createdAt: string
}

/** POST /api/trade/apply 的返回（v1.6：直接 confirmed，先到先得） */
export interface TradeApplyResult {
  tradeId: number
  productId: number
  status: TradeStatus
  productStatus: ProductStatus
  confirmedAt: string
}

/* ------------------------------- 账号 ------------------------------- */

/**
 * 当前用户：字段逐字对齐后端 `server/modules/users/router.py` 与
 * `modules/auth/router.py::_public_user`（2026-12-02 实现）。
 *
 * 注意两处和早期设想不同，已按真实实现改：
 * 1. 主键叫 `userId`，不是 `id`；
 * 2. 认证是 `verifiedStatus: 'none' | 'verified'`，不是布尔 `verified`；
 * 3. role 后端枚举有三个值，含 `super_admin`。
 * 后端不返回 `campusName`，需要显示校区名时用 campus store 按 campusId 反查。
 */
export type UserRole = 'user' | 'admin' | 'super_admin'
export type VerifiedStatus = 'none' | 'verified'

export interface CurrentUser {
  userId: number
  /** 只有 GET /users/me 返回；登录响应里没有 */
  email?: string
  nickname: string
  avatarUrl: string | null
  /** 用户未绑校区时为 null */
  campusId: number | null
  role: UserRole
  verifiedStatus: VerifiedStatus
  /** 只有 GET /users/me 返回 */
  allowContact?: boolean
}

/** 账号 = 完整校内邮箱（3224xxxxxx@mail2.gdut.edu.cn） */
export interface LoginPayload {
  account: string
  password: string
}

/** 注册 Body；account 传完整校内邮箱，不接受裸学号 */
export interface RegisterPayload {
  account: string
  password: string
  nickname: string
  campusId: number
}

/**
 * 登录返回（后端实现：`{token, user}`）。
 * `user` 是精简版（无 email / avatarUrl），需要完整资料再请求 `GET /users/me`。
 */
export interface LoginResult {
  token: string
  user?: CurrentUser
}

/**
 * 账号相关的 bizCode。
 * 后端约定：登录失败统一 401 `UNAUTHORIZED`，不区分「账号不存在」与「密码错」——
 * 这是对的，分开报等于给攻击者一个枚举账号的接口。
 */
export const AuthBizCode = {
  ACCOUNT_EXISTS: 'ACCOUNT_EXISTS',
  CAMPUS_DISABLED: 'CAMPUS_DISABLED',
  INVALID_PARAM: 'INVALID_PARAM',
  ACCOUNT_DISABLED: 'ACCOUNT_DISABLED',
  UNAUTHORIZED: 'UNAUTHORIZED',
} as const
