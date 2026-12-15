<script setup lang="ts">
/**
 * F02 集市首页：列表 + 三项筛选 + 四态
 *
 * 筛选口径（按需求文档 AC-02 / AC-17）：
 * - 类目：两级，先出顶级 chips；选中顶级且它有子类时，下面再出一行子类
 * - 校区：下拉，选项来自 GET /campuses，含「不限校区」（campusId 传 null，不传 'all'）
 * - 价格上限 + 只看可邮寄（AC-18：卡片必须能看出仅面交还是可邮寄）
 *
 * 四态：
 *   加载中 → 骨架屏（首屏）/ 底部「加载中」（翻页）
 *   空结果 → 文案 + 三个出口（清筛选 / 不限校区 / 智能找物）
 *   接口失败 → 说明 + 重试，筛选条件不丢
 *   能力降级 → 校区/类目字典挂了，仍可用关键词搜索
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import ProductCard from '@/components/ProductCard.vue'
import StateBlock from '@/components/StateBlock.vue'
import { getProducts } from '@/api'
import { useCampusStore } from '@/stores/campus'
import type { ProductListItem, ProductQuery } from '@/types/api'

const PAGE_SIZE = 6

const campus = useCampusStore()

const state = ref<'loading' | 'ready' | 'error'>('loading')
/** 字典（校区 + 类目）状态：挂了就降级，只留关键词搜索 */
const dictState = ref<'loading' | 'ready' | 'error'>('loading')

const items = ref<ProductListItem[]>([])
const total = ref(0)
const page = ref(1)
const loadingMore = ref(false)
const errorMsg = ref('')

const filter = reactive({
  keyword: '',
  categoryId: null as number | null,
  campusId: null as number | null,
  priceMax: null as number | null,
  supportMail: false,
  /** 排序：最新 / 价格升 / 价格降 / 最多浏览，取值与契约一致 */
  sort: 'latest' as NonNullable<ProductQuery['sort']>,
})

const SORT_OPTIONS = [
  { value: 'latest', label: '最新发布' },
  { value: 'price_asc', label: '价格从低到高' },
  { value: 'price_desc', label: '价格从高到低' },
  { value: 'popular', label: '最多浏览' },
] as const
/** 输入框与已生效关键词分开：敲一半就请求会让列表乱闪 */
const keywordInput = ref('')

const hasMore = computed(() => items.value.length < total.value)

const topCategories = computed(() => {
  const all = campus.categories
  const tops = all.filter((c) => c.parentId === null)
  // 后端若只下发叶子类目（早期 mock 就是），退化成平铺，不显示空行
  return tops.length ? tops : all
})

const childCategories = computed(() => {
  if (filter.categoryId === null) return []
  return campus.categories.filter((c) => c.parentId === filter.categoryId)
})

const activeCount = computed(
  () =>
    [filter.campusId, filter.categoryId, filter.priceMax, filter.keyword].filter(
      (v) => v !== null && v !== '',
    ).length + (filter.supportMail ? 1 : 0),
)

/* ------------------------------ 请求 ------------------------------ */

/** 只认最后一次请求的结果，避免快速切筛选时旧响应覆盖新列表 */
let seq = 0

function buildQuery(p: number): ProductQuery {
  return {
    keyword: filter.keyword || undefined,
    categoryId: filter.categoryId,
    campusId: filter.campusId,
    priceMax: filter.priceMax,
    supportMail: filter.supportMail || undefined,
    sort: filter.sort,
    page: p,
    pageSize: PAGE_SIZE,
  }
}

async function load(reset = true) {
  const my = ++seq
  if (reset) {
    state.value = 'loading'
    page.value = 1
  } else {
    loadingMore.value = true
  }

  try {
    const res = await getProducts(buildQuery(page.value))
    if (my !== seq) return
    items.value = reset ? res.items : [...items.value, ...res.items]
    total.value = res.total
    state.value = 'ready'
  } catch (e) {
    if (my !== seq) return
    errorMsg.value = e instanceof Error ? e.message : '请求失败'
    // 翻页失败不清空已加载的内容，只在底部提示；页码回退，避免下次跳过一页
    if (reset) state.value = 'error'
    else page.value -= 1
  } finally {
    if (my === seq) loadingMore.value = false
  }
}

