<script setup lang="ts">
/**
 * 追问卡（草稿态）。
 *
 * 按 `asks` 顺序一次问一项（契约 3.5「按 asks 顺序追问」）：父级把这一句按
 * 当前这一项的键写进 attributes，答案累积、每次请求全量带上（走查 R-2/R-3）。
 * 一次一项仍然只用这一个输入框，不做三项各占一行的表格（走查 P1-3）。
 * 关闭走右上角 ×，关掉后父级留一行「补两句更准 ›」能回来。
 * 成色只留一个可编辑入口：草稿已经选了成色，父级把 condition 从 asks 过滤掉。
 */
import { computed, ref } from 'vue'
import { copyAskText } from '@/types/api'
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

/** 当前要答的那一项；父级答完一项会更新 asks，卡片自动切到下一项 */
const current = computed<CopyAsk>(() => props.asks[0] ?? 'usage')
const currentText = computed(() => copyAskText[current.value])

const hint = computed(() =>
  props.asks.length > 1
    ? `还差 ${props.asks.length} 项，先补「${currentText.value.label}」，答完接着下一项`
    : `最后一项：${currentText.value.label}`,
)

const placeholder = computed(() =>
  current.value === 'condition' ? '例如：八成新、几乎全新' : currentText.value.placeholder,
)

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
