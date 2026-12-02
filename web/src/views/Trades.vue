<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import StateBlock from '@/components/StateBlock.vue'
import { completeTrade, getTrades } from '@/api'
import { useUserStore } from '@/stores/user'
import { tradeStatusText } from '@/utils/status'
import type { Trade, TradeStatus } from '@/types/api'

const user = useUserStore()

const role = ref<'buyer' | 'seller'>('buyer')
const filter = ref<TradeStatus | null>(null)
const state = ref<'loading' | 'ready' | 'error'>('loading')
const items = ref<Trade[]>([])
const errMsg = ref('')

const statusText = tradeStatusText

const filters: { value: TradeStatus | null; label: string }[] = [
  { value: null, label: '全部' },
  { value: 'pending', label: '待确认' },
  { value: 'confirmed', label: '已确认' },
  { value: 'completed', label: '已完成' },
  { value: 'cancelled', label: '已取消' },
  { value: 'rejected', label: '已拒绝' },
  { value: 'aborted', label: '已中止' },
]

const shown = computed(() => (filter.value ? items.value.filter((t) => t.status === filter.value) : items.value))

async function load() {
  state.value = 'loading'
  try {
    const res = await getTrades(role.value)
    items.value = res.items
    state.value = 'ready'
  } catch (e) {
    errMsg.value = e instanceof Error ? e.message : '请求失败'
    state.value = 'error'
  }
}

onMounted(load)

function switchRole(r: 'buyer' | 'seller') {
  role.value = r
  load()
}

// v1.6：申请交易即 confirmed（先到先得），不再有「卖家接受/拒绝」这一步
async function onComplete(t: Trade) {
  await completeTrade(t.id).catch(() => undefined)
  ElMessage.success('已确认完成，等待对方确认')
  await load()
}

const isBuyerOf = (t: Trade) => t.buyer.id === user.user?.userId
</script>

<template>
  <div class="page">
    <h1 class="title">交易中心</h1>

    <div class="tabs">
      <button type="button" :class="{ 'is-active': role === 'buyer' }" @click="switchRole('buyer')">我买的</button>
      <button type="button" :class="{ 'is-active': role === 'seller' }" @click="switchRole('seller')">我卖的</button>
    </div>

    <div class="chips">
      <button
        v-for="f in filters"
        :key="String(f.value)"
        class="chip"
        :class="{ 'is-active': filter === f.value }"
        type="button"
        @click="filter = f.value"
      >
        {{ f.label }}
      </button>
    </div>

    <StateBlock v-if="state === 'loading'" state="loading" :rows="2" />
    <StateBlock v-else-if="state === 'error'" state="error" :desc="errMsg" @retry="load" />
    <StateBlock
      v-else-if="!shown.length"
      state="empty"
      :title="role === 'buyer' ? '你还没有买入记录' : '你还没有卖出记录'"
      desc="在商品详情页点「申请交易」后，记录会出现在这里。"
    >
      <template #actions>
        <router-link class="btn btn--primary" :to="{ name: 'market' }">去集市看看</router-link>
      </template>
    </StateBlock>

    <ul v-else class="list">
      <li v-for="t in shown" :key="t.id" class="tcard card">
        <p class="tcard__head">
          <span class="muted">{{ t.tradeNo }}</span>
          <span class="tag" :class="t.status === 'completed' ? '' : 'tag--sale'">{{ statusText[t.status] }}</span>
        </p>
        <div class="tcard__body">
          <img class="tcard__img" :src="t.product.coverUrl ?? ''" :alt="t.product.title" />
          <div>
            <p class="tcard__title">{{ t.product.title }}</p>
            <p class="tcard__price">¥{{ Number(t.agreedPrice).toFixed(2) }}</p>
            <p class="tcard__meta muted">{{ t.product.campusName }}</p>
            <p class="tcard__meta muted">
              {{ isBuyerOf(t) ? '卖家' : '买家' }}：{{ isBuyerOf(t) ? t.seller.nickname : t.buyer.nickname }}
              <span v-if="(isBuyerOf(t) ? t.seller.verified : t.buyer.verified)" class="tag tag--sale">已认证</span>
            </p>
          </div>
        </div>

        <p v-if="t.status === 'pending'" class="tcard__hint">申请已提交，等待卖家接受。</p>
        <p v-if="t.status === 'confirmed' && (t.buyerConfirmed !== t.sellerConfirmed)" class="tcard__hint">
          等待对方确认完成。
        </p>

        <div class="tcard__actions">
          <!-- MVP 先到先得：申请即锁定，卖家端不再有「接受 / 拒绝」 -->
          <template v-if="t.status === 'pending'">
            <button v-if="isBuyerOf(t)" class="btn btn--ghost" type="button">买家取消</button>
          </template>
          <template v-else-if="t.status === 'confirmed'">
            <button class="btn btn--primary" type="button" @click="onComplete(t)">确认完成</button>
          </template>
        </div>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.title {
  margin: 4px 0 12px;
  font-size: 17px;
  font-weight: 500;
}

.tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  padding: 3px;
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
  max-width: 320px;
}

.tabs button {
  height: 34px;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--color-text-2);
  font-size: 13px;
  cursor: pointer;
}

.tabs button.is-active {
  background: var(--color-primary);
  color: #fff;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 12px 0;
}

.chip {
  height: 26px;
  padding: 0 10px;
  border-radius: 13px;
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
  color: var(--color-text-2);
  font-size: 12px;
  cursor: pointer;
}

.chip.is-active {
  background: var(--color-primary-weak);
  border-color: var(--color-primary-weak);
  color: var(--color-primary);
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.tcard {
  padding: 12px 14px;
}

.tcard__head {
  margin: 0 0 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 11px;
}

.tcard__body {
  display: flex;
  gap: 10px;
}

.tcard__img {
  width: 64px;
  height: 64px;
  border-radius: var(--radius-sm);
  object-fit: cover;
}

.tcard__title {
  margin: 0;
  font-size: 14px;
}

.tcard__price {
  margin: 2px 0;
  color: var(--color-danger);
  font-size: 15px;
}

.tcard__meta {
  margin: 0;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.tcard__hint {
  margin: 10px 0 0;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  background: var(--color-primary-weak);
  color: var(--color-primary);
  font-size: 12px;
}

.tcard__actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}

.tcard__actions .btn {
  flex: 1;
  height: 34px;
  font-size: 13px;
}
</style>
