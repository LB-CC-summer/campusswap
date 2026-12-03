<script setup lang="ts">
/**
 * P1 智能找物（先 SQL 版）：一句话描述需求 → 后端解析条件 → 返回真实在售商品
 *
 * 几条不能破的规矩：
 * - 条件以**后端返回**为准（AC-04 多轮继承）：改条件 = 再发一句话，前端不在本地过滤结果
 * - 没有结果就是没有结果，绝不拿别的商品凑数（AC-05）
 * - 降级分两种，界面必须不同（AC-13）：
 *     · 后端 200 + degraded=true → 理解不全但仍有结果，顶部一条提示，不遮挡卡片
 *     · 接口不可用 → 整块换成降级态，并给出「普通筛选 / 手动发布」两条替代路径
 */
import { nextTick, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import ConditionTagList from '@/components/ConditionTagList.vue'
import ProductCard, { type CardProduct } from '@/components/ProductCard.vue'
import StateBlock from '@/components/StateBlock.vue'
import { searchByAgent } from '@/api'
import { ApiError } from '@/api/request'
import { useAgentStore } from '@/stores/agent'
import type { AgentCard, AgentCondition } from '@/types/api'

type ViewState = 'idle' | 'loading' | 'ready' | 'empty' | 'error' | 'degrade'

interface Bubble {
  id: number
  role: 'user' | 'assistant'
  text: string
  pending?: boolean
}

const route = useRoute()
const agent = useAgentStore()

const EXAMPLES = [
  '宿舍写代码用的显示器，300 以内',
  // 示例必须点得通：台灯在东风路，写成「大学城」会立刻得到空结果
  '东风路的台灯，50 块以内',
  '想买辆自行车，预算 500',
]

const state = ref<ViewState>('idle')
const bubbles = ref<Bubble[]>([])
const input = ref('')
const sending = ref(false)
const lastQuery = ref('')
const errorMsg = ref('')
const tailRef = ref<HTMLElement | null>(null)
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

async function scrollToTail() {
  await nextTick()
  tailRef.value?.scrollIntoView({ behavior: 'smooth', block: 'end' })
}

async function send(text?: string) {
  const content = (text ?? input.value).trim()
  if (!content || sending.value) return

  lastQuery.value = content
  bubbles.value.push({ id: seq++, role: 'user', text: content })
  if (!text) input.value = ''
  sending.value = true
  state.value = 'loading'

  // 用 reactive 而不是普通对象：直接改普通对象不会触发更新
  const placeholder = reactive<Bubble>({ id: seq++, role: 'assistant', text: '正在从在售商品里筛…', pending: true })
  bubbles.value.push(placeholder)
  void scrollToTail()

  try {
    // 首次不传 sessionId，续聊回传上一次的（AC-04 多轮条件继承）
    const reply = await searchByAgent(content, agent.sessionId ?? undefined)
    placeholder.pending = false
    placeholder.text = reply.reply
    agent.applyReply(reply)
    state.value = reply.cards.length ? 'ready' : 'empty'
  } catch (e) {
    // 失败不在气泡里重复报错：删掉占位气泡，统一由下方状态块说明并给出口
    bubbles.value = bubbles.value.filter((b) => b.id !== placeholder.id)
    /*
     * 找物页对「服务端不可用」的口径比别的页宽：
     * 代理层连不上后端时返回的是 500，而不是 503，按 503 判会漏掉，
     * 结果只剩一个「重试」，用户不知道还能用普通筛选。
     * 404 同样走降级：AI 接口还没上线时 FastAPI 回的是裸 404，
     * 这属于「能力暂时没有」，不是「你请求写错了」。
     */
    if (e instanceof ApiError && (e.isAgentUnavailable || e.code >= 500 || e.code === 404)) {
      state.value = 'degrade'
    } else {
      errorMsg.value = e instanceof Error ? e.message : '请求失败'
      state.value = 'error'
    }
  } finally {
    sending.value = false
    void scrollToTail()
  }
}

function retry() {
  if (lastQuery.value) void send(lastQuery.value)
}

/** 删掉一条条件 = 让后端重新检索，绝不在前端自行过滤结果 */
function removeCondition(key: AgentCondition['key']) {
  const target = agent.conditions.find((c) => c.key === key)
  if (target) void send(`不要${target.label}这个条件了`)
}

/** 从集市空态跳过来时带上一句话，省得用户重说一遍 */
const preset = typeof route.query.q === 'string' ? route.query.q.trim() : ''
if (preset) void send(preset)
</script>

<template>
  <div class="page agent">
    <!-- 首次进入：说明能做什么 + 三个可直接点的例子 -->
    <section v-if="state === 'idle'" class="intro card">
      <h2 class="intro__title">说说你想找什么</h2>
      <p class="intro__desc">从真实在售商品里筛。条件不够就说不合适，不会拿别的凑数。</p>
      <div class="intro__examples">
        <button v-for="e in EXAMPLES" :key="e" class="example" type="button" @click="send(e)">
          {{ e }}
        </button>
      </div>
    </section>

    <!-- 已识别条件：点 × 等于再发一句话，不是前端过滤 -->
    <section v-if="agent.conditions.length" class="conds card">
      <ConditionTagList :conditions="agent.conditions" @remove="removeCondition" />
    </section>

    <!-- 关键词降级：仍有结果，只在顶部提示一句，不挡内容 -->
    <p v-if="agent.degraded && (state === 'ready' || state === 'empty')" class="notice">
      没完全听懂你的需求，下面是按关键词搜的
    </p>

    <!-- 对话 -->
    <section v-if="bubbles.length" class="bubbles" aria-label="找物对话">
      <div v-for="b in bubbles" :key="b.id" class="bubble" :class="`bubble--${b.role}`">
        <p class="bubble__text" :class="{ 'is-pending': b.pending }">{{ b.text }}</p>
      </div>
      <div ref="tailRef" class="bubbles__tail" />
    </section>

    <!-- 结果 -->
    <StateBlock v-if="state === 'loading'" state="loading" :rows="3" />

    <div v-else-if="state === 'ready'" class="cards">
      <ProductCard
        v-for="c in agent.cards"
        :key="c.productId"
        :product="toCard(c)"
        mode="agent"
        :matched-tags="c.matchedTags"
        :missing-fields="c.missingFields"
        actions="view"
      />
    </div>

    <!-- 能力降级：不是没找到，是「用不了」，必须给替代路径（AC-13） -->
    <StateBlock
      v-else-if="state === 'degrade'"
      state="degrade"
      title="智能助手暂时联系不上"
      desc="这不是没找到商品，是这次没连上。你刚才说的条件还在，重试或者用普通筛选都行。"
    >
      <template #actions>
        <button class="btn btn--primary" type="button" @click="retry">重试</button>
        <router-link class="btn btn--ghost" :to="{ name: 'market' }">用普通筛选</router-link>
      </template>
    </StateBlock>

    <StateBlock
      v-else-if="state === 'empty'"
      state="empty"
      title="没有同时满足条件的商品"
      desc="不会用别的商品凑数。可以放宽一个条件，或者去集市手动筛。"
    >
      <template #actions>
        <button class="btn btn--ghost" type="button" @click="send('不限校区，其他不变')">放宽校区</button>
        <button class="btn btn--ghost" type="button" @click="send('预算可以再高一点')">放宽预算</button>
        <router-link class="btn btn--primary" :to="{ name: 'market' }">去集市筛</router-link>
      </template>
    </StateBlock>

    <StateBlock
      v-else-if="state === 'error'"
      state="error"
      title="没连上服务器"
      :desc="errorMsg || '再试一次，刚才说过的条件不会丢。'"
      @retry="retry"
    />

    <!-- 输入区：吸在 tabbar 上方，宽度与外壳一致 -->
    <form class="composer" @submit.prevent="send()">
      <input
        v-model="input"
        class="composer__input"
        type="text"
        enterkeyhint="send"
        placeholder="例如：300 以内，大学城的显示器"
        :disabled="sending"
      />
      <button class="btn btn--primary composer__send" type="submit" :disabled="sending || !input.trim()">
        {{ sending ? '找…' : '发送' }}
      </button>
    </form>
  </div>
</template>

<style scoped>
.agent {
  /* 给吸底输入区留位置，避免最后一张卡片被盖住 */
  padding-bottom: 82px;
  display: flex;
  flex-direction: column;
  gap: var(--space-12);
}

.intro {
  padding: var(--space-16);
}

.intro__title {
  margin: 0;
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-1);
}

