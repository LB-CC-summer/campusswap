<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import ProductCard from '@/components/ProductCard.vue'
import StateBlock from '@/components/StateBlock.vue'
import { getProducts } from '@/api'
import { useCampusStore } from '@/stores/campus'
import { useCompareStore } from '@/stores/compare'
import { useUserStore } from '@/stores/user'
import type { ProductListItem, ProductQuery } from '@/types/api'

const router = useRouter()
const campus = useCampusStore()
const compare = useCompareStore()
const user = useUserStore()

type LoadState = 'loading' | 'ready' | 'error'
const state = ref<LoadState>('loading')
const list = ref<ProductListItem[]>([])
const total = ref(0)
const errorMsg = ref('')

/** campusId 为 null 表示「不限校区」；默认取用户所在校区 */
const query = ref<ProductQuery>({
  keyword: '',
  categoryId: null,
  campusId: null,
  priceMax: null,
  supportMail: false,
  sort: 'latest',
  page: 1,
  pageSize: 20,
})

const activeCategory = computed(() => query.value.categoryId ?? null)

async function load() {
  state.value = 'loading'
  try {
    const res = await getProducts(query.value)
    list.value = res.items
    total.value = res.total
    state.value = 'ready'
  } catch (e) {
    errorMsg.value = e instanceof Error ? e.message : '请求失败'
    state.value = 'error'
  }
}

/** 首次渲染期间不触发筛选 watch，避免与初始化请求重复 */
const initializing = ref(true)

watch(
  () => [query.value.campusId, query.value.categoryId, query.value.supportMail, query.value.priceMax],
  () => {
    if (initializing.value) return
    load()
  },
)

onMounted(async () => {
  await campus.ensureLoaded()
  // 必须先拿到用户资料，否则默认校区会因请求顺序不同而变成「不限校区」
  await user.fetchMe().catch(() => undefined)
  query.value.campusId = user.defaultCampusId
  await load()
  initializing.value = false
})

function toggleCompare(id: number) {
  const ok = compare.toggle(id)
  if (!ok) ElMessage.warning(`最多只能对比 ${compare.MAX} 件商品`)
}

function onFavorite(id: number) {
  if (!user.isLoggedIn) {
    router.push({ name: 'login', query: { redirect: '/' } })
    return
  }
  ElMessage.success('已加入收藏')
  void id
}
</script>

