<script setup lang="ts">
/**
 * F01 登录 / 注册 / 选校区
 *
 * 设计要点：
 * 1. 登录与注册同一页切换 —— 两个入口各自画一半的页面，用户永远找不到另一半。
 * 2. 校区是下拉且选项来自 `GET /campuses`（AC-17）：后台加一个校区，这里立刻出现，前端不改代码。
 * 3. 账号只收校内身份：10 位学号 或 @gdut.edu.cn 邮箱；错误按 bizCode 分开提示，
 *    不笼统丢一句「登录失败」——用户不知道错在哪就只能反复试。
 * 4. 四态：校区加载中（骨架）/ 校区加载失败（可重试）/ 提交中（按钮锁定）/ 失败（错误条）。
 */
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { useCampusStore } from '@/stores/campus'
import { ApiError } from '@/api/error'
import { ApiCode, AuthBizCode } from '@/types/api'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const campusStore = useCampusStore()

const mode = ref<'login' | 'register'>('login')
const submitting = ref(false)
/** 全局错误条（账号密码错、网络失败等），与字段级校验分开 */
const errorText = ref('')
const campusError = ref('')
const campusLoading = ref(false)
/** 字段级错误：blur 后才提示，边输边报红会让人烦 */
const touched = reactive<Record<string, boolean>>({})

const form = reactive({
  account: '',
  password: '',
  confirm: '',
  nickname: '',
  campusId: null as number | null,
})

/* ------------------------------ 校验 ------------------------------ */

const isStudentNo = (v: string) => /^\d{10}$/.test(v)
const isSchoolMail = (v: string) => /^[\w.+-]+@(mail2\.)?gdut\.edu\.cn$/i.test(v)

const errors = computed<Record<string, string>>(() => {
  const e: Record<string, string> = {}
  const account = form.account.trim()

  if (!account) e.account = '请填写学号或学号邮箱'
  else if (!isStudentNo(account) && !isSchoolMail(account))
    e.account = '请填 10 位学号，或 @mail2.gdut.edu.cn 学号邮箱'

  if (!form.password) e.password = '请填写密码'
  else if (mode.value === 'register' && form.password.length < 8) e.password = '密码至少 8 位'
  else if (mode.value === 'login' && form.password.length < 6) e.password = '密码至少 6 位'

  if (mode.value === 'register') {
    if (!form.nickname.trim()) e.nickname = '请填写昵称'
    else if (form.nickname.trim().length < 2 || form.nickname.trim().length > 12)
      e.nickname = '昵称 2–12 个字'
    if (!form.campusId) e.campusId = '请选择所在校区'
    if (!form.confirm) e.confirm = '请再输一遍密码'
    else if (form.confirm !== form.password) e.confirm = '两次输入的密码不一致'
  }
  return e
})

const showError = (field: string) => (touched[field] ? errors.value[field] : '')

const canSubmit = computed(() => Object.keys(errors.value).length === 0 && !submitting.value)

/* ------------------------------ 交互 ------------------------------ */

function switchMode(next: 'login' | 'register') {
  mode.value = next
  errorText.value = ''
  // 切换时清空错误状态，但保留已填的账号密码，减少重复输入
  Object.keys(touched).forEach((k) => delete touched[k])
  form.confirm = ''
}

/** 把后端 bizCode 翻成「用户能照着做」的话 */
function messageOf(e: unknown): string {
  if (!(e instanceof ApiError)) return '操作失败，请稍后重试'
  switch (e.bizCode) {
    case AuthBizCode.ACCOUNT_NOT_FOUND:
      return '这个学号邮箱还没有注册，切到「注册」创建一个'
    case AuthBizCode.PASSWORD_WRONG:
      return '密码不对，请重新输入'
    case AuthBizCode.ACCOUNT_EXISTS:
      return '这个学号邮箱已注册，直接登录即可'
    case AuthBizCode.CAMPUS_DISABLED:
      return '所选校区已停用，请重新选择'
    default:
      break
  }
  if (e.code === ApiCode.TOO_MANY_REQUESTS) return '尝试次数过多，请稍后再试'
  if (e.code === ApiCode.UNPROCESSABLE) return e.message || '填写内容不符合要求，请检查后重试'
  if (e.code === ApiCode.UNAVAILABLE || e.code === ApiCode.UPSTREAM_TIMEOUT)
    return '连不上服务器，请检查网络后重试'
  return e.message || '操作失败，请稍后重试'
}

