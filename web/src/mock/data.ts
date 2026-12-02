/**
 * 本地 Mock 数据（契约 v1.6 对齐版）
 * 打开方式：开发环境默认启用；连真后端时在 .env.local 写 VITE_USE_MOCK=0
 *
 * 图片使用内联 SVG，不依赖外网：答辩现场断网也能演示。
 * 字段严格按 types/api.ts（= 后端契约）编写，接口上线后无需改页面代码。
 */
import type {
  AgentCard,
  AgentReply,
  Campus,
  Category,
  ChatMessage,
  Conversation,
  CurrentUser,
  ProductDetail,
  ProductListItem,
  Trade,
} from '@/types/api'

const img = (label: string, w = 640, h = 480) => {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">
    <rect width="100%" height="100%" fill="#eaf6f2"/>
    <text x="50%" y="50%" font-family="system-ui,sans-serif" font-size="${Math.round(w / 18)}"
      fill="#17977b" text-anchor="middle" dominant-baseline="middle">${label}</text>
  </svg>`
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}

export const mockCampuses: Campus[] = [
  { id: 1, name: '大学城校区', shortName: '大学城', city: '广州', isCrossCity: false, sortNo: 10, enabled: true },
  { id: 2, name: '东风路校区', shortName: '东风路', city: '广州', isCrossCity: false, sortNo: 20, enabled: true },
  { id: 3, name: '龙洞校区', shortName: '龙洞', city: '广州', isCrossCity: false, sortNo: 30, enabled: true },
  { id: 4, name: '番禺校区', shortName: '番禺', city: '广州', isCrossCity: false, sortNo: 40, enabled: true },
  { id: 5, name: '揭阳校区', shortName: '揭阳', city: '揭阳', isCrossCity: true, sortNo: 50, enabled: true },
]

export const mockCategories: Category[] = [
  { id: 11, name: '显示器', parentId: 3 },
  { id: 12, name: '键盘鼠标', parentId: 3 },
  { id: 21, name: '专业书', parentId: 2 },
  { id: 31, name: '灯具', parentId: 4 },
  { id: 41, name: '器材', parentId: 5 },
]

const campusOf = (id: number) => mockCampuses.find((c) => c.id === id) ?? mockCampuses[0]

const seller = (id: number, nickname: string, verified = true) => ({
  id,
  nickname,
  verified,
  avatarUrl: img(nickname.slice(0, 2), 80, 80),
})

/** 详情数据（mock 内部用详情结构，列表接口从中裁出扁平的 ProductListItem） */
export const mockProducts: ProductDetail[] = [
  {
    id: 1024,
    title: 'AOC 24英寸显示器',
    price: 260,
    coverUrl: img('显示器 AOC 24"'),
    status: 'on_sale',
    campusId: 1,
    campusName: '大学城校区',
    campusShortName: '大学城',
    categoryId: 11,
    categoryName: '显示器',
    supportMail: false,
    publishedAt: '2026-11-15T20:31:00+08:00',
    viewCount: 37,
    seller: seller(88, '小林同学'),
    description: '支持 HDMI，宿舍编程和上网课都够用。附底座及电源线，支持校内面交。',
    deliveryModes: ['meetup'],
    campus: campusOf(1),
    category: { id: 11, name: '显示器' },
    attributes: { 屏幕: '24英寸', 接口: 'HDMI', 成色: '九成新' },
    missingFields: [],
    images: [
      { id: 9001, url: img('显示器 AOC 24"'), sortNo: 1 },
      { id: 9002, url: img('显示器 侧面'), sortNo: 2 },
    ],
    isFavorited: false,
    isOwner: false,
    canContact: true,
    createdAt: '2026-11-15T20:30:00+08:00',
    updatedAt: '2026-11-18T09:30:00+08:00',
  },
  {
    id: 1025,
    title: 'HKC 22英寸显示器',
    price: 180,
    coverUrl: img('显示器 HKC 22"'),
    status: 'on_sale',
    campusId: 1,
    campusName: '大学城校区',
    campusShortName: '大学城',
    categoryId: 11,
    categoryName: '显示器',
    supportMail: false,
    publishedAt: '2026-11-14T10:02:00+08:00',
    viewCount: 21,
    seller: seller(89, '阿青同学'),
    description: '自用两年，无坏点。接口类型忘记写了，可私聊确认。',
    deliveryModes: ['meetup'],
    campus: campusOf(1),
    category: { id: 11, name: '显示器' },
    // 故意只填两项，用于验证「未填写」由 missingFields 表达（AC-08）
    attributes: { 屏幕: '22英寸', 成色: '八成新' },
    missingFields: ['接口'],
    images: [{ id: 9011, url: img('显示器 HKC 22"'), sortNo: 1 }],
    isFavorited: true,
    isOwner: false,
    canContact: true,
    createdAt: '2026-11-14T10:00:00+08:00',
    updatedAt: '2026-11-17T18:00:00+08:00',
  },
  {
    id: 1026,
    title: '高等数学教材 · 第七版',
    price: 28,
    coverUrl: img('高等数学 第七版'),
    status: 'on_sale',
    campusId: 2,
    campusName: '东风路校区',
    campusShortName: '东风路',
    categoryId: 21,
    categoryName: '专业书',
    supportMail: true,
    publishedAt: '2026-11-13T16:20:00+08:00',
    viewCount: 12,
    seller: seller(90, '小陈同学'),
    description: '上册，有少量笔记，不影响阅读。可邮寄。',
    deliveryModes: ['meetup', 'mail'],
    campus: campusOf(2),
    category: { id: 21, name: '专业书' },
    attributes: { 版本: '第七版', 笔记: '有少量笔记' },
    missingFields: ['ISBN'],
    images: [{ id: 9021, url: img('高等数学 第七版'), sortNo: 1 }],
    isFavorited: false,
    isOwner: false,
    canContact: true,
    createdAt: '2026-11-13T16:00:00+08:00',
    updatedAt: '2026-11-18T08:00:00+08:00',
  },
  {
    id: 1027,
    title: '东风路台灯',
    price: 25,
    coverUrl: img('台灯'),
    status: 'reserved',
    campusId: 2,
    campusName: '东风路校区',
    campusShortName: '东风路',
    categoryId: 31,
    categoryName: '灯具',
    supportMail: false,
    publishedAt: '2026-11-12T09:10:00+08:00',
    viewCount: 45,
    seller: seller(91, '阿青'),
    description: '可正常使用，带电源线，底座有轻微划痕。',
    deliveryModes: ['meetup'],
    campus: campusOf(2),
    category: { id: 31, name: '灯具' },
    attributes: { 功率: '5W', 配件: '含电源线', 成色: '九成新' },
    missingFields: [],
    images: [{ id: 9031, url: img('台灯'), sortNo: 1 }],
    isFavorited: false,
    isOwner: false,
    canContact: true,
    createdAt: '2026-11-12T09:00:00+08:00',
    updatedAt: '2026-11-19T10:00:00+08:00',
  },
  {
    id: 1028,
    title: '山地自行车（26寸）',
    price: 320,
    coverUrl: img('山地自行车'),
    status: 'on_sale',
    campusId: 3,
    campusName: '龙洞校区',
    campusShortName: '龙洞',
    categoryId: 41,
    categoryName: '器材',
    supportMail: false,
    publishedAt: '2026-11-11T18:40:00+08:00',
    viewCount: 8,
    seller: seller(92, '老赖', false),
    description: '骑了一年，刹车灵敏，送车锁。龙洞校区自取。',
    deliveryModes: ['meetup'],
    campus: campusOf(3),
    category: { id: 41, name: '器材' },
    attributes: { 尺寸: '26寸', 刹车: '碟刹', 车锁: '含' },
    missingFields: [],
    images: [{ id: 9041, url: img('山地自行车'), sortNo: 1 }],
    isFavorited: false,
    isOwner: false,
    canContact: true,
    createdAt: '2026-11-11T18:00:00+08:00',
    updatedAt: '2026-11-15T12:00:00+08:00',
  },
  {
    id: 1029,
    title: '机械键盘 87 键',
    price: 150,
    coverUrl: img('机械键盘'),
    status: 'on_sale',
    campusId: 5,
    campusName: '揭阳校区',
    campusShortName: '揭阳',
    categoryId: 12,
    categoryName: '键盘鼠标',
    // 揭阳跨市，必须支持邮寄（AC-18）
    supportMail: true,
    publishedAt: '2026-11-10T11:05:00+08:00',
    viewCount: 30,
    seller: seller(93, '揭阳小同学'),
    description: '揭阳校区，跨市只能邮寄，运费到付。',
    deliveryModes: ['mail'],
    campus: campusOf(5),
    category: { id: 12, name: '键盘鼠标' },
    attributes: { 轴体: '青轴', 连接: '有线', 成色: '八成新' },
    missingFields: [],
    images: [{ id: 9051, url: img('机械键盘'), sortNo: 1 }],
    isFavorited: false,
    isOwner: false,
    canContact: true,
    createdAt: '2026-11-10T11:00:00+08:00',
    updatedAt: '2026-11-18T20:00:00+08:00',
  },
  /* 当前登录用户（阿青同学，userId=1）自己发的商品：详情页显示「这是我发布的商品」 */
  {
    id: 1032,
    title: '宿舍折叠小桌板',
    price: 35,
    coverUrl: img('折叠小桌板'),
    status: 'on_sale',
    campusId: 1,
    campusName: '大学城校区',
    campusShortName: '大学城',
    categoryId: 41,
    categoryName: '器材',
    supportMail: false,
    publishedAt: '2026-11-19T19:00:00+08:00',
    viewCount: 6,
    seller: { id: 1, nickname: '阿青同学', verified: true, avatarUrl: img('阿青', 80, 80) },
    description: '床上学习用，桌面有轻微使用痕迹，大学城自取。',
    deliveryModes: ['meetup'],
    campus: campusOf(1),
    category: { id: 41, name: '器材' },
    attributes: { 尺寸: '60×40cm', 成色: '九成新' },
    missingFields: [],
    images: [{ id: 9071, url: img('折叠小桌板'), sortNo: 1 }],
    isFavorited: false,
    isOwner: true,
    canContact: false,
    createdAt: '2026-11-19T18:50:00+08:00',
    updatedAt: '2026-11-19T19:00:00+08:00',
  },
  /*
   * 下面两条不会出现在集市列表（列表只返 on_sale + reserved），
   * 专门留给详情页演示「已售出 / 已下架」两版：
   *   /product/1030  已售出
   *   /product/1031  已下架
   */
  {
    id: 1030,
    title: '大学物理实验报告册（已售）',
    price: 12,
    coverUrl: img('实验报告册'),
    status: 'sold',
    campusId: 1,
    campusName: '大学城校区',
    campusShortName: '大学城',
    categoryId: 21,
    categoryName: '专业书',
    supportMail: false,
    publishedAt: '2026-11-05T15:20:00+08:00',
    viewCount: 62,
    seller: seller(94, '物院师兄'),
    description: '已卖给同班同学，留个记录。',
    deliveryModes: ['meetup'],
    campus: campusOf(1),
    category: { id: 21, name: '专业书' },
    attributes: { 科目: '大学物理', 成色: '七成新' },
    missingFields: ['是否含答案'],
    images: [{ id: 9061, url: img('实验报告册'), sortNo: 1 }],
    isFavorited: false,
    isOwner: false,
    canContact: false,
    createdAt: '2026-11-05T15:00:00+08:00',
    updatedAt: '2026-11-16T10:00:00+08:00',
  },
  {
    id: 1031,
    title: '旧款路由器（已下架）',
    price: 40,
    // 无封面、无图册：演示详情页的「卖家未上传图片」占位
    coverUrl: null,
    status: 'removed',
    campusId: 4,
    campusName: '番禺校区',
    campusShortName: '番禺',
    categoryId: 41,
    categoryName: '器材',
    supportMail: true,
    publishedAt: '2026-11-02T08:30:00+08:00',
    viewCount: 19,
    seller: seller(95, '番禺同学'),
    description: '本来想卖，后来自己留着用了，先下架。',
    deliveryModes: ['meetup', 'mail'],
    campus: campusOf(4),
    category: { id: 41, name: '器材' },
    attributes: { 速率: '300M' },
    missingFields: ['成色'],
    images: [],
    isFavorited: false,
    isOwner: false,
    canContact: false,
    createdAt: '2026-11-02T08:00:00+08:00',
    updatedAt: '2026-11-14T21:00:00+08:00',
  },
]

/** 详情 → 列表项（真实接口由后端裁剪，这里保持一致） */
export const toListItem = (p: ProductDetail): ProductListItem => ({
  id: p.id,
  title: p.title,
  price: p.price,
  coverUrl: p.coverUrl,
  status: p.status,
  campusId: p.campusId,
  campusName: p.campusName,
  campusShortName: p.campusShortName,
  categoryId: p.categoryId,
  categoryName: p.categoryName,
  supportMail: p.supportMail,
  publishedAt: p.publishedAt,
  viewCount: p.viewCount,
  seller: p.seller,
})

export const mockMe: CurrentUser = {
  userId: 1,
  email: '3224004307@mail2.gdut.edu.cn',
  nickname: '阿青同学',
  avatarUrl: img('阿青', 120, 120),
  campusId: 1,
  role: 'user',
  verifiedStatus: 'verified',
  allowContact: true,
}

/**
 * Mock 账号表（仅开发环境使用，生产构建走真实接口）。
 * 预置三个账号，用于演示契约里的四种失败态：
 *   - 密码错 / 账号不存在 → 统一 401「账号或密码错误」
 *   - 已禁用 → 403 ACCOUNT_DISABLED
 * 注册成功会追加到本数组，刷新页面后回到初始状态（Mock 不落盘）。
 */
export interface MockAccount {
  account: string
  password: string
  user: CurrentUser
  disabled?: boolean
}

export const mockAccounts: MockAccount[] = [
  {
    account: '3224004307@mail2.gdut.edu.cn',
    password: 'gdut2026',
    user: mockMe,
  },
  {
    account: '3224004300@mail2.gdut.edu.cn',
    password: 'gdut2026',
    user: { ...mockMe, userId: 9, nickname: '已停用同学', verifiedStatus: 'none' },
    disabled: true,
  },
]

export const mockConversations: Conversation[] = [
  {
    id: 501,
    product: { id: 1024, title: 'AOC 24英寸显示器', price: 260, status: 'on_sale', coverUrl: img('显示器', 160, 160) },
    peer: seller(88, '小林同学'),
    lastMessage: { content: '还在，大学城校区可以面交。', createdAt: '2026-11-18T14:32:00+08:00' },
    unreadCount: 2,
    contactExchangeStatus: 'none',
    blocked: false,
  },
  {
    id: 502,
    product: { id: 1026, title: '高等数学教材 · 第七版', price: 28, status: 'on_sale', coverUrl: img('教材', 160, 160) },
    peer: seller(90, '小陈同学'),
    lastMessage: { content: '教材可以邮寄～', createdAt: '2026-11-17T19:02:00+08:00' },
    unreadCount: 1,
    contactExchangeStatus: 'accepted',
    blocked: false,
  },
  {
    id: 503,
    product: { id: 1027, title: '东风路台灯', price: 25, status: 'reserved', coverUrl: img('台灯', 160, 160) },
    peer: seller(91, '阿青'),
    lastMessage: { content: '你好，台灯还在吗？', createdAt: '2026-11-16T21:02:00+08:00' },
    unreadCount: 0,
    contactExchangeStatus: 'none',
    blocked: false,
  },
]

export const mockMessages: ChatMessage[] = [
  { id: 9001, senderId: 88, type: 'text', content: '你好，是这台显示器吗？', createdAt: '2026-11-18T14:28:00+08:00', read: true },
  { id: 9002, senderId: 1, type: 'text', content: '是的，成色九成新，接口是 HDMI。', createdAt: '2026-11-18T14:30:00+08:00', read: true },
  { id: 9003, senderId: 88, type: 'text', content: '还在，大学城校区可以面交。', createdAt: '2026-11-18T14:32:00+08:00', read: false },
]

export const mockTrades: Trade[] = [
  {
    id: 7001,
    tradeNo: 'CS2026111601',
    product: { id: 1024, title: 'AOC 24英寸显示器', price: 260, coverUrl: img('显示器', 160, 160), campusName: '大学城校区' },
    buyer: seller(1, '阿青同学'),
    seller: seller(88, '小林同学'),
    agreedPrice: 260,
    status: 'pending',
    buyerConfirmed: false,
    sellerConfirmed: false,
    createdAt: '2026-11-16T10:00:00+08:00',
  },
  {
    id: 7002,
    tradeNo: 'CS2026111002',
    product: { id: 1026, title: '高等数学教材 · 第七版', price: 28, coverUrl: img('教材', 160, 160), campusName: '东风路校区' },
    buyer: seller(90, '小陈同学'),
    seller: seller(1, '阿青同学'),
    agreedPrice: 28,
    status: 'confirmed',
    buyerConfirmed: true,
    sellerConfirmed: false,
    createdAt: '2026-11-10T15:20:00+08:00',
  },
]

/** 找物回复：4 个条件 + 真实卡片，其中一张标注缺失接口（AC-03 / AC-06） */
export const mockAgentReply = (text: string): AgentReply => {
  const maxPrice = Number(/(\d{2,4})\s*元/.exec(text)?.[1] ?? 300)
  const cards: AgentCard[] = mockProducts
    .filter((p) => p.categoryId === 11 && p.status === 'on_sale')
    .slice(0, 3)
    .map((p) => ({
      productId: p.id,
      title: p.title,
      price: p.price,
      coverUrl: p.coverUrl,
      campusId: p.campusId,
      campusName: p.campusName,
      campusShortName: p.campusShortName,
      supportMail: p.supportMail,
      status: p.status,
      matchedTags: [`${maxPrice}元以内`, p.campusShortName],
      missingFields: p.missingFields,
      explanation: `${p.title} 价格 ${p.price} 元在你的预算内，且同在${p.campusShortName}${
        p.missingFields.length ? `；但未填${p.missingFields.join('、')}，建议先问清` : ''
      }。`,
    }))

  return {
    sessionId: '6f1c2a7e9b3d4c5f8a7e6d5c4b3a2910',
    reply: '找到了 2 件符合预算和校区的显示器。有一台没填接口类型，买之前要确认能否直连。',
    conditions: [
      { key: 'category', label: '显示器', value: '11' },
      { key: 'priceMax', label: `预算≤${maxPrice}元`, value: String(maxPrice) },
      { key: 'campus', label: '大学城校区', value: '1' },
      { key: 'purpose', label: '用途：编程', value: '编程' },
    ],
    rawConditions: {
      campusId: 1,
      campusName: '大学城校区',
      categoryId: 11,
      priceMax: maxPrice,
      keyword: '显示器',
      purpose: '编程',
    },
    cards,
    missingFields: ['接口'],
    degraded: false,
  }
}
