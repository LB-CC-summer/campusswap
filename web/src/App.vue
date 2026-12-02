<script setup lang="ts">
import { onMounted } from 'vue'
import { useCampusStore } from '@/stores/campus'

const campus = useCampusStore()

/**
 * 校区字典只需拉一次，全站复用（AC-17 的基础）。
 * 登录态恢复统一走 main.ts 的 userStore.restore()——它只在本地有 token 时才请求
 * /users/me。这里再无条件请求一次会把游客判成已登录（Mock 返回演示用户），
 * 真实后端下则让游客吃 401 被弹到登录页。
 */
onMounted(() => {
  campus.ensureLoaded()
})
</script>

<template>
  <router-view />
</template>
