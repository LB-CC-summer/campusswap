<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import StateBlock from '@/components/StateBlock.vue'
import {
  addFavorite,
  createReport,
  favoriteReady,
  getProduct,
  removeFavorite,
  reportReady,
} from '@/api'
import { ApiError } from '@/api/request'
import { useCompareStore } from '@/stores/compare'
import { useUserStore } from '@/stores/user'
import { productStatusText } from '@/utils/status'
import { attributeLabel, attributeValue } from '@/utils/attributes'
import { reportReasonText } from '@/types/api'
import type { ProductDetail, ProductStatus, ReportReason } from '@/types/api'

const route = useRoute()
const router = useRouter()
const user = useUserStore()
const compare = useCompareStore()

type LoadState = 'loading' | 'ready' | 'error' | 'notfound'
const state = ref<LoadState>('loading')
const product = ref<ProductDetail | null>(null)
const activeImage = ref(0)
const errMsg = ref('')

/** 优先用后端下发的 isOwner（更权威），未提供时退回比对卖家 id */
const isOwner = computed(
  () => product.value?.isOwner ?? (!!product.value && user.user?.userId === product.value.seller.id),
)

const priceText = computed(() => {
  const n = Number(product.value?.price ?? 0)
  return n === 0 ? '免费赠送' : `¥${n.toFixed(2).replace(/\.00$/, '')}`
})

/**
 * 四种商品状态各一版（走查记录对详情页的硬要求）：
 * 在售 / 已预订 / 已售出 / 已下架，用四套标签配色 + 一句说明条，
 * 而不是只靠一个角标让用户自己猜「还能不能买」。
 */
const STATUS_VIEW: Record<ProductStatus, { cls: string; tip: string }> = {
  draft: { cls: 'tag', tip: '这是你还没发布的草稿，只有你自己能看见。' },
  on_sale: { cls: 'tag--sale', tip: '' },
  reserved: {
    cls: 'tag--booking',
    tip: '已有同学申请并锁定这件商品，交易完成前不能再申请；有疑问可以先咨询卖家。',
  },
  sold: { cls: 'tag--sold', tip: '这件商品已经卖出，可以回集市看看同校区的其他闲置。' },
  removed: { cls: 'tag--off', tip: '卖家已下架这件商品，暂时不打算出售。' },
}

const statusView = computed(() => STATUS_VIEW[product.value?.status ?? 'on_sale'])

/** 主按钮文案随状态变化：只有「在售」可点，其余状态一律置灰并说明原因 */
const primaryAction = computed(() => {
  const p = product.value
  if (!p) return { text: '立即购买', disabled: true }
  if (isOwner.value) {
    return p.status === 'draft'
      ? { text: '草稿未发布', disabled: true }
      : { text: '这是我发布的商品', disabled: true }
  }
  switch (p.status) {
    case 'on_sale':
      return { text: '立即购买', disabled: false }
    case 'reserved':
      return { text: '已被他人预订', disabled: true }
    case 'sold':
      return { text: '已售出', disabled: true }
    case 'removed':
      return { text: '已下架', disabled: true }
    default:
      return { text: '暂不可交易', disabled: true }
  }
})

/**
 * 「咨询卖家」的能力降级：后端用 canContact 一次性表达
 * 「非本人 + 商品未结束 + 未被拉黑 + 未被禁用」，前端不要自己拼条件。
 *
 * 但**游客**的 canContact 恒为 false（后端要登录才算得出），不能因此把按钮禁掉、
 * 还提示「对方暂不接收消息」——那是另一件事。游客点进去会提示登录。
 */
const consultDisabled = computed(() => {
  const p = product.value
  if (!p) return true
  if (p.status === 'sold' || p.status === 'removed') return true
  return user.isLoggedIn && !p.canContact
})
const consultHint = computed(() => {
  const p = product.value
  if (!p || isOwner.value) return '' // 自己的商品不渲染咨询按钮，也就无需解释
  if (p.status === 'sold' || p.status === 'removed') return '商品已结束，无法发起咨询'
  if (user.isLoggedIn && !p.canContact) return '对方暂不接收消息'
  return ''
})

