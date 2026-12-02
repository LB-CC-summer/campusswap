<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

/**
 * 占位页：路由表里已定义、但界面留到后续迭代实现的页面。
 * 明确写出「对应验收条款」，避免验收时出现"这一页算不算做完"的争议。
 */
const route = useRoute()
const title = computed(() => String(route.meta.title ?? '页面'))
const accepts = computed(() => String(route.meta.accepts ?? ''))
</script>

<template>
  <div class="page">
    <div class="ph card">
      <p class="ph__badge">界面待实现</p>
      <h1 class="ph__title">{{ title }}</h1>
      <p class="ph__desc">
        这一页的路由、权限与接口契约已确定，界面正在按原型实现，将在对应迭代中补齐。
      </p>
      <p v-if="accepts" class="ph__accepts">
        对应验收条款：<strong>{{ accepts }}</strong>
      </p>
      <div class="ph__actions">
        <router-link class="btn btn--primary" :to="{ name: 'market' }">返回集市</router-link>
        <router-link class="btn btn--ghost" :to="{ name: 'agent' }">试试智能找物</router-link>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ph {
  max-width: 480px;
  margin: 48px auto;
  padding: 28px 24px;
  text-align: center;
}

.ph__badge {
  display: inline-block;
  margin: 0 0 10px;
  padding: 2px 10px;
  border-radius: 10px;
  background: var(--color-surface-subtle);
  color: var(--color-text-3);
  font-size: 11px;
}

.ph__title {
  margin: 0 0 8px;
  font-size: 19px;
  font-weight: 500;
}

.ph__desc {
  margin: 0 0 10px;
  font-size: 13px;
  color: var(--color-text-2);
  line-height: 1.7;
}

.ph__accepts {
  margin: 0 0 18px;
  font-size: 12px;
  color: var(--color-primary);
}

.ph__actions {
  display: flex;
  gap: 8px;
  justify-content: center;
}
</style>