function loadMore() {
  if (!hasMore.value || loadingMore.value || state.value !== 'ready') return
  page.value += 1
  void load(false)
}

/** 筛选变了就回到第一页重查；首次挂载时由 onMounted 统一触发 */
let ready = false
let debounceTimer: number | undefined
watch(
  () => [filter.campusId, filter.categoryId, filter.priceMax, filter.supportMail, filter.sort],
  () => {
    if (!ready) return
    // 价格是输入框，逐字符触发会打一串请求；250ms 内合并成一次
    window.clearTimeout(debounceTimer)
    debounceTimer = window.setTimeout(() => void load(true), 250)
  },
)

function search() {
  filter.keyword = keywordInput.value.trim()
  void load(true)
}

function clearAll() {
  filter.campusId = null
  filter.categoryId = null
  filter.priceMax = null
  filter.supportMail = false
  filter.sort = 'latest'
  filter.keyword = ''
  keywordInput.value = ''
  void load(true)
}

function pickCategory(id: number | null) {
  filter.categoryId = id
}

/* ------------------------------ 字典 ------------------------------ */

async function loadDict() {
  dictState.value = 'loading'
  try {
    await campus.ensureLoaded()
    dictState.value = 'ready'
  } catch {
    // 字典挂了不等于列表挂了：关键词搜索仍然可用，属于能力降级
    dictState.value = 'error'
  }
}

/* ------------------------------ 触底加载 ------------------------------ */

const sentinel = ref<HTMLElement | null>(null)
let io: IntersectionObserver | null = null

onMounted(async () => {
  await loadDict()
  await load(true)
  ready = true

  if ('IntersectionObserver' in window) {
    io = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) loadMore()
      },
      { rootMargin: '240px' },
    )
    if (sentinel.value) io.observe(sentinel.value)
  }
})

onBeforeUnmount(() => io?.disconnect())
</script>

