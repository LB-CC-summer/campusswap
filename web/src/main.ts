import { createApp } from 'vue'
import { createPinia } from 'pinia'
// 按需引入：当前只用到 ElMessage 的样式，避免把整个 Element Plus 打进首屏
import 'element-plus/es/components/message/style/css'
// base.css 内部 @import tokens.css，设计令牌与基础样式分开维护（tokens 归设计）
import './styles/base.css'

import App from './App.vue'
import router from './router'
import { setUnauthorizedHandler } from './api/request'
import { useUserStore } from './stores/user'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(router)

// 401 统一处理：清登录态并回登录页，保留原地址以便登录后回跳
setUnauthorizedHandler(() => {
  const user = useUserStore(pinia)
  user.clear()
  const current = router.currentRoute.value
  if (current.name !== 'login') {
    router.replace({ name: 'login', query: { redirect: current.fullPath } })
  }
})

app.mount('#app')

// 刷新页面后恢复登录态（只在本次会话登录过时才请求 /users/me，
// 游客不会因此收到 401 被弹到登录页）
const userStore = useUserStore(pinia)
userStore.restore().catch(() => undefined)
