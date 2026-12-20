<script setup lang="ts">
/**
 * F01 登录 / 注册 / 选校区
 *
 * 契约对齐（2026-12-01 定稿）：
 * - 注册 `POST /auth/register` 不收 token，成功后切回登录态让用户登录一次；
 * - 登录 `POST /auth/login` 返回 `data.token`，之后所有请求带 Bearer；
 * - 登录失败统一 401 一句「账号或密码错误」，不区分账号不存在还是密码错；
 * - 校区下拉选项来自 `GET /campuses`（AC-17），后台加校区这里自动出现。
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
/** 密码显隐：默认隐藏，点右侧眼睛才显示明文，避免当众输错也不知道 */
const showPassword = ref(false)
const showConfirm = ref(false)
/** 全局错误条（账号密码错、网络失败等），与字段级校验分开 */
const errorText = ref('')
/** 注册成功后的提示条，要求用户用刚注册的邮箱登录一次 */
const successText = ref('')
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

/** 契约：account 传完整校内邮箱，不接受裸学号 */
const isSchoolMail = (v: string) => /^[\w.+-]+@(mail2\.)?gdut\.edu\.cn$/i.test(v)
const MAIL_HINT = '请填写完整校内邮箱，如 3224004307@mail2.gdut.edu.cn'