async function submit() {
  errorText.value = ''
  // 未填完就把所有字段标为已触碰，让每个错误一次性显示出来
  Object.keys(errors.value).forEach((k) => (touched[k] = true))
  if (Object.keys(errors.value).length) return

  submitting.value = true
  try {
    if (mode.value === 'login') {
      await userStore.login({ account: form.account.trim(), password: form.password })
    } else {
      await userStore.register({
        account: form.account.trim(),
        password: form.password,
        nickname: form.nickname.trim(),
        campusId: form.campusId as number,
      })
    }
    // 登录后回跳来源页；没有来源就去集市
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    router.replace(redirect)
  } catch (e) {
    errorText.value = messageOf(e)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------ 校区字典 ------------------------------ */

async function loadCampuses() {
  campusError.value = ''
  campusLoading.value = true
  try {
    await campusStore.ensureLoaded()
  } catch {
    campusError.value = '校区列表加载失败'
  } finally {
    campusLoading.value = false
  }
}

// 注册态才需要校区；默认切到注册前不白跑一次接口
watch(mode, (m) => {
  if (m === 'register' && !campusStore.loaded && !campusLoading.value) loadCampuses()
})

onMounted(() => {
  // 已登录还进登录页：直接送回集市，避免重复登录
  if (userStore.isLoggedIn) router.replace('/')
  campusStore.ensureLoaded().catch(() => undefined)
})
</script>

<template>
  <div class="login">
    <div class="login__inner">
      <p class="login__brand">校易集 · CampusSwap</p>

      <div class="login__card card">
        <h1 class="login__title">{{ mode === 'login' ? '登录' : '注册' }}</h1>
        <p class="login__sub muted">广东工业大学校内二手交易平台</p>

        <div class="seg" role="tablist" aria-label="登录或注册">
          <button
            type="button"
            role="tab"
            :aria-selected="mode === 'login'"
            :class="{ 'is-active': mode === 'login' }"
            @click="switchMode('login')"
          >
            登录
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="mode === 'register'"
            :class="{ 'is-active': mode === 'register' }"
            @click="switchMode('register')"
          >
            注册
          </button>
        </div>

        <form class="login__form" novalidate @submit.prevent="submit">
          <label class="f">
            <span class="f__label">学号 / 学号邮箱</span>
            <input
              v-model="form.account"
              class="f__input"
              :class="{ 'is-invalid': showError('account') }"
              type="text"
              inputmode="text"
              autocomplete="username"
              placeholder="3224004307 或 xxx@mail2.gdut.edu.cn"
              @blur="touched.account = true"
            />
            <span v-if="showError('account')" class="f__err">{{ showError('account') }}</span>
          </label>

          <label class="f">
            <span class="f__label">密码</span>
            <input
              v-model="form.password"
              class="f__input"
              :class="{ 'is-invalid': showError('password') }"
              type="password"
              :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
              :placeholder="mode === 'login' ? '请输入密码' : '至少 8 位'"
              @blur="touched.password = true"
            />
            <span v-if="showError('password')" class="f__err">{{ showError('password') }}</span>
          </label>

          <template v-if="mode === 'register'">
            <label class="f">
              <span class="f__label">昵称</span>
              <input
                v-model="form.nickname"
                class="f__input"
                :class="{ 'is-invalid': showError('nickname') }"
                type="text"
                maxlength="12"
                autocomplete="nickname"
                placeholder="只展示昵称，不展示真实姓名"
                @blur="touched.nickname = true"
              />
              <span v-if="showError('nickname')" class="f__err">{{ showError('nickname') }}</span>
            </label>

            <label class="f">
              <span class="f__label">所在校区</span>
              <select
                v-model="form.campusId"
                class="f__input"
                :class="{ 'is-invalid': showError('campusId') }"
                :disabled="campusLoading"
                @blur="touched.campusId = true"
              >
                <option :value="null" disabled>
                  {{ campusLoading ? '校区加载中…' : '请选择校区' }}
                </option>
                <!-- 选项全部来自 GET /campuses，前端不硬编码校区名（AC-17） -->
                <option v-for="c in campusStore.options" :key="c.value" :value="c.value">
                  {{ c.label }}
                </option>
              </select>
              <span v-if="showError('campusId')" class="f__err">{{ showError('campusId') }}</span>
              <span v-else-if="campusError" class="f__err">
                {{ campusError }}，<button type="button" class="link" @click="loadCampuses">重试</button>
              </span>
            </label>

            <label class="f">
              <span class="f__label">确认密码</span>
              <input
                v-model="form.confirm"
                class="f__input"
                :class="{ 'is-invalid': showError('confirm') }"
                type="password"
                autocomplete="new-password"
                placeholder="再输一遍密码"
                @blur="touched.confirm = true"
              />
              <span v-if="showError('confirm')" class="f__err">{{ showError('confirm') }}</span>
            </label>
          </template>

          <p v-if="errorText" class="login__error" role="alert">{{ errorText }}</p>

          <button class="btn btn--primary btn--block" type="submit" :disabled="submitting">
            {{ submitting ? (mode === 'login' ? '登录中…' : '注册中…') : mode === 'login' ? '登录' : '注册并登录' }}
          </button>
        </form>

        <p class="login__note">
          使用学号邮箱完成校内认证。认证后只展示「已认证 · 广工」徽章，<b>不展示学号或邮箱</b>。
        </p>
      </div>

      <RouterLink class="login__guest" to="/">先随便逛逛，不登录 →</RouterLink>
    </div>
  </div>
</template>

<style scoped>
.login {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-24) var(--space-16);
  background: var(--color-bg-page-subtle);
}

.login__inner {
  width: 100%;
  max-width: 380px;
}

.login__brand {
  margin: 0 0 var(--space-16);
  text-align: center;
  font-size: var(--font-size-sm);
  letter-spacing: 0.08em;
  color: var(--color-text-3);
}

.login__card {
  padding: var(--space-24) var(--space-20);
  display: flex;
  flex-direction: column;
  gap: var(--space-10);
}

.login__title {
  margin: 0;
  font-size: var(--font-size-3xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-1);
}

.login__sub {
  margin: calc(var(--space-4) * -1) 0 0;
  font-size: var(--font-size-sm);
}

/* 分段控件：登录 / 注册 */
.seg {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-4);
  padding: 3px;
  border-radius: var(--radius-lg);
  background: var(--color-surface-segmented);
}

