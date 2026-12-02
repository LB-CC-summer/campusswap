<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import ConditionTagList from '@/components/ConditionTagList.vue'
import ProductCard, { type CardProduct } from '@/components/ProductCard.vue'
import StateBlock from '@/components/StateBlock.vue'
import { searchByAgent } from '@/api'
import { ApiError } from '@/api/request'
import { useAgentStore } from '@/stores/agent'
import { useCompareStore } from '@/stores/compare'
import type { AgentCard, AgentCondition } from '@/types/api'

const router = useRouter()
const agent = useAgentStore()
const compare = useCompareStore()

interface Bubble {
  id: number
  role: 'user' | 'assistant'
  text: string
  pending?: boolean
  failed?: boolean
}

const bubbles = ref<Bubble[]>([
  {
    id: 0,
    role: 'assistant',
    text: '试着告诉我用途、预算和校区。例如：宿舍写代码用的显示器，300 以内，只要大学城校区。',
  },
])
const input = ref('')
const sending = ref(false)
const degraded = ref(false)
let seq = 1

/** 找物卡片是扁平结构，转成 ProductCard 需要的形状 */
function toCard(c: AgentCard): CardProduct {
  return {
    id: c.productId,
    title: c.title,
    price: c.price,
    coverUrl: c.coverUrl,
    status: c.status,
    campusShortName: c.campusShortName,
    supportMail: c.supportMail,
  }
}

async function send(text?: string) {
  const content = (text ?? input.value).trim()
  if (!content || sending.value || degraded.value) return

  const userBubble: Bubble = { id: seq++, role: 'user', text: content }
  bubbles.value.push(userBubble)
  input.value = ''
  sending.value = true

  const placeholder: Bubble = { id: seq++, role: 'assistant', text: '正在检索真实在售商品…', pending: true }
  bubbles.value.push(placeholder)

  try {
    // 首次不传 sessionId，续聊回传上一次的（AC-04 多轮条件继承）
    const reply = await searchByAgent(content, agent.sessionId ?? undefined)
    placeholder.pending = false
    placeholder.text = reply.reply
    // 条件、卡片、缺失信息全部来自后端结构，前端不做任何推测
    agent.applyReply(reply)
    // 注意：degraded=true 是「降级成功」——仍然有结果，只是条件变少，不该切降级横幅
    if (reply.degraded) {
      placeholder.text = `${reply.reply}（AI 理解失败，已为你按关键词搜索）`
    }
  } catch (e) {
    placeholder.pending = false
    if (e instanceof ApiError && e.isAgentUnavailable) {
      // 降级：不是"没结果"，而是"能力不可用"，界面表现必须不同
      bubbles.value = bubbles.value.filter((b) => b !== placeholder)
      degraded.value = true
    } else {
      placeholder.failed = true
      placeholder.text = e instanceof Error ? e.message : '请求失败'
    }
  } finally {
    sending.value = false
  }
}

/** 删除一条条件 = 让后端重新检索，绝不在前端自行过滤结果 */
function removeCondition(key: AgentCondition['key']) {
  const target = agent.conditions.find((c) => c.key === key)
  if (target) void send(`不要${target.label}这个条件了`)
}

function toggleCompare(id: number) {
  compare.toggle(id)
}
</script>

