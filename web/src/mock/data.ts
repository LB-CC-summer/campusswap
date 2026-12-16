/**
 * 本地 Mock 数据（契约 v1.6 对齐版）
 * 打开方式：开发环境默认启用；连真后端时在 .env.local 写 VITE_USE_MOCK=0
 *
 * 图片使用内联 SVG，不依赖外网：答辩现场断网也能演示。
 * 字段严格按 types/api.ts（= 后端契约）编写，接口上线后无需改页面代码。
 */
import type {
  AgentCard,
  AgentCondition,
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

/**
 * 与 `db/seed.sql` 的 category 表完全一致（id 1–9）：一级的 parentId 为 null，二级挂一级。
 *
 * 原来这里是 11/12/21/31/41 五条，且全都挂在 2/3/4/5 下面，**一条一级都没有**。
 * 页面只平铺一个下拉时看不出来，拆成「大类 + 细分」后整个下拉直接是空的——
 * 这类问题只能在两级结构下暴露。Mock 必须镜像真实种子数据，否则联调时类目对不上。
 */
export const mockCategories: Category[] = [
  { id: 1, name: '数码', parentId: null },
  { id: 2, name: '教材', parentId: null },
  { id: 3, name: '生活', parentId: null },
  { id: 4, name: '运动', parentId: null },
  { id: 5, name: '其他', parentId: null },
  { id: 6, name: '电脑外设', parentId: 1 },
  { id: 7, name: '手机平板', parentId: 1 },
  { id: 8, name: '专业课教材', parentId: 2 },
  { id: 9, name: '公共课教材', parentId: 2 },
  // 12/16 R-4 裁决：PM 给 seed.sql 补了 10 个二级（生活 5 / 运动 4 / 其他 1）；
  // Mock 必须镜像种子，否则本地复测「生活/运动/其他能生成」还是卡旧数据
  { id: 10, name: '宿舍电器', parentId: 3 },
  { id: 11, name: '灯具', parentId: 3 },
  { id: 12, name: '收纳家具', parentId: 3 },
  { id: 13, name: '厨具', parentId: 3 },
  { id: 14, name: '个护', parentId: 3 },
  { id: 15, name: '健身器材', parentId: 4 },
  { id: 16, name: '球类', parentId: 4 },
  { id: 17, name: '骑行', parentId: 4 },
  { id: 18, name: '户外', parentId: 4 },
  { id: 19, name: '其他闲置', parentId: 5 },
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
    categoryId: 6,
    categoryName: '电脑外设',
    supportMail: false,
    publishedAt: '2026-11-15T20:31:00+08:00',
    viewCount: 37,
    seller: seller(88, '小林同学'),
    description: '支持 HDMI，宿舍编程和上网课都够用。附底座及电源线，仅面交。',
    deliveryModes: ['meetup'],
    campus: campusOf(1),
    category: { id: 6, name: '电脑外设' },
    attributes: { 屏幕: '24英寸', 接口: 'HDMI', condition: '九成新' },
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
    categoryId: 6,
    categoryName: '电脑外设',
    supportMail: false,
    publishedAt: '2026-11-14T10:02:00+08:00',
    viewCount: 21,
    seller: seller(89, '阿青同学'),
    description: '自用两年，无坏点。接口类型忘记写了，可私聊确认。',
    deliveryModes: ['meetup'],
    campus: campusOf(1),
    category: { id: 6, name: '电脑外设' },
    // 故意只填两项，用于验证「未填写」由 missingFields 表达（AC-08）
    attributes: { 屏幕: '22英寸', condition: '八成新' },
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
    categoryId: 8,
    categoryName: '专业课教材',
    supportMail: true,
    publishedAt: '2026-11-13T16:20:00+08:00',
    viewCount: 12,
    seller: seller(90, '小陈同学'),
    description: '上册，有少量笔记，不影响阅读。可邮寄。',
    deliveryModes: ['meetup', 'mail'],
    campus: campusOf(2),
    category: { id: 8, name: '专业课教材' },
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
    categoryId: 3,
    categoryName: '生活',
    supportMail: false,
    publishedAt: '2026-11-12T09:10:00+08:00',
    viewCount: 45,
    seller: seller(91, '阿青'),
    description: '可正常使用，带电源线，底座有轻微划痕。',
    deliveryModes: ['meetup'],
    campus: campusOf(2),
    category: { id: 3, name: '生活' },
    attributes: { 功率: '5W', 配件: '含电源线', condition: '九成新' },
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
    categoryId: 4,
    categoryName: '运动',
    supportMail: false,
    publishedAt: '2026-11-11T18:40:00+08:00',
    viewCount: 8,
    seller: seller(92, '老赖', false),
    description: '骑了一年，刹车灵敏，送车锁。仅面交。',
    deliveryModes: ['meetup'],
    campus: campusOf(3),
    category: { id: 4, name: '运动' },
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
    categoryId: 6,
    categoryName: '电脑外设',
    // 揭阳跨市，必须支持邮寄（AC-18）
    supportMail: true,
    publishedAt: '2026-11-10T11:05:00+08:00',
    viewCount: 30,
    seller: seller(93, '揭阳小同学'),
    description: '揭阳校区，跨市只能邮寄，运费到付。',
    deliveryModes: ['mail'],
    campus: campusOf(5),
    category: { id: 6, name: '电脑外设' },
    attributes: { 轴体: '青轴', 连接: '有线', condition: '八成新' },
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
    categoryId: 4,
    categoryName: '运动',
    supportMail: false,
    publishedAt: '2026-11-19T19:00:00+08:00',
    viewCount: 6,
    seller: { id: 1, nickname: '阿青同学', verified: true, avatarUrl: img('阿青', 80, 80) },
    description: '床上学习用，桌面有轻微使用痕迹，仅面交。',
    deliveryModes: ['meetup'],
    campus: campusOf(1),
    category: { id: 4, name: '运动' },
    attributes: { 尺寸: '60×40cm', condition: '九成新' },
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
    categoryId: 8,
    categoryName: '专业课教材',
    supportMail: false,
    publishedAt: '2026-11-05T15:20:00+08:00',
    viewCount: 62,
    seller: seller(94, '物院师兄'),
    description: '已卖给同班同学，留个记录。',
    deliveryModes: ['meetup'],
    campus: campusOf(1),
    category: { id: 8, name: '专业课教材' },
    attributes: { 科目: '大学物理', condition: '七成新' },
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
    categoryId: 4,
    categoryName: '运动',
    supportMail: true,
    publishedAt: '2026-11-02T08:30:00+08:00',
    viewCount: 19,
    seller: seller(95, '番禺同学'),
    description: '本来想卖，后来自己留着用了，先下架。',
    deliveryModes: ['meetup', 'mail'],
    campus: campusOf(4),
    category: { id: 4, name: '运动' },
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
  const q = text.trim()

  /*
   * 真实环境里条件由模型抽取，这里用规则模拟，目的是让 Mock 的行为可预期：
   * 说什么就返回什么，演示时不会出现「问台灯却返回显示器」这种穿帮。
   */
  const keywordRules: Array<[RegExp, string]> = [
    [/显示器|屏幕|monitor/i, '显示器'],
    [/键盘|鼠标/, '键盘'],
    [/教材|课本|书/, '教材'],
    [/台灯|灯/, '台灯'],
    [/自行车|单车/, '自行车'],
    [/桌板|桌子|小桌/, '桌板'],
  ]
  const keywordHit = keywordRules.find(([re]) => re.test(q))
  const keyword = keywordHit?.[1] ?? null
  const priceHit = /(\d{2,5})\s*(?:元|块|以内|以下)/.exec(q)
  const priceMax = priceHit ? Number(priceHit[1]) : null
  const campusHit = mockCampuses.find((c) => q.includes(c.shortName) || q.includes(c.name)) ?? null
  const purpose = /写代码|编程/.test(q)
    ? '编程'
    : /考研|复习/.test(q)
      ? '考研'
      : /游戏/.test(q)
        ? '游戏'
        : null

  // 一个条件都没识别出来 = 没听懂，走关键词降级（AC-13 要演示的就是这种情形）
  const degraded = !keyword && priceMax === null && !campusHit && !purpose

  let rows = mockProducts.filter((p) => p.status === 'on_sale' || p.status === 'reserved')
  if (keyword) rows = rows.filter((p) => p.title.includes(keyword))
  if (priceMax !== null) rows = rows.filter((p) => Number(p.price) <= priceMax)
  if (campusHit) rows = rows.filter((p) => p.campusId === campusHit.id)

  const cards: AgentCard[] = rows.map((p) => {
    const matchedTags: string[] = []
    if (priceMax !== null && Number(p.price) <= priceMax) matchedTags.push(`${priceMax}元以内`)
    matchedTags.push(p.campusShortName)
    // 「在售」已经由角标表达，标签只标异常状态，减少窄屏换行
    if (p.status === 'reserved') matchedTags.push('已被预订')
    return {
      productId: p.id,
      title: p.title,
      price: p.price,
      coverUrl: p.coverUrl,
      campusId: p.campusId,
      campusName: p.campusName,
      campusShortName: p.campusShortName,
      supportMail: p.supportMail,
      status: p.status,
      matchedTags,
      missingFields: p.missingFields ?? [],
      explanation:
        `${p.title} ${p.price} 元，${p.campusShortName}${p.supportMail ? '，可邮寄' : '，仅面交'}` +
        (p.missingFields?.length ? `；没填${p.missingFields.join('、')}，建议先问清` : ''),
    }
  })

  const conditions: AgentCondition[] = []
  if (keyword) conditions.push({ key: 'category', label: keyword, value: keyword })
  if (priceMax !== null) conditions.push({ key: 'priceMax', label: `预算≤${priceMax}元`, value: String(priceMax) })
  if (campusHit) conditions.push({ key: 'campus', label: campusHit.name, value: String(campusHit.id) })
  if (purpose) conditions.push({ key: 'purpose', label: `用途：${purpose}`, value: purpose })

  const lackInfoCount = cards.filter((c) => c.missingFields.length > 0).length
  const reservedCount = cards.filter((c) => c.status === 'reserved').length
  let reply: string
  if (degraded) {
    reply = '没太听懂具体想要什么，先把最近在售的商品都列出来，你再说细一点我就能筛了。'
  } else if (cards.length === 0) {
    reply = `没有同时满足${conditions.map((c) => c.label).join('、')}的商品。要不要放宽预算，或者不限校区看看？`
  } else {
    const parts = [`找到 ${cards.length} 件${keyword ?? '商品'}。`]
    if (reservedCount) parts.push(`其中 ${reservedCount} 件已被预订，可以先联系卖家排队。`)
    if (lackInfoCount) parts.push(`另有 ${lackInfoCount} 件没填关键信息，买之前先问清。`)
    if (!reservedCount && !lackInfoCount) parts.push('条件都符合，可以直接联系卖家。')
    reply = parts.join('')
  }

  return {
    sessionId: '6f1c2a7e9b3d4c5f8a7e6d5c4b3a2910',
    reply,
    conditions,
    rawConditions: {
      campusId: campusHit?.id ?? null,
      campusName: campusHit?.name ?? null,
      categoryId: null,
      priceMax,
      keyword,
      purpose,
    },
    cards,
    missingFields: cards.flatMap((c) => c.missingFields).filter((v, i, a) => a.indexOf(v) === i),
    degraded,
  }
}