const errors = computed<Record<string, string>>(() => {
  const e: Record<string, string> = {}
  const account = form.account.trim()

  if (!account) e.account = '请输入学号邮箱'
  else if (/^\d{10}$/.test(account)) e.account = '登录用完整邮箱，不是学号：' + account + '@mail2.gdut.edu.cn'
  else if (!isSchoolMail(account)) e.account = MAIL_HINT

  if (!form.password) e.password = '请输入密码'
  else if (mode.value === 'register' && form.password.length < 8) e.password = '密码至少 8 位'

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

/* ------------------------------ 交互 ------------------------------ */

function switchMode(next: 'login' | 'register') {
  mode.value = next
  errorText.value = ''
  successText.value = ''
  showPassword.value = false
  showConfirm.value = false
  Object.keys(touched).forEach((k) => delete touched[k])
  form.confirm = ''
}

/** 把后端 bizCode 翻成「用户能照着做」的话；401 用统一文案，不自行拆因 */
function messageOf(e: unknown): string {
  if (!(e instanceof ApiError)) return '操作失败，请稍后重试'
  switch (e.bizCode) {
    case AuthBizCode.ACCOUNT_EXISTS:
      return '这个邮箱已注册，直接登录即可'
    case AuthBizCode.CAMPUS_DISABLED:
      return '所选校区已停用，请重新选择'
    case AuthBizCode.ACCOUNT_DISABLED:
      return '该账号已被停用，请联系管理员'
    case AuthBizCode.INVALID_PARAM:
      return e.message || '填写内容不符合要求，请检查后重试'
    default:
      break
  }
  if (e.code === ApiCode.TOO_MANY_REQUESTS) return '尝试次数过多，请稍后再试'
  if (e.code === ApiCode.UNAVAILABLE || e.code === ApiCode.UPSTREAM_TIMEOUT)
    return '连不上服务器，请检查网络后重试'
  // 401 按 UI 口径统一成一句，前后端都不区分「账号不存在」与「密码错」
  if (e.code === ApiCode.UNAUTHORIZED) return '账号或密码不正确，请检查后重试'
  return e.message || '操作失败，请稍后重试'
}

async function submit() {
  errorText.value = ''
  successText.value = ''
  Object.keys(errors.value).forEach((k) => (touched[k] = true))
  if (Object.keys(errors.value).length) return

  submitting.value = true
  try {
    if (mode.value === 'login') {
      await userStore.login({ account: form.account.trim(), password: form.password })
      const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
      router.replace(redirect)
    } else {
      const account = form.account.trim()
      await userStore.register({
        account,
        password: form.password,
        nickname: form.nickname.trim(),
        campusId: form.campusId as number,
      })
      // 注册不发令牌：切回登录态，把邮箱填好，让用户输一次密码
      mode.value = 'login'
      form.account = account
      form.password = ''
      form.confirm = ''
      Object.keys(touched).forEach((k) => delete touched[k])
      successText.value = '注册成功，请用这个邮箱登录'
    }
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

// 注册态才需要校区，切过去再拉，避免登录页白跑一次接口
watch(mode, (m) => {
  if (m === 'register' && !campusStore.loaded && !campusLoading.value) loadCampuses()
})

onMounted(async () => {
  // 已登录还进登录页：直接送回集市（有 redirect 就回原页面）
  const back = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
  if (userStore.isLoggedIn) {
    router.replace(back)
    return
  }
  // 带着有效 token 刷新到登录页时，恢复完也不该停在登录页
  await userStore.restore()
  if (userStore.isLoggedIn) router.replace(back)
})
</script>

<template>
  <div class="login">
    <div class="login__inner">
      <p class="login__brand">校易集 · CampusSwap · 广工人的闲置集市</p>

      <div class="login__card card">
        <h1 class="login__title">{{ mode === 'login' ? '欢迎来到校易集' : '注册校易集账号' }}</h1>
        <p class="login__sub muted">让闲置，遇见新同学。</p>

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
            <span class="f__label">账号</span>
            <input
              v-model="form.account"
              class="f__input"
              :class="{ 'is-invalid': showError('account') }"
              type="email"
              inputmode="email"
              autocomplete="username"
              placeholder="学号邮箱，如 3224004307@mail2.gdut.edu.cn"
              @blur="touched.account = true"
            />
            <span v-if="showError('account')" class="f__err">{{ showError('account') }}</span>
          </label>

          <div class="f">
            <label class="f__label" for="login-password">密码</label>
            <div class="pwd">
              <input
                id="login-password"
                v-model="form.password"
                class="f__input pwd__input"
                :class="{ 'is-invalid': showError('password') }"
                :type="showPassword ? 'text' : 'password'"
                :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
                :placeholder="mode === 'login' ? '请输入密码' : '至少 8 位'"
                @blur="touched.password = true"
              />
              <button
                type="button"
                class="pwd__toggle"
                :aria-label="showPassword ? '隐藏密码' : '显示密码'"
                :aria-pressed="showPassword"
                :title="showPassword ? '隐藏密码' : '显示密码'"
                @click="showPassword = !showPassword"
              >
                <svg v-if="showPassword" viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12Z" />
                  <circle cx="12" cy="12" r="3.2" />
                  <path d="M3.5 3.5l17 17" />
                </svg>
                <svg v-else viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12Z" />
                  <circle cx="12" cy="12" r="3.2" />
                </svg>
              </button>
            </div>
            <span v-if="showError('password')" class="f__err">{{ showError('password') }}</span>
          </div>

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

            <div class="f">
              <label class="f__label" for="login-confirm">确认密码</label>
              <div class="pwd">
                <input
                  id="login-confirm"
                  v-model="form.confirm"
                  class="f__input pwd__input"
                  :class="{ 'is-invalid': showError('confirm') }"
                  :type="showConfirm ? 'text' : 'password'"
                  autocomplete="new-password"
                  placeholder="再输一遍密码"
                  @blur="touched.confirm = true"
                />
                <button
                  type="button"
                  class="pwd__toggle"
                  :aria-label="showConfirm ? '隐藏密码' : '显示密码'"
                  :aria-pressed="showConfirm"
                  :title="showConfirm ? '隐藏密码' : '显示密码'"
                  @click="showConfirm = !showConfirm"
                >
                  <svg v-if="showConfirm" viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12Z" />
                    <circle cx="12" cy="12" r="3.2" />
                    <path d="M3.5 3.5l17 17" />
                  </svg>
                  <svg v-else viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12Z" />
                    <circle cx="12" cy="12" r="3.2" />
                  </svg>
                </button>
              </div>
              <span v-if="showError('confirm')" class="f__err">{{ showError('confirm') }}</span>
            </div>
          </template>

          <p v-if="errorText" class="login__error" role="alert">{{ errorText }}</p>
          <p v-if="successText" class="login__ok" role="status">{{ successText }}</p>

          <button class="btn btn--primary btn--block" type="submit" :disabled="submitting">
            {{ submitting ? (mode === 'login' ? '登录中…' : '注册中…') : mode === 'login' ? '登录，进入集市' : '完成注册' }}
          </button>
        </form>

        <!--
          只在注册时出现：登录时用户还没填学号邮箱，讲「不展示学号」没有信息量，
          反而会和下面的协议提示挤成两行免责声明。
          注意别在这里承诺「站内沟通」——聊天本期未上线，说了就是空头支票。
        -->
        <p v-if="mode === 'register'" class="login__note">
          <b>学号和邮箱不会展示给其他同学</b>，只显示认证徽章。是否交换联系方式，由你决定。
        </p>
        <p class="login__policy">{{ mode === 'login' ? '登录' : '注册' }}即表示同意用户协议与隐私政策。</p>
      </div>

      <RouterLink class="login__guest" to="/">先随便逛逛，不登录 →</RouterLink>
      <p class="login__footer">广东工业大学 · 五校区学生专属</p>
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

.login__footer {
  margin: var(--space-16) 0 0;
  text-align: center;
  font-size: var(--font-size-2xs);
  color: var(--color-text-4);
}

.login__policy {
  margin: var(--space-6) 0 0;
  text-align: center;
  font-size: var(--font-size-2xs);
  color: var(--color-text-4);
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

/* 密码框右侧的眼睛按钮：只切换明文/圆点，不改变校验与提交字段 */
.pwd {
  position: relative;
  display: flex;
}

.pwd__input {
  flex: 1;
  min-width: 0;
  padding-right: 42px;
}

.pwd__toggle {
  position: absolute;
  top: 0;
  right: 0;
  width: 40px;
  height: 40px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: var(--radius-lg);
  background: transparent;
  color: var(--color-text-3);
  cursor: pointer;
}

.pwd__toggle:hover {
  color: var(--color-text-1);
}

.pwd__toggle:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: -2px;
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

/* select 去掉系统箭头后自己画，保证窄屏一致 */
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

/* 成功态用主色的浅底，与警示条明显区分：一个是「出错了」，一个是「可以做下一步」 */
.login__ok {
  margin: 0;
  padding: var(--space-8) var(--space-10);
  border-radius: var(--radius-sm);
  background: var(--color-primary-weak);
  color: var(--color-primary);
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