<template>
  <div class="page agent">
    <!-- 降级横幅：与空结果明确区分（AC-13） -->
    <StateBlock
      v-if="degraded"
      state="degrade"
      title="智能助手暂时不可用"
      desc="已为你切换到条件筛选，刚才说过的条件会带过去；手动发布也不受影响。"
    >
      <template #actions>
        <button class="btn btn--primary" type="button" @click="degraded = false">重试</button>
        <router-link class="btn btn--ghost" :to="{ name: 'market' }">用普通搜索</router-link>
        <router-link class="btn btn--ghost" :to="{ name: 'publish' }">手动发布</router-link>
      </template>
    </StateBlock>

    <div class="agent__body">
      <!-- 左：对话 -->
      <section class="chat card" aria-label="找物对话">
        <header class="chat__head">
          <h2>说说你想找什么</h2>
          <p class="muted">从真实在售商品里筛选，不擅自放宽条件。</p>
        </header>

        <div class="chat__list">
          <div v-for="b in bubbles" :key="b.id" class="bubble" :class="`bubble--${b.role}`">
            <span class="bubble__who">{{ b.role === 'user' ? '你' : '找物助手' }}</span>
            <p class="bubble__text" :class="{ 'is-pending': b.pending, 'is-failed': b.failed }">{{ b.text }}</p>
            <button v-if="b.failed" class="bubble__retry" type="button" @click="send(bubbles[bubbles.indexOf(b) - 1]?.text)">
              重试
            </button>
          </div>
        </div>

        <footer class="chat__foot">
          <input
            v-model="input"
            class="chat__input"
            type="text"
            placeholder="例如：300 以内，大学城校区的显示器"
            :disabled="sending || degraded"
            @keyup.enter="send()"
          />
          <button class="btn btn--primary" type="button" :disabled="sending || degraded || !input.trim()" @click="send()">
            发送
          </button>
        </footer>
      </section>

      <!-- 右：条件 + 结果 -->
      <section class="result" aria-label="检索结果">
        <div class="result__conditions card">
          <ConditionTagList :conditions="agent.conditions" @remove="removeCondition" />
        </div>

        <p v-if="agent.explanation" class="result__explain">{{ agent.explanation }}</p>

        <div v-if="agent.cards.length" class="result__grid">
          <ProductCard
            v-for="c in agent.cards"
            :key="c.productId"
            :product="toCard(c)"
            mode="agent"
            :matched-tags="c.matchedTags"
            :missing-fields="c.missingFields"
            :selected="compare.has(c.productId)"
            @toggle-compare="toggleCompare"
          />
        </div>

        <!-- 空结果：不出现任何替代商品，也不自动放宽硬条件（AC-05） -->
        <StateBlock
          v-else-if="!degraded"
          state="empty"
          title="没有找到符合条件的商品"
          desc="不会用别的商品凑数。你可以调整条件，或者把需求存成求购。"
        >
          <template #actions>
            <button class="btn btn--ghost" type="button" @click="send('改成不限校区')">改为不限校区</button>
            <button class="btn btn--ghost" type="button" @click="send('预算可以再高一点')">放宽预算</button>
            <router-link class="btn btn--primary" :to="{ name: 'market' }">保存求购</router-link>
          </template>
        </StateBlock>

        <div v-if="compare.count" class="result__compare">
          <span>已选 {{ compare.count }} 件</span>
          <button class="btn btn--primary" type="button" :disabled="!compare.canCompare" @click="router.push({ name: 'compare' })">
            去对比
          </button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.agent__body {
  display: grid;
  grid-template-columns: minmax(320px, 5fr) 7fr;
  gap: 16px;
  align-items: start;
}

.chat {
  display: flex;
  flex-direction: column;
  height: calc(100vh - var(--header-h) - 48px);
  position: sticky;
  top: calc(var(--header-h) + 16px);
}

.chat__head {
  padding: 14px 16px 8px;
  border-bottom: 1px solid var(--color-border);
}

.chat__head h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 500;
}

.chat__head p {
  margin: 2px 0 0;
  font-size: 12px;
}

.chat__list {
  flex: 1;
  overflow-y: auto;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.bubble__who {
  font-size: 11px;
  color: var(--color-text-3);
}

.bubble__text {
  margin: 2px 0 0;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  font-size: 13px;
  line-height: 1.6;
  background: var(--color-surface-subtle);
}

.bubble--user .bubble__text {
  background: var(--color-primary-weak);
  color: var(--color-primary);
}

.bubble__text.is-pending {
  color: var(--color-text-3);
}

.bubble__text.is-failed {
  background: var(--color-warning-bg);
  color: var(--color-danger);
}

.bubble__retry {
  margin-top: 4px;
  border: 0;
  background: none;
  color: var(--color-danger);
  font-size: 12px;
  cursor: pointer;
}

.chat__foot {
  display: flex;
  gap: 8px;
  padding: 10px 12px;
  border-top: 1px solid var(--color-border);
}

.chat__input {
  flex: 1;
  height: 38px;
  padding: 0 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: 13px;
  font-family: inherit;
}

.chat__input:focus {
  outline: none;
  border-color: var(--color-primary);
}

.result {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.result__conditions {
  padding: 12px 14px;
}

.result__explain {
  margin: 0;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
  font-size: 13px;
  color: var(--color-text-2);
}

.result__grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 12px;
}

.result__compare {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  border: 1px solid var(--color-primary-weak);
  background: var(--color-surface);
  font-size: 13px;
}

@media (max-width: 900px) {
  .agent__body {
    grid-template-columns: 1fr;
  }

  .chat {
    position: static;
    height: 60vh;
  }
}
</style>
