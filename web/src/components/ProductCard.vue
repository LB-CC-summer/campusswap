<script setup lang="ts">
import { computed } from 'vue'
import type { Money, ProductStatus } from '@/types/api'

/**
 * 卡片只需要这几个字段（已扁平化，与契约 ProductListItem 一致）。
 * 集市列表项可直接传；找物卡片用 toCard() 转一下。
 */
export interface CardProduct {
  id: number
  title: string
  price: Money
  /** 无图返回 null，卡片显示占位图 */
  coverUrl: string | null
  status: ProductStatus
  campusShortName: string
  supportMail: boolean
}

/** 无图占位（内联 SVG，不依赖外网） */
const PLACEHOLDER =
  'data:image/svg+xml;charset=utf-8,' +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480"><rect width="100%" height="100%" fill="#f0f4f2"/><text x="50%" y="50%" font-family="sans-serif" font-size="28" fill="#98a29e" text-anchor="middle" dominant-baseline="middle">暂无图片</text></svg>',
  )

const props = withDefaults(
  defineProps<{
    product: CardProduct
    /** agent 模式额外渲染「符合什么 / 缺什么」两行标签 */
    mode?: 'grid' | 'agent'
    matchedTags?: string[]
    missingFields?: string[]
    selected?: boolean
    /**
     * full：收藏 + 加入对比 + 查看（第二轮遗留，找物页还在用）
     * view：只保留「查看」（Alpha 的集市页用——收藏与对比不在本期范围，
     *       放一个点了没反应的按钮比不放更糟）
     */
    actions?: 'full' | 'view'
  }>(),
  { mode: 'grid', matchedTags: () => [], missingFields: () => [], selected: false, actions: 'full' },
)

defineEmits<{
  (e: 'favorite', id: number): void
  (e: 'toggle-compare', id: number): void
}>()

/** 状态 → 文案与配色；新增枚举值会在此处编译报错，不会静默显示空白 */
const statusMap: Record<ProductStatus, { text: string; cls: string }> = {
  draft: { text: '草稿', cls: '' },
  on_sale: { text: '在售', cls: 'tag--sale' },
  reserved: { text: '已预订', cls: 'tag--booking' },
  sold: { text: '已售出', cls: '' },
  removed: { text: '已下架', cls: '' },
}

const status = computed(() => statusMap[props.product.status] ?? { text: '未知状态', cls: '' })
const priceText = computed(() => {
  const n = Number(props.product.price)
  return n === 0 ? '免费赠送' : `¥${n.toFixed(2).replace(/\.00$/, '')}`
})
</script>

<template>
  <article
    class="pcard"
    :class="{ 'is-selected': selected, 'is-off': product.status === 'sold' || product.status === 'removed' }"
  >
    <router-link :to="{ name: 'product-detail', params: { id: product.id } }" class="pcard__media">
      <img :src="product.coverUrl ?? PLACEHOLDER" :alt="product.title" loading="lazy" />
      <span v-if="product.status !== 'on_sale'" class="pcard__status tag" :class="status.cls">
        {{ status.text }}
      </span>
    </router-link>

    <div class="pcard__body">
      <h3 class="pcard__title">
        <router-link :to="{ name: 'product-detail', params: { id: product.id } }">{{ product.title }}</router-link>
      </h3>

      <p class="pcard__price">{{ priceText }}</p>

      <!-- 校区 + 履约方式：AC-18 要求卡片能看出是否可邮寄 -->
      <p class="pcard__meta">
        <span>{{ product.campusShortName }}</span>
        <span class="dot">·</span>
        <span>{{ status.text }}</span>
        <span class="dot">·</span>
        <span>{{ product.supportMail ? '可邮寄' : '仅面交' }}</span>
      </p>

      <!-- 找物卡片专属：符合什么 / 缺什么（AC-06） -->
      <div v-if="mode === 'agent' && (matchedTags.length || missingFields.length)" class="pcard__tags">
        <span v-for="t in matchedTags" :key="t" class="tag tag--sale">{{ t }}</span>
        <span v-for="f in missingFields" :key="f" class="tag tag--booking">{{ f }}未填写</span>
      </div>

      <div class="pcard__actions">
        <template v-if="actions === 'full'">
          <button class="pcard__link" type="button" @click="$emit('favorite', product.id)">收藏</button>
          <button
            class="pcard__link"
            type="button"
            :disabled="product.status !== 'on_sale'"
            @click="$emit('toggle-compare', product.id)"
          >
            {{ selected ? '取消对比' : '加入对比' }}
          </button>
        </template>
        <router-link
          class="pcard__consult"
          :to="{ name: 'product-detail', params: { id: product.id } }"
        >
          {{ product.status === 'on_sale' ? '查看详情' : '看详情' }}
        </router-link>
      </div>
    </div>
  </article>
</template>

<style scoped>
.pcard {
  display: flex;
  flex-direction: column;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  overflow: hidden;
  transition: border-color 0.15s, transform 0.15s;
}

.pcard:hover {
  border-color: var(--color-border);
}

.pcard.is-selected {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 2px var(--color-primary-weak);
}

.pcard.is-off {
  opacity: 0.72;
}

.pcard__media {
  position: relative;
  display: block;
  aspect-ratio: 4 / 3;
  background: var(--color-surface-subtle);
}

.pcard__media img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.pcard__status {
  position: absolute;
  left: 8px;
  top: 8px;
  background: rgba(255, 255, 255, 0.94);
}

.pcard__body {
  padding: 10px 12px 12px;
  display: flex;
  flex-direction: column;
  /* 撑满卡片剩余高度，配合 .pcard__actions 的 margin-top:auto 做底部对齐 */
  flex: 1;
  gap: 4px;
}

.pcard__title {
  margin: 0;
  font-size: 14px;
  font-weight: 400;
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.pcard__price {
  margin: 0;
  color: var(--color-danger);
  font-size: 16px;
  font-weight: 500;
}

.pcard__meta {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-3);
  display: flex;
  gap: 2px;
  /* 稿子上限 10 字：校区短名 + 状态 + 履约，超长省略而不是换行 */
  white-space: nowrap;
  overflow: hidden;
}

.pcard__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 2px;
}

.pcard__actions {
  display: flex;
  align-items: center;
  gap: 12px;
  /* 标签行数不同会让同排卡片高度参差，让操作区吸底，按钮就能对齐 */
  margin-top: auto;
  padding-top: 6px;
  font-size: 12px;
}

.pcard__link {
  border: 0;
  background: none;
  padding: 0;
  color: var(--color-text-2);
  cursor: pointer;
}

.pcard__link:disabled {
  color: var(--color-text-3);
  cursor: not-allowed;
}

.pcard__consult {
  margin-left: auto;
  color: var(--color-primary);
}
</style>