const attrRows = computed(() => {
  const attrs = product.value?.attributes ?? {}
  const filled = Object.entries(attrs).map(([k, v]) => ({
    // 键名是后端自由定义的英文标识，必须走映射表，否则详情页会显示 "edition"、"has_notes"；
    // 布尔值也走 attributeValue（true → 有笔记 / 是），不要直接 String(v) 露出 "true"。
    label: attributeLabel(k),
    value: attributeValue(k, v),
    missing: false,
  }))
  const missing = (product.value?.missingFields ?? []).map((label) => ({
    label,
    value: '未填写',
    missing: true,
  }))
  return [...filled, ...missing]
})

const deliveryText = computed(() => {
  const modes = product.value?.deliveryModes ?? []
  if (modes.includes('meetup') && modes.includes('mail')) return '可面交 · 可邮寄'
  if (modes.includes('mail')) return '仅邮寄'
  if (modes.includes('meetup')) return '仅面交'
  return '未填写'
})

/** 图片按 sortNo 排；detail 没图时退回列表封面，两者都没有则显示占位块 */
const images = computed(() => {
  const list = (product.value?.images ?? [])
    .slice()
    .sort((a, b) => a.sortNo - b.sortNo)
    .map((i) => i.url)
    .filter(Boolean)
  if (list.length) return list
  return product.value?.coverUrl ? [product.value.coverUrl] : []
})

async function load() {
  state.value = 'loading'
  try {
    product.value = await getProduct(Number(route.params.id))
    activeImage.value = 0
    state.value = 'ready'
  } catch (e) {
    if (e instanceof ApiError && e.code === 404) {
      state.value = 'notfound'
    } else {
      errMsg.value = e instanceof Error ? e.message : '请求失败'
      state.value = 'error'
    }
  }
}

onMounted(load)

function goLogin() {
  router.push({ name: 'login', query: { redirect: route.fullPath } })
}

/** 直接打开详情链接时没有上一页，退回集市而不是卡死 */
function goBack() {
  if (window.history.length > 1) router.back()
  else router.push({ name: 'market' })
}

/* ------------------------------- 收藏 ------------------------------- */

const favLoading = ref(false)

/**
 * 乐观更新：先变色再发请求。
 * 收藏是高频轻操作，等 300ms 才变色会让人以为没点上；失败再回滚。
 *
 * 收藏不在 P0 清单里，后端也没实现：真实模式下直接提示「暂未开放」，
 * 不发请求——否则每次都弹一个 404，看着像功能坏了。
 */
async function toggleFavorite() {
  const p = product.value
  if (!p) return
  if (!favoriteReady) {
    ElMessage.info('收藏功能将在 beta 阶段开放')
    return
  }
  if (!user.isLoggedIn) return goLogin()
  if (favLoading.value) return

  const next = !p.isFavorited
  p.isFavorited = next
  favLoading.value = true
  try {
    if (next) {
      await addFavorite(p.id)
      ElMessage.success('已收藏，可在「我的」里查看')
    } else {
      await removeFavorite(p.id)
      ElMessage.success('已取消收藏')
    }
  } catch (e) {
    p.isFavorited = !next
    ElMessage.error(e instanceof Error ? e.message : '操作失败，请重试')
  } finally {
    favLoading.value = false
  }
}

/* ------------------------------- 咨询 ------------------------------- */

/**
 * 站内聊天不在本期范围（路由里没有 Chat 页），所以这里不能真跳转——
 * 往一个不存在的路由 push 只会静默失败，用户点了没反应，比置灰还糟。
 * 与「立即购买」同一口径：按钮保留，点击说明何时开放。
 */
function consult() {
  if (!product.value) return
  if (consultDisabled.value) {
    ElMessage.warning(consultHint.value || '当前无法发起咨询')
    return
  }
  if (!user.isLoggedIn) return goLogin()
  ElMessage.info('站内聊天将在 beta 阶段开放')
}

/* ------------------------------- 立即购买 ----------------------------- */

/**
 * 本期不做交易闭环（D-05）：按钮保留「立即购买」，点击只弹轻提示。
 * 不跳转、不打开下单流程、不置灰、不改文案——这是和 UI、PM 对齐过的口径。
 * 交易接口仍然保留在 api 层，等 beta 阶段接回来即可。
 */
