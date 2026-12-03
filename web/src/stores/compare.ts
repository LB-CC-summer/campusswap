import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

const STORAGE_KEY = 'cs_compare_ids'
const MAX = 3

/** 对比清单：集市、找物页、详情页三处都能「加入对比」，最多 3 件 */
export const useCompareStore = defineStore('compare', () => {
  const ids = ref<number[]>(read())

  function read(): number[] {
    try {
      const raw = localStorage.getItem(STORAGE_KEY)
      const arr = raw ? (JSON.parse(raw) as number[]) : []
      return Array.isArray(arr) ? arr.slice(0, MAX) : []
    } catch {
      return []
    }
  }

  function persist() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(ids.value))
    } catch {
      /* 隐私模式下忽略 */
    }
  }

  const count = computed(() => ids.value.length)
  const isFull = computed(() => ids.value.length >= MAX)
  const canCompare = computed(() => ids.value.length >= 2)

  function has(id: number) {
    return ids.value.includes(id)
  }

  /** @returns 是否加入成功；已满或已存在时返回 false，由页面给出提示 */
  function toggle(id: number) {
    if (ids.value.includes(id)) {
      ids.value = ids.value.filter((x) => x !== id)
      persist()
      return true
    }
    if (ids.value.length >= MAX) return false
    ids.value = [...ids.value, id]
    persist()
    return true
  }

  function clear() {
    ids.value = []
    persist()
  }

  return { ids, count, isFull, canCompare, has, toggle, clear, MAX }
})
