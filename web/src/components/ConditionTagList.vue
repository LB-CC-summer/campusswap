<script setup lang="ts">
import type { AgentCondition } from '@/types/api'

/**
 * 已确认条件标签（找物页的核心控件）
 * 删除一条标签 = 改一次条件，由父组件发一条新消息给后端，不在前端过滤。
 */
defineProps<{ conditions: AgentCondition[] }>()
defineEmits<{ (e: 'remove', key: AgentCondition['key']): void }>()
</script>

<template>
  <div class="ctags">
    <span class="ctags__label">当前需求</span>
    <div class="ctags__list">
      <span v-for="c in conditions" :key="c.key" class="ctag">
        {{ c.label }}
        <button class="ctag__x" type="button" :aria-label="`移除条件 ${c.label}`" @click="$emit('remove', c.key)">
          ×
        </button>
      </span>
      <span v-if="!conditions.length" class="muted">还没有识别到条件，说说用途、预算和校区</span>
    </div>
  </div>
</template>

<style scoped>
.ctags {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.ctags__label {
  flex: none;
  font-size: 12px;
  color: var(--color-text-3);
  padding-top: 4px;
}

.ctags__list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 12px;
}

.ctag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 26px;
  padding: 0 8px 0 10px;
  border-radius: 13px;
  background: var(--color-primary-weak);
  color: var(--color-primary);
}

.ctag__x {
  border: 0;
  background: none;
  color: var(--color-primary);
  opacity: 0.6;
  cursor: pointer;
  font-size: 14px;
  line-height: 1;
  padding: 0 2px;
}

.ctag__x:hover {
  opacity: 1;
}
</style>
