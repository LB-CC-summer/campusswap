<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import StateBlock from '@/components/StateBlock.vue'
import { applyTrade as applyTradeApi, createConversation, getProduct } from '@/api'
import { ApiError } from '@/api/request'
import { useCompareStore } from '@/stores/compare'
import { useUserStore } from '@/stores/user'
import { productStatusText, canTrade as canTradeByStatus } from '@/utils/status'
import type { ProductDetail } from '@/types/api'

const route = useRoute()
const router = useRouter()
const user = useUserStore()
const compare = useCompareStore()

type LoadState = 'loading' | 'ready' | 'error' | 'notfound'
const state = ref<LoadState>('loading')
const product = ref<ProductDetail | null>(null)
const activeImage = ref(0)
const errMsg = ref('')

/** 优先用后端下发的 isOwner（更权威），未提供时退回比对 seller.id */
const isOwner = computed(
  () => product.value?.isOwner ?? (!!product.value && user.user?.userId === product.value.seller.id),
)
const canTrade = computed(() => !!product.value && canTradeByStatus(product.value.status) && !isOwner.value)

const priceText = computed(() => {
  const n = Number(product.value?.price ?? 0)
  return n === 0 ? '免费赠送' : `¥${n.toFixed(2).replace(/\.00$/, '')}`
})

/**
 * attributes 只含卖家**已填**的键；缺失项由独立字段 missingFields 表达（v1.6 裁决）。
 * 这里把两者合并成一张表：已填的正常显示，缺失的渲染成「未填写」灰字。
 */
const attrRows = computed(() => {
  const attrs = product.value?.attributes ?? {}
  const filled = Object.entries(attrs).map(([k, v]) => ({
    label: k,
    value: String(v),
    missing: false,
  }))
  const missing = (product.value?.missingFields ?? []).map((label) => ({
    label,
    value: '未填写',
    missing: true,
  }))
  return [...filled, ...missing]
})

/** 履约方式：后端已推导好 deliveryModes，前端只做文案映射 */
const deliveryText = computed(() => {
  const modes = product.value?.deliveryModes ?? []
  if (modes.includes('meetup') && modes.includes('mail')) return '可面交 · 可邮寄'
  if (modes.includes('mail')) return '仅邮寄'
  if (modes.includes('meetup')) return '仅面交'
  return '未填写'
})

/** 图片列表（详情接口返回 {id,url,sortNo} 对象） */
const imageUrls = computed(() =>
  (product.value?.images ?? []).slice().sort((a, b) => a.sortNo - b.sortNo).map((i) => i.url),
)

