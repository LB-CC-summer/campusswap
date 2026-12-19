<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import ProductCard from '@/components/ProductCard.vue'
import StateBlock from '@/components/StateBlock.vue'
import { getMyProducts } from '@/api'
import type { ProductListItem } from '@/types/api'

/**
 * 我的发布（W-1）：当前登录用户自己的商品，含草稿与在售。
 * 后端 GET /api/products/mine（PR #21，777555a），仅返回本人商品。
 * 空态出口「去发布」；未登录由路由 requiresAuth 守卫落登录页并带 redirect。
 */
const router = useRouter()
const state = ref<'loading' | 'ready' | 'error'>('loading')
const items = ref<ProductListItem[]>([])
const errMsg = ref('')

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
      <ProductCard v-for="p in items" :key="p.id" :product="p" actions="view" />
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
</style>
