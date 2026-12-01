import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { Campus, Category } from '@/types/api'
import { getCampuses, getCategories } from '@/api'

/**
 * 校区与分类字典。
 * AC-17：后台新增校区后，筛选器与发布表单会自动出现新选项，
 * 因为选项来自后端数据，本文件不含任何硬编码校区名。
 */
export const useCampusStore = defineStore('campus', () => {
  const campuses = ref<Campus[]>([])
  const categories = ref<Category[]>([])
  const loaded = ref(false)
  const loading = ref(false)

  const options = computed(() =>
    campuses.value.map((c) => ({
      label: c.name,
      value: c.id,
      shortName: c.shortName,
      isCrossCity: c.isCrossCity,
    })),
  )

  const crossCityIds = computed(() => campuses.value.filter((c) => c.isCrossCity).map((c) => c.id))

  const nameOf = (id: number | null | undefined) =>
    campuses.value.find((c) => c.id === id)?.name ?? ''

  /** 只在首次进入时拉取，后续页面复用缓存 */
  async function ensureLoaded() {
    if (loaded.value || loading.value) return
    loading.value = true
    try {
      const [cs, cats] = await Promise.all([getCampuses(), getCategories()])
      campuses.value = cs
      categories.value = cats
      loaded.value = true
    } finally {
      loading.value = false
    }
  }

  return { campuses, categories, loaded, loading, options, crossCityIds, nameOf, ensureLoaded }
})