function buy() {
  if (primaryAction.value.disabled) return
  ElMessage.info('交易功能将在 beta 阶段开放')
}

function toggleCompare() {
  if (!product.value) return
  const ok = compare.toggle(product.value.id)
  if (!ok) ElMessage.warning(`最多只能对比 ${compare.MAX} 件商品`)
}

/* ------------------------------- 举报 ------------------------------- */

const reportOpen = ref(false)
const reportReason = ref<ReportReason | ''>('')
const reportDetail = ref('')
const reportLoading = ref(false)

const REASONS = Object.keys(reportReasonText) as ReportReason[]

/** 弹层打开时锁住背景滚动：手机上不锁会出现「划弹层、页面跟着动」 */
watch(reportOpen, (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
})
onBeforeUnmount(() => {
  document.body.style.overflow = ''
})

/**
 * 举报本期不做：真实模式下不开弹层、不发请求，只提示。
 * （弹层保留是因为 Mock 演示还要看五档原因与「其他」必填的交互；
 * 等按文档 03 统一路径与原因枚举后再打开 reportReady。）
 */
function openReport() {
  if (!reportReady) {
    ElMessage.info('举报功能将在 beta 阶段开放')
    return
  }
  if (!user.isLoggedIn) return goLogin()
  reportReason.value = ''
  reportDetail.value = ''
  reportOpen.value = true
}

async function submitReport() {
  const p = product.value
  if (!p) return
  if (!reportReason.value) {
    ElMessage.warning('请先选择举报原因')
    return
  }
  if (reportReason.value === 'other' && !reportDetail.value.trim()) {
    ElMessage.warning('选择「其他」时请补充说明')
    return
  }

  reportLoading.value = true
  try {
    await createReport({
      targetType: 'product',
      targetId: p.id,
      reason: reportReason.value,
      detail: reportDetail.value.trim() || undefined,
    })
    reportOpen.value = false
    ElMessage.success('已提交，平台会在 1 个工作日内处理')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '提交失败，请稍后重试')
  } finally {
    reportLoading.value = false
  }
}
</script>

