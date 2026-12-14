<script setup lang="ts">
/**
 * 草稿卡（走查 P0-1 / ref-2、ref-3）。
 *
 * 生成之后不再把 8 行表单摊在用户面前：标题、描述按成品样式排好，
 * 值都收进标签行（价格、分类、校区、履约、成色），缺的项标出来，点标签就地改。
 * 图片不在这里：它是上架必填，留在卡片下方常驻（见 Publish.vue）。
 *
 * 标题和描述是「可编辑的成品」，所以直接用无边框的 input / textarea，
 * 看起来像文字、点进去就能改，不做「点一下变输入框」的双份状态。
 */
import { computed, ref } from 'vue'
import CategoryPicker from '@/components/CategoryPicker.vue'
import { CONDITION_LEVELS } from '@/types/api'
import type { Campus, Category, ConditionLevel } from '@/types/api'

const props = defineProps<{
  title: string
  description: string
  price: string
  condition: ConditionLevel | null
  supportMail: boolean
  mailLocked: boolean
  categories: Category[]
  topCategoryId: number | null
  categoryId: number | null
  campuses: Campus[]
  campusId: number | null
  /** 校验错误键：price / categoryId / campusId / title */
  errors: Record<string, string>
  campusHint: string
}>()

const emit = defineEmits<{
  'update:title': [v: string]
  'update:description': [v: string]
  'update:price': [v: string]
  'update:condition': [v: ConditionLevel | null]
  'update:topCategoryId': [v: number | null]
  'update:categoryId': [v: number | null]
  'update:campusId': [v: number | null]
  'toggle-mail': []
}>()

type Panel = '' | 'price' | 'category' | 'condition' | 'campus' | 'mail'
const panel = ref<Panel>('')

const categoryName = computed(() => {
  const hit = props.categories.find((c) => c.id === props.categoryId)
  if (!hit) return ''
  const parent = props.categories.find((c) => c.id === hit.parentId)
  return parent ? `${parent.name} / ${hit.name}` : hit.name
})
const campusName = computed(() => props.campuses.find((c) => c.id === props.campusId)?.name ?? '')

const price = computed({
  get: () => props.price,
  set: (v: string) => emit('update:price', v),
})
const condition = computed({
  get: () => props.condition,
  set: (v: ConditionLevel | null) => emit('update:condition', v),
})
const campusId = computed({
  get: () => props.campusId,
  set: (v: number | null) => emit('update:campusId', v),
})
const topCategoryId = computed({
  get: () => props.topCategoryId,
  set: (v: number | null) => emit('update:topCategoryId', v),
})
const categoryId = computed({
  get: () => props.categoryId,
  set: (v: number | null) => emit('update:categoryId', v),
})

/** 点标签先跳到对应那一项，避免面板打开后还要找 */
function open(p: Panel) {
  panel.value = panel.value === p ? '' : p
}
</script>

