<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import ProductCard from '@/components/ProductCard.vue'
import StateBlock from '@/components/StateBlock.vue'
import { delistProduct, getMyProducts } from '@/api'
import type { ProductListItem } from '@/types/api'

/**
 * 我的发布（W-1）：当前登录用户自己的商品，含草稿与在售。
 * 后端 GET /api/products/mine（PR #21，777555a），仅返回本人商品（S-1 后只回 draft / on_sale）。
 * 空态出口「去发布」；未登录由路由 requiresAuth 守卫落登录页并带 redirect。
 *
 * 在售卡片右上角「下架」：PATCH /api/products/{id} { status: 'removed' }
 * （PR #26 的 on_sale → removed 分支，仅卖家本人、不可逆）。
 * 先弹确认再发请求；成功后该条从列表移除，下架后后端不再返回它（S-1）。
 */
const router = useRouter()
const state = ref<'loading' | 'ready' | 'error'>('loading')
const items = ref<ProductListItem[]>([])
const errMsg = ref('')
const busyId = ref<number | null>(null)
const confirmTarget = ref<ProductListItem | null>(null)

async function load() {
  state.value = 'loading'
  try {
    const res = await getMyProducts({ page: 1, pageSize: 50 })
    items.value = res.items
    state.value = 'ready'
  } catch (e) {
    errMsg.value = e instanceof Error ? e.message : '请求失败'
    state.value = 'error'
  }
}

function askDelist(p: ProductListItem) {
  if (p.status !== 'on_sale' || busyId.value !== null) return
  confirmTarget.value = p
}

function cancelDelist() {
  if (busyId.value !== null) return
  confirmTarget.value = null
}

async function confirmDelist() {
  const target = confirmTarget.value
  if (!target || busyId.value !== null) return
  busyId.value = target.id
  try {
    await delistProduct(target.id)
    items.value = items.value.filter((x) => x.id !== target.id)
    confirmTarget.value = null
    ElMessage.success('已下架')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '操作失败，请重试')
  } finally {
    busyId.value = null
  }
}

function goBack() {
  if (window.history.length > 1) router.back()
  else router.push({ name: 'me' })
}

onMounted(load)
</script>

<template>
  <div class="page">
    <button class="back" type="button" @click="goBack">← 返回</button>
    <h1 class="page__title">我的发布</h1>

    <StateBlock v-if="state === 'loading'" state="loading" :rows="3" />

    <StateBlock
      v-else-if="state === 'error'"
      state="error"
      title="内容没能加载出来"
      :desc="errMsg || '请检查网络后重试。'"
      @retry="load"
    />

    <StateBlock
      v-else-if="!items.length"
      state="empty"
      title="还没有发布过闲置"
      desc="发布后，你的商品会出现在这里。"
    >
      <template #actions>
        <router-link class="btn btn--primary" :to="{ name: 'publish' }">去发布</router-link>
      </template>
    </StateBlock>

    <div v-else class="grid">
      <div v-for="p in items" :key="p.id" class="mine-item">
        <ProductCard :product="p" actions="view" />
        <button
          v-if="p.status === 'on_sale'"
          class="mine-off"
          type="button"
          :disabled="busyId === p.id"
          aria-label="下架这件闲置"
          @click="askDelist(p)"
        >
          {{ busyId === p.id ? '处理中…' : '下架' }}
        </button>
      </div>
    </div>

    <!-- 下架确认：不可逆，点确认才发请求 -->
    <div
      v-if="confirmTarget"
      class="confirm-mask"
      role="dialog"
      aria-modal="true"
      aria-label="确认下架商品"
    >
      <div class="confirm-box">
        <p class="confirm-title">下架这件闲置？</p>
        <p class="confirm-desc">下架后不再展示，且不能重新上架或编辑。</p>
        <div class="confirm-actions">
          <button class="btn btn--ghost" type="button" :disabled="busyId !== null" @click="cancelDelist">
            取消
          </button>
          <button class="btn btn--primary" type="button" :disabled="busyId !== null" @click="confirmDelist">
            {{ busyId !== null ? '处理中…' : '确认下架' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.back {
  align-self: flex-start;
  margin-bottom: var(--space-4);
  padding: 0;
  border: 0;
  background: none;
  color: var(--color-text-3);
  font-size: var(--font-size-md);
  cursor: pointer;
}

.page__title {
  margin: 0 0 var(--space-12);
  font-size: var(--font-size-3xl);
  font-weight: var(--font-weight-bold);
  line-height: var(--leading-tight);
}

.grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-10);
}

.mine-item {
  position: relative;
}

.mine-off {
  position: absolute;
  top: var(--space-8);
  right: var(--space-8);
  z-index: 1;
  height: 26px;
  padding: 0 var(--space-8);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-pill);
  background: var(--color-surface);
  color: var(--color-text-2);
  font-size: var(--font-size-xs);
  cursor: pointer;
}

.mine-off:disabled {
  opacity: 0.6;
  cursor: default;
}

.confirm-mask {
  position: fixed;
  inset: 0;
  z-index: var(--z-dialog);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-20);
  background: rgba(15, 23, 42, 0.45);
}

.confirm-box {
  width: min(100%, 320px);
  padding: var(--space-16);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
}

.confirm-title {
  margin: 0;
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-1);
}

.confirm-desc {
  margin: var(--space-6) 0 var(--space-14);
  font-size: var(--font-size-sm);
  line-height: var(--leading-normal);
  color: var(--color-text-2);
}

.confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-8);
}
</style>