<template>
  <div class="page detail">
    <StateBlock v-if="state === 'loading'" state="loading" :rows="3" />

    <StateBlock v-else-if="state === 'error'" state="error" :desc="errMsg" @retry="load" />

    <StateBlock
      v-else-if="state === 'notfound'"
      state="empty"
      title="该商品已不存在"
      desc="可能已被卖家下架或删除。"
    >
      <template #actions>
        <router-link class="btn btn--primary" :to="{ name: 'market' }">返回集市</router-link>
      </template>
    </StateBlock>

    <template v-else-if="product">
      <button class="back" type="button" @click="goBack">← 返回</button>

      <!-- 状态说明条：已预订 / 已售出 / 已下架 / 草稿 各一句，避免用户自行猜测 -->
      <p v-if="statusView.tip" class="notice" :class="`notice--${product.status}`">
        {{ statusView.tip }}
      </p>

      <div class="gallery">
        <img
          v-if="images.length"
          class="gallery__main"
          :src="images[activeImage]"
          :alt="product.title"
        />
        <div v-else class="gallery__empty">卖家未上传图片</div>

        <div v-if="images.length > 1" class="gallery__thumbs">
          <button
            v-for="(img, i) in images"
            :key="img"
            class="gallery__thumb"
            :class="{ 'is-active': i === activeImage }"
            type="button"
            :aria-label="`第 ${i + 1} 张图片`"
            @click="activeImage = i"
          >
            <img :src="img" alt="" />
          </button>
        </div>
      </div>

      <div class="price-row">
        <span class="price">{{ priceText }}</span>
        <span class="tag" :class="statusView.cls">{{ productStatusText[product.status] }}</span>
        <span class="views">{{ product.viewCount ?? 0 }} 人看过</span>
      </div>

      <h1 class="title">{{ product.title }}</h1>

      <div class="seller card">
        <div class="seller__avatar">
          <img v-if="product.seller.avatarUrl" :src="product.seller.avatarUrl" alt="" />
        </div>
        <div class="seller__meta">
          <p class="seller__name">{{ product.seller.nickname }}</p>
          <p class="seller__sub">
            广东工业大学
            <span v-if="product.seller.verified" class="tag tag--sale">已认证</span>
          </p>
        </div>
        <button v-if="!isOwner" class="seller__report" type="button" @click="openReport">举报</button>
      </div>

      <dl class="attrs card">
        <div class="attrs__row">
          <dt>分类</dt>
          <dd>{{ product.category.name }}<span class="attrs__hint">属性随分类变化</span></dd>
        </div>
        <div class="attrs__row">
          <dt>校区</dt>
          <dd>{{ product.campus?.name || product.campusName || '未填写' }}</dd>
        </div>
        <div class="attrs__row">
          <dt>交易</dt>
          <dd>{{ deliveryText }}</dd>
        </div>
        <div v-for="a in attrRows" :key="a.label" class="attrs__row">
          <dt>{{ a.label }}</dt>
          <dd :class="{ 'is-missing': a.missing }">{{ a.value }}</dd>
        </div>
      </dl>

      <section class="desc">
        <h2>闲置介绍</h2>
        <p>{{ product.description ?? '卖家没有填写介绍' }}</p>
      </section>

      <!-- 隐私与安全提示：需求文档 7.9.5 要求常驻详情页 -->
      <aside class="safety">
        <p class="safety__title">站内沟通，见物后再确认完成</p>
        <p class="safety__desc">不公开手机号、微信号或精确地址。校区须一致；面交建议选校内公共区域。</p>
      </aside>

      <!-- 对比入口放在末尾，不占主操作区（对比页已下线，只保留轻入口） -->
      <button class="compare-link" type="button" @click="toggleCompare">
        {{ compare.has(product.id) ? '取消对比' : '加入对比' }}
      </button>

      <p v-if="consultHint" class="hint">{{ consultHint }}</p>

      <div class="bar">
        <!-- 自己的商品不显示收藏：收藏自己发的东西没有意义 -->
        <button
          v-if="!isOwner"
          class="bar__fav"
          :class="{ 'is-on': product.isFavorited, 'is-off': !favoriteReady }"
          type="button"
          :disabled="favLoading"
          :title="favoriteReady ? '' : '收藏功能暂未开放'"
          @click="toggleFavorite"
        >
          <span class="bar__fav-icon">{{ product.isFavorited ? '★' : '☆' }}</span>
          {{ product.isFavorited ? '已收藏' : '收藏' }}
        </button>
        <button
          v-if="!isOwner"
          class="btn btn--ghost bar__consult"
          type="button"
          :disabled="consultDisabled"
          @click="consult"
        >
          咨询卖家
        </button>
        <button
          class="btn btn--primary bar__primary"
          type="button"
          :disabled="primaryAction.disabled"
          @click="buy"
        >
          {{ primaryAction.text }}
        </button>
      </div>

      <!-- 举报弹层 -->
      <Teleport to="body">
        <div v-if="reportOpen" class="mask" @click.self="reportOpen = false">
          <div class="sheet" role="dialog" aria-modal="true" aria-label="举报商品">
            <div class="sheet__head">
              <h2 class="sheet__title">举报商品</h2>
              <button class="sheet__close" type="button" aria-label="关闭" @click="reportOpen = false">
                ×
              </button>
            </div>
            <p class="sheet__sub">举报后平台会核实，处理结果不对外公开举报人。</p>

            <div class="reasons">
              <label v-for="r in REASONS" :key="r" class="reason">
                <input v-model="reportReason" type="radio" name="report-reason" :value="r" />
                <span>{{ reportReasonText[r] }}</span>
              </label>
            </div>

            <textarea
              v-model="reportDetail"
              class="sheet__textarea"
              rows="3"
              maxlength="200"
              :placeholder="reportReason === 'other' ? '请说明具体问题（必填）' : '补充说明（选填，200 字以内）'"
            />

            <div class="sheet__actions">
              <button class="btn btn--ghost" type="button" @click="reportOpen = false">取消</button>
              <button class="btn btn--primary" type="button" :disabled="reportLoading" @click="submitReport">
                {{ reportLoading ? '提交中…' : '提交举报' }}
              </button>
            </div>
          </div>
        </div>
      </Teleport>

    </template>
  </div>
</template>

<style scoped>
.detail {
  display: flex;
  flex-direction: column;
  gap: var(--space-12);
}

