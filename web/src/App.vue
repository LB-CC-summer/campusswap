<script setup lang="ts">
import { onMounted } from 'vue'
import { useCampusStore } from '@/stores/campus'
import { useUserStore } from '@/stores/user'

const campus = useCampusStore()
const user = useUserStore()

// 校区字典只需拉一次，全站复用（AC-17 的基础）
onMounted(() => {
  campus.ensureLoaded()
  user.fetchMe().catch(() => undefined)
})
</script>

<template>
  <router-view />
</template>