<template>
  <div class="page">
    <!-- 搜索 + 智能找物入口：两个入口并列，普通搜索不能砍 -->
    <div class="searchbar">
      <input
        v-model="keywordInput"
        class="searchbar__input"
        type="search"
        placeholder="搜索你需要的闲置"
        aria-label="搜索商品"
        @keyup.enter="search"
      />
      <button class="btn btn--primary searchbar__btn" type="button" @click="search">搜索</button>
    </div>

    <router-link :to="{ name: 'agent' }" class="agent-entry">
      <div>
        <p class="agent-entry__title">不想翻？试试智能找物</p>
        <p class="agent-entry__desc">说说用途、预算和校区，帮你找真实闲置</p>
      </div>
      <span class="agent-entry__arrow">↗</span>
    </router-link>

    <!-- 字典挂了：不藏起来，明说「筛选不可用但还能搜」 -->
    <StateBlock
      v-if="dictState === 'error'"
      class="dict-degrade"
      state="degrade"
      title="筛选条件暂时没加载出来"
      desc="不影响浏览：上面的搜索框仍然可用，也可以直接看下面的在售列表。"
      @retry="loadDict"
    />

    <section class="filter card">
      <div class="filter__row">
        <label class="field">
          <span class="field__label">校区</span>
          <select v-model="filter.campusId" class="select" :disabled="dictState !== 'ready'">
            <option :value="null">不限校区</option>
            <!-- 选项来自 GET /campuses，后台加校区这里自动出现（AC-17） -->
            <option v-for="c in campus.options" :key="c.value" :value="c.value">{{ c.label }}</option>
          </select>
        </label>

        <label class="field field--price">
          <span class="field__label">价格上限</span>
          <input
            v-model.number="filter.priceMax"
            class="input"
            type="number"
            min="0"
            inputmode="numeric"
            placeholder="不限"
          />
        </label>

        <label class="field field--switch">
          <input v-model="filter.supportMail" type="checkbox" />
          <span>只看可邮寄</span>
        </label>
      </div>

      <div class="cats">
        <button
          class="cat"
          :class="{ 'is-active': filter.categoryId === null }"
          type="button"
          @click="pickCategory(null)"
        >
          全部
        </button>
        <button
          v-for="c in topCategories"
          :key="c.id"
          class="cat"
          :class="{ 'is-active': filter.categoryId === c.id }"
          type="button"
          :disabled="dictState !== 'ready'"
          @click="pickCategory(c.id)"
        >
          {{ c.name }}
        </button>
      </div>

      <!-- 选中顶级类目后，展开它的子类（两级类目，别把子类和顶级平铺在一起） -->
      <div v-if="childCategories.length" class="cats cats--child">
        <button
          v-for="c in childCategories"
          :key="c.id"
          class="cat cat--child"
          :class="{ 'is-active': filter.categoryId === c.id }"
          type="button"
          @click="pickCategory(c.id)"
        >
          {{ c.name }}
        </button>
      </div>

      <div v-if="activeCount" class="filter__foot">
        <span class="muted">已选 {{ activeCount }} 个条件</span>
        <button class="link" type="button" @click="clearAll">清空筛选</button>
      </div>
    </section>

    <div class="section-head">
      <h2 class="section-head__title">
        {{ filter.keyword ? `“${filter.keyword}”的搜索结果` : '新鲜闲置' }}
      </h2>
      <div class="section-head__right">
        <span class="muted">{{ state === 'ready' ? `共 ${total} 件` : '' }}</span>
        <select v-model="filter.sort" class="select select--sort" aria-label="排序方式">
          <option v-for="o in SORT_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
      </div>
    </div>

    <StateBlock v-if="state === 'loading'" state="loading" :rows="3" />

    <StateBlock
      v-else-if="state === 'error'"
      state="error"
      title="内容没能加载出来"
      desc="网络似乎不太稳定，重试即可，筛选条件不会丢。"
      @retry="load(true)"
    >
      <template #actions>
        <button class="btn btn--ghost" type="button" @click="clearAll">修改筛选条件</button>
      </template>
    </StateBlock>

    <StateBlock
      v-else-if="!items.length"
      state="empty"
      title="没有符合条件的商品"
      desc="没有符合全部条件的商品，可调整筛选后再找。"
    >
      <template #actions>
        <button class="btn btn--primary" type="button" @click="clearAll">重置全部筛选</button>
        <button v-if="filter.campusId" class="btn btn--ghost" type="button" @click="filter.campusId = null">
          切换校区筛选
        </button>
        <button v-if="filter.supportMail" class="btn btn--ghost" type="button" @click="filter.supportMail = false">
          关闭「可邮寄」筛选
        </button>
        <!-- 教程 2.2 写的第三个出口（先退回再放宽，最后换搜索方式）；带关键词过去省得重说 -->
        <router-link class="btn btn--ghost" :to="{ name: 'agent', query: filter.keyword ? { q: filter.keyword } : {} }">
          去用智能找物
        </router-link>
      </template>
    </StateBlock>

    <template v-else>
      <div class="grid">
        <ProductCard v-for="p in items" :key="p.id" :product="p" actions="view" />
      </div>

      <!-- 触底自动加载 + 手动兜底按钮（部分环境拿不到 IntersectionObserver） -->
      <div ref="sentinel" class="list-foot">
        <span v-if="loadingMore" class="muted">加载中…</span>
        <button v-else-if="hasMore" class="btn btn--ghost" type="button" @click="loadMore">
          加载更多
        </button>
        <span v-else class="muted">没有更多了</span>
      </div>

      <!-- 未限校区时提示跨校规则，避免用户以为看到的是全校商品 -->
      <p v-if="!hasMore && !filter.campusId" class="foot-hint">已展示全部校区 · 跨校交易请先切换校区</p>
    </template>
  </div>
