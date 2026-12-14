<script setup lang="ts">
/**
 * 两级分类选择器。
 *
 * 入口、草稿卡、手填表单三处都要选分类，逻辑一模一样，所以抽出来一份：
 * 大类必选；该大类下有二级时才出现细分下拉，细分默认「不细分（归入某大类）」。
 * 后端 `/categories` 返回的是全量平铺，直接塞一个 select 会出现「数码」和
 * 「电脑外设」并列的层级混排，用户分不清自己选的是哪一层。
 */
import { computed } from 'vue'
import type { Category } from '@/types/api'

const props = defineProps<{
  categories: Category[]
  /** 一级类目 id */
  topId: number | null
  /** 最终提交用的类目 id（可能等于 topId，表示不细分） */
  subId: number | null
  /** 未选到二级时的行内提示；有值就标红 */
  error?: string
}>()

const emit = defineEmits<{
  'update:topId': [id: number | null]
  'update:subId': [id: number | null]
}>()

const tops = computed(() => props.categories.filter((c) => c.parentId === null))
const subs = computed(() =>
  props.topId === null ? [] : props.categories.filter((c) => c.parentId === props.topId),
)
const topName = computed(() => tops.value.find((c) => c.id === props.topId)?.name ?? '')

const top = computed({
  get: () => props.topId,
  set: (v: number | null) => emit('update:topId', v),
})
const sub = computed({
  get: () => props.subId,
  set: (v: number | null) => emit('update:subId', v),
})
</script>

<template>
  <div class="cp">
    <div class="cp__row">
      <select v-model="top" class="cp__sel" :class="{ 'cp__sel--err': error }">
        <option :value="null" disabled>请选择大类</option>
        <option v-for="c in tops" :key="c.id" :value="c.id">{{ c.name }}</option>
      </select>
      <!-- 只有该大类下面挂了二级才显示，避免出现一个空下拉 -->
      <select v-if="subs.length" v-model="sub" class="cp__sel" :class="{ 'cp__sel--err': error }">
        <option :value="topId">不细分（归入{{ topName }}）</option>
        <option v-for="c in subs" :key="c.id" :value="c.id">{{ c.name }}</option>
      </select>
    </div>
    <p v-if="error" class="cp__err">{{ error }}</p>
  </div>
</template>

<style scoped>
.cp__row {
  display: flex;
  gap: var(--space-8);
}

.cp__sel {
  flex: 1;
  min-width: 0;
  height: 40px;
  padding: 0 var(--space-10);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-size: var(--font-size-sm);
  outline: none;
}

.cp__sel:focus {
  border-color: var(--color-primary);
}

.cp__sel--err {
  border-color: var(--color-danger);
}

.cp__err {
  margin: var(--space-6) 0 0;
  font-size: var(--font-size-sm);
  color: var(--color-danger);
}
</style>
