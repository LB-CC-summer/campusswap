<script setup lang="ts">
/**
 * 追问卡（草稿态）。
 *
 * 走查 P1-3：原来三项各占一行控件、退出是灰色小字「不用了」，在手机上像一张表格。
 * 现在一个输入框答完，服务端自己抽（成色也在这句话里，前端不解析）；
 * 关闭走右上角 ×，关掉后父级留一行「补两句更准 ›」能回来。
 *
 * 走查 P0-2：成色只留一个可编辑入口——表单（或草稿卡）已经选了成色，
 * 父级会把 `condition` 从 asks 里过滤掉，卡片就不问第二遍。
 */
import { computed, ref } from 'vue'
import type { CopyAsk } from '@/types/api'

const props = defineProps<{
  asks: CopyAsk[]
  loading: boolean
}>()

const emit = defineEmits<{
  submit: [text: string]
  close: []
}>()

const text = ref('')

const hasCondition = computed(() => props.asks.includes('condition'))

const hint = computed(() =>
  hasCondition.value
    ? '成色、用了多久、有没有磕碰，一句说完就行'
    : '用了多久、有没有划痕，答一句就行',
)

/** 按第一个要问的项给例子，别在只剩「型号」时还在提示写成色 */
const placeholder = computed(() => {
  const first = props.asks[0]
  if (first === 'condition') return '例如：八成新，用了一年'
  if (first === 'model') return '例如：M185、第七版'
  if (first === 'accessory') return '例如：带电源线、包装盒'
  return '例如：用了一年，灯罩有一道细痕'
})

function submit() {
  const v = text.value.trim()
  if (!v || props.loading) return
  emit('submit', v)
}

/** 父级确认更新成功后再清空，失败时输入还留着，用户不用重打一遍 */
function reset() {
  text.value = ''
}

defineExpose({ reset })
</script>

<template>
  <section class="ask card">
    <div class="ask__head">
      <p class="ask__title">草稿已生成，再补两句更准</p>
      <button class="ask__x" type="button" aria-label="关闭追问" @click="emit('close')">×</button>
    </div>
    <p class="ask__hint">{{ hint }}</p>
    <input
      v-model="text"
      class="ask__input"
      type="text"
      :placeholder="placeholder"
      maxlength="60"
      @keyup.enter="submit"
    />
    <button class="ask__go" type="button" :disabled="loading || !text.trim()" @click="submit">
      {{ loading ? '更新中…' : '更新草稿' }}
    </button>
  </section>
</template>

<style scoped>
.ask {
  margin-top: var(--space-12);
  padding: var(--space-14);
}

.ask__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-8);
}

.ask__title {
  margin: 0;
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-1);
}

.ask__x {
  flex: none;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--color-text-3);
  font-size: var(--font-size-lg);
  line-height: 1;
  cursor: pointer;
}

.ask__x:hover {
  background: var(--color-surface-subtle);
}

.ask__hint {
  margin: var(--space-4) 0 var(--space-10);
  font-size: var(--font-size-xs);
  color: var(--color-text-3);
}

.ask__input {
  width: 100%;
  height: 40px;
  padding: 0 var(--space-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-size: var(--font-size-sm);
  outline: none;
}

.ask__input:focus {
  border-color: var(--color-primary);
}

.ask__go {
  width: 100%;
  height: 40px;
  margin-top: var(--space-10);
  border: 0;
  border-radius: var(--radius-md);
  background: var(--color-primary);
  color: var(--color-on-primary);
  font-size: var(--font-size-sm);
  cursor: pointer;
}

.ask__go:disabled {
  background: var(--color-surface-subtle);
  color: var(--color-text-3);
  cursor: not-allowed;
}
</style>