</template>

<style scoped>
.foot-hint {
  margin: var(--space-10) 0 0;
  text-align: center;
  font-size: var(--font-size-xs);
  color: var(--color-text-4);
}

.searchbar {
  display: flex;
  gap: var(--space-8);
  margin-bottom: var(--space-10);
}

.searchbar__input {
  flex: 1;
  height: 38px;
  padding: 0 var(--space-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-pill);
  background: var(--color-surface);
  font-size: var(--font-size-base);
  font-family: inherit;
  color: var(--color-text-1);
}

.searchbar__input::placeholder {
  color: var(--color-text-4);
}

.searchbar__input:focus {
  outline: none;
  border-color: var(--color-primary);
}

.searchbar__btn {
  height: 38px;
  padding: 0 var(--space-16);
  border-radius: var(--radius-pill);
}

.agent-entry {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-12);
  padding: var(--space-12) var(--space-14);
  margin-bottom: var(--space-10);
  border-radius: var(--radius-lg);
  background: var(--color-primary-weak);
}

.agent-entry__title {
  margin: 0;
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-medium);
  color: var(--color-primary);
}

.agent-entry__desc {
  margin: var(--space-2) 0 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.agent-entry__arrow {
  color: var(--color-primary);
  font-size: var(--font-size-2xl);
}

.dict-degrade {
  margin-bottom: var(--space-10);
}

.filter {
  padding: var(--space-12) var(--space-14);
  margin-bottom: var(--space-12);
}

.filter__row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-10);
  align-items: flex-end;
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.field--price {
  width: 96px;
}

.field--switch {
  flex-direction: row;
  align-items: center;
  gap: var(--space-6);
  height: 34px;
  white-space: nowrap;
}

.select,
.input {
  height: 34px;
  padding: 0 var(--space-10);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  font-size: var(--font-size-md);
  color: var(--color-text-1);
  font-family: inherit;
}

.select:disabled {
  color: var(--color-text-4);
  background: var(--color-surface-subtle);
}

.select:focus,
.input:focus {
  outline: none;
  border-color: var(--color-primary);
}

.cats {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-6);
  margin-top: var(--space-10);
}

.cats--child {
  margin-top: var(--space-6);
  padding-left: var(--space-10);
  border-left: 2px solid var(--color-primary-weak);
}

.cat {
  height: 26px;
  padding: 0 var(--space-10);
  border-radius: var(--radius-pill);
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
  color: var(--color-text-2);
  font-size: var(--font-size-sm);
  font-family: inherit;
  cursor: pointer;
}

.cat.is-active {
  background: var(--color-primary);
  border-color: var(--color-primary);
  color: var(--color-on-primary);
}

.cat:disabled {
  color: var(--color-text-4);
  cursor: not-allowed;
}

.cat--child {
  background: var(--color-surface);
}

.filter__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: var(--space-10);
  padding-top: var(--space-8);
  border-top: 1px solid var(--color-border-subtle);
  font-size: var(--font-size-sm);
}

.link {
  padding: 0;
  border: 0;
  background: none;
  color: var(--color-link);
  font-family: inherit;
  font-size: inherit;
  cursor: pointer;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-8);
  margin: 0 0 var(--space-10);
}

.section-head__title {
  min-width: 0;
  margin: 0;
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-1);
}

.section-head__right {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  /* 长搜索词把标题挤窄时，「共 0 件」不能三个字竖着折行 */
  white-space: nowrap;
  gap: var(--space-8);
}

/* 排序比筛选常用且改动即时，做成小尺寸下拉，不占一整行 */
.select--sort {
  height: 28px;
  padding: 0 var(--space-6);
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-10);
}

.list-foot {
  display: grid;
  place-items: center;
  padding: var(--space-16) 0 var(--space-8);
  font-size: var(--font-size-sm);
}
</style>
