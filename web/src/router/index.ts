import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

/**
 * Alpha 冲刺路由表
 * -----------------------------------------------------------------------------
 * 范围按《第三次作业 · Alpha 冲刺任务清单》收敛为 4 个 P0 页面 + 1 个 P1 页面：
 *
 *   F01 /login           登录 / 注册 / 选校区        P0
 *   F02 /                集市列表 + 三项筛选         P0
 *   F05 /product/:id     商品详情                   P0
 *   F06 /publish         发布闲置                   P1（图片上传有余量再做）
 *   —   /agent           智能找物                   P1（先 SQL 版，再接模型）
 *
 * 本期不做（写进冲刺总结的「不足」）：站内聊天、交易闭环、商品对比、
 * 我的发布 / 收藏 / 求购、后台五个页面。旧路径全部重定向到集市，
 * 避免第二轮作业的链接在演示时跳到空白页。
 *
 * meta.requiresAuth  需要登录，未登录跳 /login 并带 redirect
 * meta.title         页面标题（写入 document.title）
 * meta.stage         本期是否纳入交付：p0 / p1 / out
 */
const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/Login.vue'),
    meta: { title: '登录 / 注册', stage: 'p0' },
  },

  {
    path: '/',
    component: () => import('@/layouts/DefaultLayout.vue'),
    children: [
      {
        path: '',
        name: 'market',
        component: () => import('@/views/Market.vue'),
        meta: { title: '集市', stage: 'p0' },
      },
      {
        path: 'product/:id',
        name: 'product-detail',
        component: () => import('@/views/ProductDetail.vue'),
        meta: { title: '商品详情', stage: 'p0' },
      },
      {
        path: 'publish',
        name: 'publish',
        component: () => import('@/views/Publish.vue'),
        meta: { title: '发布闲置', requiresAuth: true, stage: 'p1' },
      },
      {
        path: 'agent',
        name: 'agent',
        component: () => import('@/views/Agent.vue'),
        // 后端 POST /api/ai/search 依赖 get_current_user，游客进门必 401；
        // 教程 2.3 也写「未登录会被带到登录页」，由守卫在这里拦，别让用户点了示例才报错
        meta: { title: '智能找物', requiresAuth: true, stage: 'p1' },
      },
      {
        /*
         * 「我的」页：账号信息 + 我的发布 / 我的收藏 / 安全提示入口（12/19 补齐 W-1/W-2）。
         * 第四个 tab 入口 12/16 已加（W-4），见 DefaultLayout.vue。
         */
        path: 'me',
        name: 'me',
        component: () => import('@/views/Me.vue'),
        meta: { title: '我的', requiresAuth: true, stage: 'p0' },
      },
      {
        // W-1 我的发布：只列当前登录用户自己的商品（含草稿、在售）
        path: 'me/publish',
        name: 'my-publish',
        component: () => import('@/views/MyPublish.vue'),
        meta: { title: '我的发布', requiresAuth: true, stage: 'p0' },
      },
      {
        // W-2 我的收藏：当前登录用户的收藏列表
        path: 'me/favorites',
        name: 'my-favorites',
        component: () => import('@/views/MyFavorites.vue'),
        meta: { title: '我的收藏', requiresAuth: true, stage: 'p0' },
      },
      {
        // W-3：安全提示原来是 redirect 回首页（等于点进去没内容），改成静态说明页
        path: 'safety',
        name: 'safety',
        component: () => import('@/views/Safety.vue'),
        meta: { title: '安全提示', stage: 'p0' },
      },
    ],
  },

  // 本期不做的页面：保留路径但重定向，防止旧链接白屏
  { path: '/messages/:rest(.*)*', redirect: '/' },
  { path: '/messages', redirect: '/' },
  { path: '/trades', redirect: '/' },
  { path: '/compare', redirect: '/' },
  { path: '/me/:rest(.*)*', redirect: '/' },
  { path: '/admin/:rest(.*)*', redirect: '/' },
  { path: '/admin', redirect: '/' },

  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/Placeholder.vue'),
    meta: { title: '页面不存在', stage: 'out' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

// 守卫：未登录 → 登录页并记住来源
router.beforeEach(async (to) => {
  const { useUserStore } = await import('@/stores/user')
  const user = useUserStore()

  const pageTitle = typeof to.meta.title === 'string' ? to.meta.title : ''
  document.title = pageTitle ? `${pageTitle} · 校易集` : '校易集 CampusSwap'

  // 刷新页面后 store 是空的；只要本地有令牌就尝试恢复会话，
  // 否则带着有效令牌刷新详情页/集市会被当成游客（点收藏又被踢去登录），
  // 需要登录的页面也会误判。无令牌时 restore 不发请求。
  await user.restore()

  if (to.meta.requiresAuth && !user.isLoggedIn) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  return true
})

export default router