async function load() {
  state.value = 'loading'
  try {
    product.value = await getProduct(Number(route.params.id))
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

async function consult() {
  if (!user.isLoggedIn) {
    router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }
  try {
    const conv = await createConversation(product.value!.id)
    router.push({ name: 'chat', params: { conversationId: conv.id } })
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '无法发起会话')
  }
}

/**
 * 申请交易：v1.6 为「先到先得」，成功即 confirmed、商品转 reserved。
 * 409 要靠 bizCode 区分：PRODUCT_LOCKED（被别人抢）/ ORDER_DUPLICATED（自己重复提交）。
 */
async function applyTrade() {
  if (!user.isLoggedIn) {
    router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }
  if (!product.value) return
  try {
    await applyTradeApi(product.value.id)
    ElMessage.success('申请成功，商品已为你锁定')
    // 锁定后要立刻刷新，让状态变成「已预订」、按钮置灰（AC-11）
    await load()
  } catch (e) {
    if (e instanceof ApiError && e.isConflict) {
      ElMessage.warning(e.bizCode === 'ORDER_DUPLICATED' ? '你已申请过该商品' : '手慢了，该商品已被预订')
      await load()
      return
    }
    ElMessage.error(e instanceof Error ? e.message : '申请失败')
  }
}

function toggleCompare() {
  if (!product.value) return
  const ok = compare.toggle(product.value.id)
  if (!ok) ElMessage.warning(`最多只能对比 ${compare.MAX} 件商品`)
}
</script>

<template>
  <div class="page">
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
      <div class="detail">
        <div class="gallery">
          <img class="gallery__main" :src="imageUrls[activeImage] ?? product.coverUrl ?? ''" :alt="product.title" />
          <div v-if="imageUrls.length > 1" class="gallery__thumbs">
            <button
              v-for="(img, i) in imageUrls"
              :key="img"
              class="gallery__thumb"
              :class="{ 'is-active': i === activeImage }"
              type="button"
              @click="activeImage = i"
            >
              <img :src="img" alt="" />
            </button>
          </div>
        </div>

        <div class="info">
          <div class="info__price-row">
            <span class="info__price">{{ priceText }}</span>
            <span class="tag" :class="product.status === 'on_sale' ? 'tag--sale' : 'tag--booking'">
              {{ productStatusText[product.status] }}
            </span>
            <button class="btn btn--ghost btn--sm" type="button" @click="toggleCompare">
              {{ compare.has(product.id) ? '取消对比' : '加入对比' }}
            </button>
          </div>

          <h1 class="info__title">{{ product.title }}</h1>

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
            <button class="seller__report" type="button">举报</button>
          </div>

          <dl class="attrs card">
            <div class="attrs__row">
              <dt>分类</dt>
              <dd>{{ product.category.name }}</dd>
            </div>
            <div class="attrs__row">
              <dt>校区</dt>
              <dd>{{ product.campusName }}</dd>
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

          <div class="actions">
            <button class="btn btn--ghost" type="button">收藏</button>
            <button class="btn btn--ghost" type="button" @click="consult">咨询卖家</button>
            <button class="btn btn--primary" type="button" :disabled="!canTrade" @click="applyTrade">
              {{ product.status === 'reserved' ? '已被他人预订' : isOwner ? '这是我发布的商品' : '申请交易' }}
            </button>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.detail {
  display: grid;
  grid-template-columns: minmax(280px, 1fr) 1.2fr;
  gap: 20px;
  align-items: start;
}

.gallery__main {
  width: 100%;
  border-radius: var(--radius-md);
  aspect-ratio: 4 / 3;
  object-fit: cover;
  background: var(--color-surface-subtle);
}

.gallery__thumbs {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}

.gallery__thumb {
  width: 56px;
  height: 56px;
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

.info {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.info__price-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.info__price {
  font-size: 24px;
  color: var(--color-danger);
  font-weight: 500;
}

.info__title {
  margin: 0;
  font-size: 19px;
  font-weight: 500;
  line-height: 1.4;
}

.seller {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
}

.seller__avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  overflow: hidden;
  background: var(--color-surface-subtle);
}

.seller__avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.seller__name {
  margin: 0;
  font-size: 14px;
}

.seller__sub {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-3);
  display: flex;
  align-items: center;
  gap: 6px;
}

.seller__report {
  margin-left: auto;
  border: 0;
  background: none;
  color: var(--color-text-3);
  font-size: 12px;
  cursor: pointer;
}

.attrs {
  margin: 0;
  padding: 6px 12px;
}

.attrs__row {
  display: flex;
  gap: 12px;
  padding: 7px 0;
  border-bottom: 1px solid var(--color-border);
  font-size: 13px;
}

.attrs__row:last-child {
  border-bottom: 0;
}

.attrs__row dt {
  width: 66px;
  flex: none;
  color: var(--color-text-3);
}

.attrs__row dd {
  margin: 0;
}

.attrs__row dd.is-missing {
  color: var(--color-text-3);
}

.desc h2 {
  margin: 0 0 4px;
  font-size: 14px;
  font-weight: 500;
}

.desc p {
  margin: 0;
  font-size: 13px;
  color: var(--color-text-2);
  line-height: 1.7;
}

.safety {
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: var(--color-primary-weak);
  border: 1px solid var(--color-primary-weak);
}

.safety__title {
  margin: 0;
  font-size: 13px;
  font-weight: 500;
  color: var(--color-primary);
}

.safety__desc {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--color-text-2);
}

.actions {
  display: flex;
  gap: 8px;
  position: sticky;
  bottom: 0;
  padding: 10px 0;
  background: linear-gradient(transparent, var(--color-bg-page) 30%);
}

.actions .btn {
  flex: 1;
}

@media (max-width: 820px) {
  .detail {
    grid-template-columns: 1fr;
  }
}
</style>
