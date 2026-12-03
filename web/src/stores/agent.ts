import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { AgentCard, AgentCondition } from '@/types/api'

/**
 * 找物会话状态。
 * AC-04 的关键：conditions 是「唯一真相」，来自后端返回，
 * 用户改条件 = 发一条新消息，绝不在前端自行过滤。
 */
export const useAgentStore = defineStore('agent', () => {
  const sessionId = ref<string | null>(null)
  const conditions = ref<AgentCondition[]>([])
  const cards = ref<AgentCard[]>([])
  const explanation = ref('')
  const missingFields = ref<string[]>([])
  const degraded = ref(false)

  function applyReply(payload: {
    sessionId: string
    conditions: AgentCondition[]
    cards: AgentCard[]
    reply: string
    missingFields: string[]
    degraded: boolean
  }) {
    sessionId.value = payload.sessionId
    conditions.value = payload.conditions
    cards.value = payload.cards
    explanation.value = payload.reply
    missingFields.value = payload.missingFields
    degraded.value = payload.degraded
  }

  function reset() {
    sessionId.value = null
    conditions.value = []
    cards.value = []
    explanation.value = ''
    missingFields.value = []
    degraded.value = false
  }

  return { sessionId, conditions, cards, explanation, missingFields, degraded, applyReply, reset }
})