.back {
  align-self: flex-start;
  margin-bottom: calc(var(--space-4) * -1);
  padding: 0;
  border: 0;
  background: none;
  color: var(--color-text-3);
  font-size: var(--font-size-md);
  cursor: pointer;
}

/* ---------- 状态说明条 ---------- */
.notice {
  margin: 0;
  padding: var(--space-10) var(--space-12);
  border-radius: var(--radius-md);
  font-size: var(--font-size-sm);
  line-height: 1.6;
}

.notice--reserved {
  background: var(--color-warning-bg);
  color: var(--color-warning-fg);
}

.notice--sold,
.notice--removed {
  background: var(--color-surface-subtle);
  color: var(--color-text-2);
}

.notice--draft {
  background: var(--color-primary-weak);
  color: var(--color-primary);
}

/* ---------- 图片 ---------- */
.gallery__main,
.gallery__empty {
  width: 100%;
  aspect-ratio: 4 / 3;
  border-radius: var(--radius-lg);
  background: var(--color-surface-subtle);
}

.gallery__main {
  display: block;
  object-fit: cover;
}

.gallery__empty {
  display: grid;
  place-items: center;
  border: 1px dashed var(--color-border);
  color: var(--color-text-4);
  font-size: var(--font-size-sm);
}

.gallery__thumbs {
  display: flex;
  gap: var(--space-8);
  margin-top: var(--space-8);
  overflow-x: auto;
  padding-bottom: 2px;
}

.gallery__thumb {
  flex: none;
  width: 52px;
  height: 52px;
  padding: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: none;
  cursor: pointer;
}

.gallery__thumb.is-active {
  border-color: var(--color-primary);
}

.gallery__thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

/* ---------- 价格与标题 ---------- */
.price-row {
  display: flex;
  align-items: center;
  gap: var(--space-8);
}

.price {
  font-size: var(--font-size-4xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-danger);
}

.views {
  margin-left: auto;
  font-size: var(--font-size-xs);
  color: var(--color-text-4);
}

.title {
  margin: 0;
  font-size: var(--font-size-3xl);
  font-weight: var(--font-weight-bold);
  line-height: 1.35;
  color: var(--color-text-1);
}

/* ---------- 卖家 ---------- */
.seller {
  display: flex;
  align-items: center;
  gap: var(--space-10);
  padding: var(--space-10) var(--space-12);
}

.seller__avatar {
  width: 36px;
  height: 36px;
  flex: none;
  border-radius: var(--radius-circle);
  overflow: hidden;
  background: var(--color-surface-subtle);
}

.seller__avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.seller__meta {
  min-width: 0;
}

.seller__name {
  margin: 0;
  font-size: var(--font-size-base);
  color: var(--color-text-1);
}

.seller__sub {
  margin: 0;
  display: flex;
  align-items: center;
  gap: var(--space-6);
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}

.seller__report {
  margin-left: auto;
  border: 0;
  background: none;
  color: var(--color-text-3);
  font-size: var(--font-size-sm);
  cursor: pointer;
}

/* ---------- 属性表 ---------- */
.attrs {
  margin: 0;
  padding: 4px var(--space-12);
}

.attrs__row {
  display: flex;
  gap: var(--space-12);
  padding: var(--space-8) 0;
  border-bottom: 1px solid var(--color-border-subtle);
  font-size: var(--font-size-md);
}

.attrs__row:last-child {
  border-bottom: 0;
}

.attrs__row dt {
  width: 62px;
  flex: none;
  color: var(--color-text-3);
}

.attrs__row dd {
  margin: 0;
  color: var(--color-text-1);
}

.attrs__row dd.is-missing {
  color: var(--color-text-4);
}

.attrs__hint {
  margin-left: var(--space-6);
  font-size: var(--font-size-xs);
  color: var(--color-text-4);
}

/* ---------- 介绍与安全提示 ---------- */
.desc h2 {
  margin: 0 0 var(--space-4);
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-1);
}

.desc p {
  margin: 0;
  font-size: var(--font-size-md);
  color: var(--color-text-2);
  line-height: 1.75;
  white-space: pre-wrap;
}

.safety {
  padding: var(--space-12) var(--space-14);
  border-radius: var(--radius-md);
  background: var(--color-primary-weak);
}