.seg button {
  height: 32px;
  border: 0;
  border-radius: var(--radius-sm);
  background: none;
  color: var(--color-text-2);
  font-size: var(--font-size-md);
  font-family: inherit;
  cursor: pointer;
}

.seg button.is-active {
  background: var(--color-surface);
  color: var(--color-text-1);
  font-weight: var(--font-weight-medium);
  box-shadow: var(--shadow-card);
}

.login__form {
  display: flex;
  flex-direction: column;
  gap: var(--space-12);
  margin-top: var(--space-4);
}

.f {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}

.f__label {
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.f__input {
  height: 40px;
  padding: 0 var(--space-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-size: var(--font-size-base);
  font-family: inherit;
}

.f__input::placeholder {
  color: var(--color-text-4);
}

.f__input:focus {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px var(--color-primary-weak);
}

.f__input.is-invalid {
  border-color: var(--color-danger);
}

.f__input:disabled {
  background: var(--color-surface-subtle);
  color: var(--color-text-4);
}

/* select 去掉系统下拉箭头后自己画，保证窄屏一致 */
select.f__input {
  appearance: none;
  background-image: linear-gradient(45deg, transparent 50%, var(--color-text-3) 50%),
    linear-gradient(135deg, var(--color-text-3) 50%, transparent 50%);
  background-position: calc(100% - 17px) 17px, calc(100% - 12px) 17px;
  background-size: 5px 5px, 5px 5px;
  background-repeat: no-repeat;
  padding-right: var(--space-30);
}

.f__err {
  font-size: var(--font-size-xs);
  color: var(--color-danger);
}

.login__error {
  margin: 0;
  padding: var(--space-8) var(--space-10);
  border-radius: var(--radius-sm);
  background: var(--color-warning-bg);
  color: var(--color-warning-fg);
  font-size: var(--font-size-sm);
  line-height: var(--leading-normal);
}

.login__note {
  margin: var(--space-4) 0 0;
  font-size: var(--font-size-xs);
  color: var(--color-text-3);
  line-height: var(--leading-normal);
}

.login__note b {
  font-weight: var(--font-weight-medium);
  color: var(--color-text-2);
}

.link {
  padding: 0;
  border: 0;
  background: none;
  color: var(--color-link);
  font-size: inherit;
  font-family: inherit;
  text-decoration: underline;
  cursor: pointer;
}

.login__guest {
  display: block;
  margin-top: var(--space-16);
  text-align: center;
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
  text-decoration: none;
}

.login__guest:hover {
  color: var(--color-primary);
}
</style>
