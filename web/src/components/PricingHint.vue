<script setup lang="ts">
/**
 * 建议价卡片（契约 2.5 的前端行为）
 *
 * 几条不能破的：
 * - **不自动填价**，只有用户点「用这个价」才写进输入框；
 * - `suggested` 为 null 时整块不显示，不写「暂无数据」——那是无意义的信息；
 * - 成色一换先清掉旧价，旧价格挂在新成色下面比不显示更误导；
 * - 定价失败不影响发布，所以错误一律静默，不弹红字。
 */
import { onBeforeUnmount, ref, watch } from 'vue'
import { getPricingSuggest } from '@/api'
import type { ConditionLevel, PricingSuggest } from '@/types/api'

const props = defineProps<{
  /** 二级类目 id；父类或未选时为 null，不请求（接口会 400） */
  categoryId: number | null
  campusId: number | null
  condition: ConditionLevel | null
}>()

const emit = defineEmits<{ apply: [price: number] }>()

const data = ref<PricingSuggest | null>(null)
const loading = ref(false)

/** 请求序号：连续切类目/成色时只认最后一次，避免慢请求覆盖新结果 */
let seq = 0
onBeforeUnmount(() => {
  seq += 1
})

async function load() {
  data.value = null
  if (!props.categoryId || !props.campusId) {
    loading.value = false
    return
  }
  const my = ++seq
  loading.value = true
  try {
    const res = await getPricingSuggest({
      categoryId: props.categoryId,
      campusId: props.campusId,
      condition: props.condition,
    })
    if (my === seq) data.value = res
  } catch {
    // 定价是锦上添花，失败就当没有，不能让用户以为发布坏了
    if (my === seq) data.value = null
  } finally {
    if (my === seq) loading.value = false
  }
}

watch(() => [props.categoryId, props.campusId, props.condition], load, { immediate: true })

function useThis() {
  if (data.value?.suggested != null) emit('apply', data.value.suggested)
}
</script>

<template>
  <p v-if="loading" class="ph ph--loading">正在按同类商品估价…</p>

  <div v-else-if="data && data.suggested !== null" class="ph card">
    <div class="ph__body">
      <p class="ph__main">
        {{ data.scope === 'global' ? '参考全校同类：约' : '同类成交价约' }}
        <b>¥{{ data.suggested }}</b>
      </p>
      <!-- 区间与样本数单独一行：窄屏下和按钮挤在同一行会把「样本」折成两行 -->
      <p class="ph__range">{{ data.low }}–{{ data.high }} 元 · {{ data.sampleSize }} 条样本</p>
      <p v-if="data.conditionFallback" class="ph__note">同类各成色合并统计</p>
    </div>
    <button class="ph__btn" type="button" @click="useThis">用这个价</button>
  </div>
</template>

<style scoped>
.ph {
  margin: 0;
}

.ph--loading {
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}

.ph.card {
  display: flex;
  align-items: center;
  gap: var(--space-12);
  padding: var(--space-12) var(--space-14);
  background: var(--color-bg-page);
}

.ph__body {
  flex: 1;
  min-width: 0;
}

.ph__main {
  margin: 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.ph__main b {
  font-size: var(--font-size-lg);
  color: var(--color-primary);
}

.ph__range {
  margin: var(--space-2) 0 0;
  font-size: var(--font-size-xs);
  color: var(--color-text-3);
}

.ph__note {
  margin: var(--space-2) 0 0;
  font-size: var(--font-size-xs);
  color: var(--color-text-3);
}

.ph__btn {
  flex: none;
  padding: var(--space-6) var(--space-12);
  border: 1px solid var(--color-primary);
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--color-primary);
  font-size: var(--font-size-sm);
  cursor: pointer;
}
</style>