.safety__title {
  margin: 0;
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-medium);
  color: var(--color-primary);
}

.safety__desc {
  margin: var(--space-2) 0 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
  line-height: 1.6;
}

.hint {
  margin: 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
  text-align: center;
}

/* ---------- 底部操作栏（固定吸附在 tab 栏上方） ---------- */
/*
 * 为什么用 fixed 而不是 sticky：
 * sticky 的参照是最近的滚动容器，而 .layout 是 min-height 撑开的、随内容长高
 * （详情页 scrollHeight 1207），滚到底时元素自然位置就停在内容末尾，
 * 吸附条件不再成立，于是它和 tabbar 之间会露出 .page 预留的 72px 空白（实测 629–688 vs 760）。
 * 这里与找物页的 .composer 用同一套写法：fixed + 居中 + 限宽，两页行为才一致。
 *
 * fixed 后元素脱离文档流，原来靠负 margin 做的"通栏"失效，改由 width 撑满外壳。
 */
.bar {
  position: fixed;
  bottom: calc(var(--tabbar-h) + env(safe-area-inset-bottom));
  left: 50%;
  transform: translateX(-50%);
  width: min(100%, var(--layout-max-width));
  /* 不能高于 tabbar（--z-nav）：安全区计算有偏差时会盖住底部导航，点不动就麻烦了 */
  z-index: var(--z-nav);
  display: flex;
  align-items: center;
  gap: var(--space-8);
  padding: var(--space-10) var(--space-20);
  background: var(--color-surface);
  border-top: 1px solid var(--color-border);
}

.bar__fav {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
  flex: none;
  padding: 0 var(--space-6);
  border: 0;
  background: none;
  color: var(--color-text-3);
  font-size: var(--font-size-2xs);
  cursor: pointer;
}

.bar__fav.is-on {
  color: var(--color-warning-fg);
}

/* 后端未实现时不装成可点：图标压暗，点了只提示 */
.bar__fav.is-off {
  opacity: 0.45;
}

.bar__fav-icon {
  font-size: var(--font-size-xl);
  line-height: 1;
}

.bar__consult {
  flex: none;
  padding: 0 var(--space-14);
  height: 38px;
}

.bar__primary {
  flex: 1;
  height: 38px;
}

/* ---------- 举报弹层 ---------- */
.mask {
  position: fixed;
  inset: 0;
  z-index: var(--z-mask);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  background: rgb(0 0 0 / 40%);
}

.sheet {
  width: 100%;
  max-width: var(--layout-max-width);
  z-index: var(--z-dialog);
  padding: var(--space-16) var(--space-20) calc(var(--space-20) + env(safe-area-inset-bottom));
  background: var(--color-surface);
  border-radius: var(--radius-2xl) var(--radius-2xl) 0 0;
}

.sheet__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.sheet__title {
  margin: 0;
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-1);
}

.sheet__close {
  border: 0;
  background: none;
  font-size: var(--font-size-3xl);
  line-height: 1;
  color: var(--color-text-3);
  cursor: pointer;
}

.sheet__sub {
  margin: var(--space-4) 0 var(--space-12);
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}

.reasons {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.reason {
  display: flex;
  align-items: center;
  gap: var(--space-8);
  padding: var(--space-8) 0;
  font-size: var(--font-size-md);
  color: var(--color-text-1);
  cursor: pointer;
}

.reason input {
  accent-color: var(--color-primary);
}

.sheet__textarea {
  width: 100%;
  margin-top: var(--space-8);
  padding: var(--space-10) var(--space-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-family: inherit;
  font-size: var(--font-size-md);
  line-height: 1.6;
  resize: none;
}

.sheet__textarea:focus {
  outline: none;
  border-color: var(--color-primary);
}

.sheet__actions {
  display: flex;
  gap: var(--space-8);
  margin-top: var(--space-14);
}

.sheet__actions .btn {
  flex: 1;
  height: 40px;
}

/* ---------- 对比轻入口 ---------- */
.compare-link {
  align-self: center;
  margin: calc(var(--space-8) * -1) 0 0;
  border: 0;
  background: none;
  color: var(--color-text-3);
  font-size: var(--font-size-sm);
  text-decoration: underline;
  cursor: pointer;
}
</style>