<template>
  <div class="page">
    <!-- 智能找物入口：与普通筛选并列，不是替代关系 -->
    <router-link :to="{ name: 'agent' }" class="agent-entry">
      <div>
        <p class="agent-entry__title">不想翻？试试智能找物</p>
        <p class="agent-entry__desc">说说用途、预算和校区，帮你找真实在售的闲置</p>
      </div>
      <span class="agent-entry__arrow">↗</span>
    </router-link>

    <div class="filter card">
      <div class="filter__row">
        <label class="field">
          <span class="field__label">校区</span>
          <select v-model="query.campusId" class="select">
            <option :value="null">不限校区</option>
            <option v-for="c in campus.options" :key="c.value" :value="c.value">{{ c.label }}</option>
          </select>
        </label>

        <label class="field">
          <span class="field__label">价格上限</span>
          <input v-model.number="query.priceMax" class="input" type="number" min="0" placeholder="不限" />
        </label>

        <label class="field field--switch">
          <input v-model="query.supportMail" type="checkbox" />
          <span>只看可邮寄</span>
        </label>

        <label class="field field--grow">
          <span class="field__label">关键词</span>
          <input v-model="query.keyword" class="input" type="search" placeholder="搜索你需要的闲置" @keyup.enter="load" />
        </label>
      </div>

      <div class="cats">
        <button class="cat" :class="{ 'is-active': activeCategory === null }" type="button" @click="query.categoryId = null">
          全部
        </button>
        <button
          v-for="c in campus.categories"
          :key="c.id"
          class="cat"
          :class="{ 'is-active': activeCategory === c.id }"
          type="button"
          @click="query.categoryId = c.id"
        >
          {{ c.name.split('/').pop()?.trim() }}
        </button>
      </div>
    </div>

    <div class="section-head">
      <h2 class="section-head__title">新鲜闲置</h2>
      <span class="muted">共 {{ total }} 件</span>
    </div>

    <StateBlock v-if="state === 'loading'" state="loading" :rows="4" />

    <StateBlock
      v-else-if="state === 'error'"
      state="error"
      :desc="errorMsg"
      @retry="load"
    />

    <StateBlock
      v-else-if="!list.length"
      state="empty"
      title="这个校区暂时没有在售商品"
      desc="换个校区、关掉「只看可邮寄」，或者发布一条求购试试。"
    >
      <template #actions>
        <button class="btn btn--ghost" type="button" @click="query.campusId = null">不限校区</button>
        <button class="btn btn--ghost" type="button" @click="query.supportMail = false">关闭邮寄筛选</button>
        <router-link class="btn btn--primary" :to="{ name: 'agent' }">让智能助手帮你找</router-link>
      </template>
    </StateBlock>

    <div v-else class="grid">
      <ProductCard
        v-for="p in list"
        :key="p.id"
        :product="p"
        :selected="compare.has(p.id)"
        @favorite="onFavorite"
        @toggle-compare="toggleCompare"
      />
    </div>

    <!-- 对比悬浮条 -->
    <div v-if="compare.count" class="compare-bar">
      <span>已选 {{ compare.count }} / {{ compare.MAX }} 件</span>
      <div class="compare-bar__actions">
        <button class="btn btn--ghost" type="button" @click="compare.clear()">清空</button>
        <button class="btn btn--primary" type="button" :disabled="!compare.canCompare" @click="router.push({ name: 'compare' })">
          开始对比
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.agent-entry {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  margin-bottom: 12px;
  border-radius: var(--radius-md);
  background: var(--color-primary-weak);
  border: 1px solid var(--color-primary-weak);
}

.agent-entry__title {
  margin: 0;
  font-size: 15px;
  font-weight: 500;
  color: var(--color-primary);
}

.agent-entry__desc {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--color-text-2);
}

.agent-entry__arrow {
  color: var(--color-primary);
  font-size: 18px;
}

.filter {
  padding: 14px 16px;
  margin-bottom: 16px;
}

.filter__row {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: flex-end;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--color-text-2);
}

.field--grow {
  flex: 1;
  min-width: 180px;
}

.field--switch {
  flex-direction: row;
  align-items: center;
  gap: 6px;
  height: 34px;
  white-space: nowrap;
}

.select,
.input {
  height: 34px;
  padding: 0 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  font-size: 13px;
  color: var(--color-text-1);
  font-family: inherit;
}

.select:focus,
.input:focus {
  outline: none;
  border-color: var(--color-primary);
}

.cats {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}

.cat {
  height: 28px;
  padding: 0 12px;
  border-radius: 14px;
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
  color: var(--color-text-2);
  font-size: 12px;
  cursor: pointer;
}

.cat.is-active {
  background: var(--color-primary);
  border-color: var(--color-primary);
  color: #fff;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin: 0 0 10px;
}

.section-head__title {
  margin: 0;
  font-size: 15px;
  font-weight: 500;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: 12px;
}

.compare-bar {
  position: sticky;
  bottom: 12px;
  margin-top: 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: var(--color-surface);
  border: 1px solid var(--color-primary-weak);
  box-shadow: 0 4px 16px rgba(20, 40, 34, 0.08);
  font-size: 13px;
}

.compare-bar__actions {
  display: flex;
  gap: 8px;
}

@media (max-width: 768px) {
  .compare-bar {
    bottom: calc(var(--tabbar-h) + 8px);
  }
}
</style>