.intro__desc {
  margin: var(--space-6) 0 var(--space-12);
  font-size: var(--font-size-sm);
  line-height: 1.6;
  color: var(--color-text-3);
}

.intro__examples {
  display: flex;
  flex-direction: column;
  gap: var(--space-8);
}

.example {
  padding: 10px var(--space-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface-subtle);
  color: var(--color-text-1);
  font-size: var(--font-size-md);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
}

.example:active {
  background: var(--color-primary-weak);
  border-color: var(--color-primary);
}

.conds {
  padding: var(--space-12) var(--space-14);
}

.notice {
  margin: 0;
  padding: var(--space-8) var(--space-12);
  border-radius: var(--radius-sm);
  background: var(--color-warning-bg);
  color: var(--color-warning-fg);
  font-size: var(--font-size-sm);
  line-height: 1.5;
}

/* 对话：用户右、助手左，跟常见 IM 一致 */
.bubbles {
  display: flex;
  flex-direction: column;
  gap: var(--space-10);
}

.bubble {
  display: flex;
  flex-direction: column;
  max-width: 88%;
}

.bubble--user {
  align-self: flex-end;
  align-items: flex-end;
}

.bubble__text {
  margin: 0;
  padding: 10px var(--space-12);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  border: 1px solid var(--color-border-subtle);
  font-size: var(--font-size-md);
  line-height: 1.6;
  color: var(--color-text-1);
  word-break: break-word;
}

.bubble--user .bubble__text {
  background: var(--color-primary);
  border-color: transparent;
  color: var(--color-on-primary);
}

.bubble__text.is-pending {
  color: var(--color-text-3);
}

.bubbles__tail {
  scroll-margin-bottom: 90px;
}

/* 与集市的卡片网格保持一致：窄屏两列 */
.cards {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-12);
}

.composer {
  position: fixed;
  bottom: calc(var(--tabbar-h) + env(safe-area-inset-bottom));
  left: 50%;
  transform: translateX(-50%);
  width: min(100%, var(--layout-max-width));
  display: flex;
  gap: var(--space-8);
  padding: var(--space-10) var(--space-16);
  background: var(--color-surface);
  border-top: 1px solid var(--color-border);
}

.composer__input {
  flex: 1;
  min-width: 0;
  height: 38px;
  padding: 0 var(--space-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface-subtle);
  font-size: var(--font-size-md);
  font-family: inherit;
  color: var(--color-text-1);
}

.composer__input:focus {
  outline: none;
  border-color: var(--color-primary);
  background: var(--color-surface);
}

.composer__send {
  flex: none;
  padding: 0 var(--space-16);
}
</style>
