<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import ProductCard from '@/components/ProductCard.vue'
import StateBlock from '@/components/StateBlock.vue'
import { getFavorites, removeFavorite } from '@/api'
import type { ProductListItem } from '@/types/api'

/**
 * 我的收藏（W-2）：当前用户的收藏列表，字段同集市商品卡。
 * 后端 GET /api/favorites（PR #21，777555a）；取消收藏走 DELETE /favorites/{productId}，
 * 成功后该条从列表移除，一条都没有时出空态（文案规范 ui-copy-1216 第四节 / 1217 第三节）。
 */
const router = useRouter()
const state = ref<'loading' | 'ready' | 'error'>('loading')
const items = ref<ProductListItem[]>([])
const errMsg = ref('')
const busyId = ref<number | null>(null)

async function load() {
  state.value = 'loading'
  try {
    const res = await getFavorites({ page: 1, pageSize: 50 })
    items.value = res.items
    state.value = 'ready'
  } catch (e) {
    errMsg.value = e instanceof Error ? e.message : '请求失败'
    state.value = 'error'
  }
}

async function unfavorite(p: ProductListItem) {
  if (busyId.value !== null) return
  busyId.value = p.id
  try {
    await removeFavorite(p.id)
    items.value = items.value.filter((x) => x.id !== p.id)
    ElMessage.success('已取消收藏')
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
    <h1 class="page__title">我的收藏</h1>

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
      title="还没有收藏的闲置"
      desc="看到喜欢的商品点收藏，会出现在这里。"
    >
      <template #actions>
        <router-link class="btn btn--primary" :to="{ name: 'market' }">去集市看看</router-link>
      </template>
    </StateBlock>

    <div v-else class="grid">
      <div v-for="p in items" :key="p.id" class="fav-item">
        <ProductCard :product="p" actions="view" />
        <button
          class="fav-off"
          type="button"
          :disabled="busyId === p.id"
          @click="unfavorite(p)"
        >
          {{ busyId === p.id ? '处理中…' : '取消收藏' }}
        </button>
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

.fav-item {
  position: relative;
}

.fav-off {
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

.fav-off:disabled {
  opacity: 0.6;
  cursor: default;
}
</style>
