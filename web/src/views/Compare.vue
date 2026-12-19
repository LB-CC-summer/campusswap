<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import StateBlock from '@/components/StateBlock.vue'
import { getProduct } from '@/api'
import { useCompareStore } from '@/stores/compare'
import { productStatusText } from '@/utils/status'
import { attributeLabel, attributeValue } from '@/utils/attributes'
import type { ProductDetail } from '@/types/api'

const compare = useCompareStore()
const state = ref<'loading' | 'ready' | 'error' | 'empty'>('loading')
const products = ref<ProductDetail[]>([])
const errMsg = ref('')

interface Row {
  label: string
  /** 每列的展示值与缺失类型 */
  cells: { text: string; kind: 'value' | 'missing' | 'na' }[]
}

async function load() {
  if (!compare.ids.length) {
    state.value = 'empty'
    return
  }
  state.value = 'loading'
  try {
    const rows = await Promise.all(compare.ids.map((id) => getProduct(id)))
    products.value = rows
    state.value = 'ready'
  } catch (e) {
    errMsg.value = e instanceof Error ? e.message : '请求失败'
    state.value = 'error'
  }
}

onMounted(load)

/** 维度取所有商品属性键的并集；某商品没有该键 → 不适用（—），有键但值为空 → 未填写 */
const attrLabels = computed(() => {
  const set = new Set<string>()
  products.value.forEach((p) => Object.keys(p.attributes).forEach((k) => set.add(k)))
  return Array.from(set)
})

const rows = computed<Row[]>(() => {
  const list: Row[] = []

  const base = (label: string, getter: (p: ProductDetail) => string): Row => ({
    label,
    cells: products.value.map((p) => ({ text: getter(p), kind: 'value' as const })),
  })

  list.push(base('价格', (p) => `¥${Number(p.price).toFixed(2)}`))
  list.push(base('校区', (p) => p.campusName))
  list.push(base('履约', (p) => (p.supportMail ? '可邮寄' : '仅面交')))
  list.push(base('状态', (p) => productStatusText[p.status]))

  attrLabels.value.forEach((key) => {
    list.push({
      // 维度标签走映射表（edition → 版次、has_notes → 含笔记）；值走 attributeValue，
      // 真值不再直出成 true。缺失（某商品没这个键）仍显示 —。
      label: attributeLabel(key),
      cells: products.value.map((p) => {
        if (!(key in p.attributes)) return { text: '—', kind: 'na' as const }
        const v = p.attributes[key]
        if (v === null || v === '') return { text: '未填写', kind: 'missing' as const }
        return { text: attributeValue(key, v), kind: 'value' as const }
      }),
    })
  })

  return list
})

/** 前端只做字段对照，不做"哪个更好"的主观判断；分析文本应由后端给出 */
const allSameCampus = computed(() => new Set(products.value.map((p) => p.campusName)).size === 1)
</script>

<template>
  <div class="page">
    <h1 class="title">商品对比</h1>

    <StateBlock v-if="state === 'loading'" state="loading" :rows="3" />

    <StateBlock v-else-if="state === 'error'" state="error" :desc="errMsg" @retry="load" />

    <StateBlock
      v-else-if="state === 'empty'"
      state="empty"
      title="请至少选择 2 件商品"
      desc="在集市或找物结果里点「加入对比」，最多 3 件。"
    >
      <template #actions>
        <router-link class="btn btn--primary" :to="{ name: 'market' }">去集市挑选</router-link>
      </template>
    </StateBlock>

    <template v-else>
      <div class="table card">
        <table>
          <thead>
            <tr>
              <th class="table__dim">比较维度</th>
              <th v-for="p in products" :key="p.id" class="table__col">
                <router-link :to="{ name: 'product-detail', params: { id: p.id } }">
                  <img class="table__img" :src="p.coverUrl ?? ''" :alt="p.title" />
                  <span class="table__name">{{ p.title }}</span>
                  <span class="table__price">¥{{ Number(p.price).toFixed(2) }}</span>
                </router-link>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.label">
              <th class="table__dim">{{ r.label }}</th>
              <td v-for="(c, i) in r.cells" :key="i" :class="`cell--${c.kind}`">{{ c.text }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p class="legend">
        — 表示该维度不适用；「未填写」为卖家未填，建议先站内咨询确认。
      </p>

      <section class="analysis card">
        <p class="analysis__title">AI 对比分析</p>
        <p class="analysis__text">
          {{ allSameCampus ? '所选商品均为' + products[0].campusName + '，' : '所选商品跨校区，注意履约方式，' }}
          共 {{ products.length }} 件。缺失项已在上表标出，建议先站内咨询确认再决定。
        </p>
      </section>

      <div class="foot">
        <button class="btn btn--ghost" type="button" @click="compare.clear()">清空对比</button>
        <router-link class="btn btn--primary" :to="{ name: 'market' }">继续挑选</router-link>
      </div>
    </template>
  </div>
</template>

<style scoped>
.title {
  margin: 4px 0 14px;
  font-size: 17px;
  font-weight: 500;
}

.table {
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

th,
td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--color-border);
  text-align: left;
  vertical-align: top;
  font-weight: 400;
}

thead th {
  border-bottom: 1px solid var(--color-border);
}

.table__dim {
  width: 96px;
  color: var(--color-text-3);
  white-space: nowrap;
}

.table__col {
  min-width: 150px;
}

.table__img {
  width: 100%;
  max-width: 120px;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  border-radius: var(--radius-sm);
  display: block;
  margin-bottom: 6px;
}

.table__name {
  display: block;
  line-height: 1.4;
}

.table__price {
  display: block;
  color: var(--color-danger);
  margin-top: 2px;
}

.cell--missing {
  color: var(--color-warning-fg);
}

.cell--na {
  color: var(--color-text-3);
}

.legend {
  margin: 8px 2px 14px;
  font-size: 11px;
  color: var(--color-text-3);
}

.analysis {
  padding: 12px 14px;
  background: var(--color-primary-weak);
  border-color: var(--color-primary-weak);
}

.analysis__title {
  margin: 0;
  font-size: 13px;
  font-weight: 500;
  color: var(--color-primary);
}

.analysis__text {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--color-text-2);
  line-height: 1.7;
}

.foot {
  display: flex;
  gap: 8px;
  margin-top: 14px;
}
</style>
