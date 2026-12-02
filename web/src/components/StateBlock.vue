<script setup lang="ts">
/**
 * 页面四态统一组件（对应《系统设计说明书》第 8 节）
 * 四种状态必须长得不一样：加载中 / 空结果 / 接口失败 / 能力降级
 */
withDefaults(
  defineProps<{
    state: 'loading' | 'empty' | 'error' | 'degrade'
    title?: string
    desc?: string
    rows?: number
  }>(),
  { rows: 4 },
)

defineEmits<{ (e: 'retry'): void }>()
</script>

<template>
  <!-- 加载中：骨架屏，不用转圈，避免页面跳动 -->
  <div v-if="state === 'loading'" class="skeleton" aria-busy="true" aria-live="polite">
    <div v-for="i in rows" :key="i" class="skeleton__row" />
  </div>

  <!-- 接口失败：说明原因 + 重试 -->
  <div v-else-if="state === 'error'" class="block block--error" role="alert">
    <p class="block__title">{{ title || '加载失败' }}</p>
    <p class="block__desc">{{ desc || '请检查网络后重试，你的筛选条件不会丢失。' }}</p>
    <button class="btn btn--ghost" type="button" @click="$emit('retry')">重试</button>
    <!-- 失败态也可带次级出口（如「修改筛选条件」），由调用方决定给不给 -->
    <div v-if="$slots.actions" class="block__actions">
      <slot name="actions" />
    </div>
  </div>

  <!-- 能力降级：与失败区分开，语气中性，且必须给出替代路径 -->
  <div v-else-if="state === 'degrade'" class="block block--degrade" role="status">
    <p class="block__title">{{ title || '智能助手暂时不可用' }}</p>
    <p class="block__desc">{{ desc || '普通搜索与手动发布仍然可以使用。' }}</p>
    <div class="block__actions">
      <slot name="actions" />
    </div>
  </div>

  <!-- 空结果：必须有下一步动作，不允许只有一句话 -->
  <div v-else class="block block--empty">
    <p class="block__title">{{ title || '这里还没有内容' }}</p>
    <p class="block__desc">{{ desc }}</p>
    <div class="block__actions">
      <slot name="actions" />
    </div>
  </div>
</template>

<style scoped>
.skeleton {
  display: grid;
  gap: 12px;
}

.skeleton__row {
  height: 88px;
  border-radius: var(--radius-md);
  background: linear-gradient(90deg, #eef2f0 25%, #f6f8f7 37%, #eef2f0 63%);
  background-size: 400% 100%;
  animation: shimmer 1.4s ease-in-out infinite;
}

@keyframes shimmer {
  0% {
    background-position: 100% 0;
  }
  100% {
    background-position: 0 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .skeleton__row {
    animation: none;
  }
}

.block {
  padding: 28px 20px;
  border-radius: var(--radius-md);
  text-align: center;
  border: 1px solid var(--color-border);
  background: var(--color-surface);
}

.block__title {
  margin: 0 0 6px;
  font-size: 15px;
  font-weight: 500;
}

.block__desc {
  margin: 0 0 14px;
  font-size: 13px;
  color: var(--color-text-2);
}

.block__actions {
  display: flex;
  gap: 8px;
  justify-content: center;
  flex-wrap: wrap;
}

.block--error {
  border-color: #f3d3d3;
  background: var(--color-warning-bg);
}

.block--degrade {
  border-color: #f5e0bb;
  background: var(--color-warning-bg);
  text-align: left;
}
</style>
