<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { useCampusStore } from '@/stores/campus'

const route = useRoute()
const router = useRouter()
const user = useUserStore()
const campus = useCampusStore()

const mode = ref<'login' | 'register'>('login')
const account = ref('')
const password = ref('')
const nickname = ref('')
const campusId = ref<number | null>(null)
const submitting = ref(false)
const error = ref('')

async function submit() {
  error.value = ''
  if (!account.value.trim() || !password.value) {
    error.value = '请填写账号和密码'
    return
  }
  if (mode.value === 'register' && !campusId.value) {
    error.value = '请选择所在校区'
    return
  }
  submitting.value = true
  try {
    await user.login(account.value.trim(), password.value)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    router.replace(redirect)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '登录失败，请检查账号密码'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login">
    <div class="login__card card">
      <h1 class="login__title">{{ mode === 'login' ? '登录校易集' : '注册校易集' }}</h1>
      <p class="login__sub muted">广东工业大学校园二手交易平台</p>

      <div class="login__tabs">
        <button type="button" :class="{ 'is-active': mode === 'login' }" @click="mode = 'login'">登录</button>
        <button type="button" :class="{ 'is-active': mode === 'register' }" @click="mode = 'register'">注册</button>
      </div>

      <label class="f">
        <span class="f__label">学号邮箱</span>
        <input v-model="account" class="f__input" type="text" placeholder="例如 3224xxxxxx@mail2.gdut.edu.cn" />
      </label>

      <label class="f">
        <span class="f__label">密码</span>
        <input v-model="password" class="f__input" type="password" placeholder="至少 8 位" />
      </label>

      <template v-if="mode === 'register'">
        <label class="f">
          <span class="f__label">昵称</span>
          <input v-model="nickname" class="f__input" type="text" placeholder="只展示昵称，不展示真实姓名" />
        </label>

        <label class="f">
          <span class="f__label">所在校区</span>
          <select v-model="campusId" class="f__input">
            <option :value="null">请选择校区</option>
            <!-- 校区选项来自后端，后台新增校区后此处自动出现（AC-17） -->
            <option v-for="c in campus.options" :key="c.value" :value="c.value">{{ c.label }}</option>
          </select>
        </label>
      </template>

      <p v-if="error" class="login__error" role="alert">{{ error }}</p>

      <button class="btn btn--primary btn--block" type="button" :disabled="submitting" @click="submit">
        {{ submitting ? '处理中…' : mode === 'login' ? '登录' : '注册并登录' }}
      </button>

      <p class="login__note">
        使用学号邮箱完成校内认证，认证后仅展示「已认证 · 广工」徽章，不展示学号或邮箱。
      </p>
    </div>
  </div>
</template>

<style scoped>
.login {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 24px;
  background: var(--bg-page);
}

.login__card {
  width: 100%;
  max-width: 380px;
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.login__title {
  margin: 0;
  font-size: 19px;
  font-weight: 500;
}

.login__sub {
  margin: -8px 0 0;
  font-size: 12px;
}

.login__tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  padding: 3px;
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
}

.login__tabs button {
  height: 32px;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--text-2);
  font-size: 13px;
  cursor: pointer;
}

.login__tabs button.is-active {
  background: var(--bg-card);
  color: var(--text-1);
  box-shadow: var(--shadow-card);
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.f__label {
  font-size: 12px;
  color: var(--text-2);
}

.f__input {
  height: 38px;
  padding: 0 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  font-size: 13px;
  font-family: inherit;
  background: var(--bg-card);
}

.f__input:focus {
  outline: none;
  border-color: var(--brand-500);
}

.login__error {
  margin: 0;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  background: var(--danger-bg);
  color: var(--danger);
  font-size: 12px;
}

.login__note {
  margin: 0;
  font-size: 11px;
  color: var(--text-3);
  line-height: 1.6;
}
</style>