<template>
  <section class="dc card">
    <input
      class="dc__title"
      type="text"
      maxlength="40"
      placeholder="标题"
      :value="title"
      @input="emit('update:title', ($event.target as HTMLInputElement).value)"
    />
    <textarea
      class="dc__desc"
      rows="3"
      maxlength="500"
      placeholder="描述（成色、入手时间、有无配件）"
      :value="description"
      @input="emit('update:description', ($event.target as HTMLTextAreaElement).value)"
    />

    <div class="dc__tags">
      <span class="dc__tag dc__tag--price" :class="{ 'is-miss': errors.price }" @click="open('price')">
        {{ price ? `¥${price}` : '价格未填' }}
      </span>
      <span class="dc__tag" :class="{ 'is-miss': errors.categoryId }" @click="open('category')">
        {{ categoryName || '分类未选' }}
      </span>
      <span class="dc__tag" :class="{ 'is-miss': errors.campusId }" @click="open('campus')">
        {{ campusName || '校区未选' }}
      </span>
      <span class="dc__tag" @click="open('mail')">{{ supportMail ? '可邮寄' : '仅面交' }}</span>
      <span class="dc__tag" :class="{ 'is-miss': !condition }" @click="open('condition')">
        {{ condition || '成色未选' }}
      </span>
    </div>
    <p class="dc__foot">点标签可改</p>

    <div v-if="panel" class="dc__panel">
      <div v-if="panel === 'price'" class="dc__row">
        <span class="dc__lbl">价格</span>
        <input v-model="price" class="dc__input" type="number" inputmode="decimal" placeholder="0.00" />
        <span class="dc__unit">元</span>
      </div>

      <div v-if="panel === 'category'" class="dc__row dc__row--block">
        <span class="dc__lbl">分类</span>
        <CategoryPicker
          v-model:top-id="topCategoryId"
          v-model:sub-id="categoryId"
          :categories="categories"
          :error="errors.categoryId"
        />
      </div>

      <div v-if="panel === 'condition'" class="dc__row">
        <span class="dc__lbl">成色</span>
        <select v-model="condition" class="dc__input">
          <option :value="null">不填写</option>
          <option v-for="lv in CONDITION_LEVELS" :key="lv" :value="lv">{{ lv }}</option>
        </select>
      </div>

      <div v-if="panel === 'campus'" class="dc__row">
        <span class="dc__lbl">校区</span>
        <select v-model="campusId" class="dc__input">
          <option :value="null" disabled>请选择校区</option>
          <option v-for="c in campuses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </div>

      <div v-if="panel === 'mail'" class="dc__row">
        <span class="dc__lbl">履约</span>
        <button class="dc__switch" type="button" :disabled="mailLocked" @click="emit('toggle-mail')">
          {{ supportMail ? '可邮寄（运费另议）' : '仅面交' }}
        </button>
        <span v-if="mailLocked" class="dc__lock">跨市校区只能邮寄</span>
      </div>
    </div>

    <p v-if="campusHint" class="dc__warn">{{ campusHint }}</p>
  </section>
</template>

<style scoped>
.dc {
  padding: var(--space-14);
}

.dc__title {
  width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--color-text-1);
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-bold);
  line-height: var(--leading-tight);
  outline: none;
}

.dc__desc {
  width: 100%;
  margin-top: var(--space-8);
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--color-text-2);
  font-size: var(--font-size-sm);
  line-height: var(--leading-normal);
  resize: none;
  outline: none;
}

.dc__title::placeholder,
.dc__desc::placeholder {
  color: var(--color-text-4);
}

.dc__tags {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-6);
  margin-top: var(--space-12);
  padding-top: var(--space-12);
  border-top: 1px solid var(--color-border-subtle);
}

.dc__tag {
  display: inline-flex;
  align-items: center;
  height: 26px;
  padding: 0 var(--space-10);
  border-radius: var(--radius-xs);
  background: var(--color-surface-subtle);
  color: var(--color-text-2);
  font-size: var(--font-size-sm);
  cursor: pointer;
}

/* 缺项：浅绿底 + 主色字，和图上的「成色未选」一致，点到就是补它 */
.dc__tag.is-miss {
  background: var(--color-primary-weak);
  color: var(--color-primary);
}

.dc__tag--price {
  background: var(--color-booking-bg);
  color: var(--color-price);
  font-family: var(--font-family-number);
  font-weight: var(--font-weight-medium);
}

.dc__foot {
  margin: var(--space-8) 0 0;
  text-align: right;
  font-size: var(--font-size-xs);
  color: var(--color-text-4);
}

.dc__panel {
  margin-top: var(--space-10);
  padding-top: var(--space-10);
  border-top: 1px dashed var(--color-border);
  display: flex;
  flex-direction: column;
  gap: var(--space-8);
}

.dc__row {
  display: flex;
  align-items: center;
  gap: var(--space-10);
}

.dc__row--block {
  align-items: flex-start;
  flex-direction: column;
  gap: var(--space-6);
}

.dc__lbl {
  flex: none;
  width: 40px;
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}

.dc__input {
  flex: 1;
  min-width: 0;
  height: 38px;
  padding: 0 var(--space-10);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-size: var(--font-size-sm);
  outline: none;
}

.dc__input:focus {
  border-color: var(--color-primary);
}

.dc__unit {
  flex: none;
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}

.dc__switch {
  flex: 1;
  height: 38px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-size: var(--font-size-sm);
  cursor: pointer;
}

.dc__switch:disabled {
  color: var(--color-text-3);
  cursor: not-allowed;
}

.dc__lock {
  flex: none;
  font-size: var(--font-size-xs);
  color: var(--color-text-3);
}

.dc__warn {
  margin: var(--space-8) 0 0;
  font-size: var(--font-size-xs);
  line-height: var(--leading-normal);
  color: var(--color-warning-fg);
}
</style>
