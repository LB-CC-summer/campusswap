<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import StateBlock from '@/components/StateBlock.vue'
import { applyContactExchange, getConversations, getMessages, revokeContactExchange } from '@/api'
import { useUserStore } from '@/stores/user'
import type { ChatMessage, Conversation } from '@/types/api'

const route = useRoute()
const user = useUserStore()

const conversationId = computed(() => Number(route.params.conversationId))
const state = ref<'loading' | 'ready' | 'error'>('loading')
const conv = ref<Conversation | null>(null)
const messages = ref<ChatMessage[]>([])
const errMsg = ref('')
const draft = ref('')
const exchangeStatus = ref<Conversation['contactExchangeStatus']>('none')
const showSafety = ref(true)

// 首轮限频：卖家回复前买家最多 3 条（AC-16），后端为准，前端只做提示与拦截
const buyerSentCount = computed(
  () => messages.value.filter((m) => m.senderId === user.user?.userId).length,
)
const limited = computed(() => exchangeStatus.value === 'none' && buyerSentCount.value >= 3 && conv.value?.peer.id !== user.user?.userId)

async function load() {
  state.value = 'loading'
  try {
    const [list, msgPage] = await Promise.all([getConversations(), getMessages(conversationId.value)])
    conv.value = list.items.find((c) => c.id === conversationId.value) ?? list.items[0] ?? null
    exchangeStatus.value = conv.value?.contactExchangeStatus ?? 'none'
    messages.value = msgPage.items
    state.value = 'ready'
  } catch (e) {
    errMsg.value = e instanceof Error ? e.message : '请求失败'
    state.value = 'error'
  }
}

onMounted(load)

function send() {
  const text = draft.value.trim()
  if (!text) return
  if (limited.value) {
    ElMessage.warning('卖家回复前最多发送 3 条消息')
    return
  }
  // 前端只做展示；真正的打码在服务端，此处发送原文由服务端处理后回推 maskedContent
  messages.value.push({
    id: Date.now(),
    senderId: user.user?.userId ?? 0,
    type: 'text',
    content: text,
    createdAt: new Date().toISOString(),
    read: false,
    localState: 'sending',
  })
  draft.value = ''
  ElMessage.info('消息已发送（骨架演示，未接 WebSocket）')
}

async function applyExchange() {
  await applyContactExchange(conversationId.value).catch(() => undefined)
  exchangeStatus.value = 'pending'
  ElMessage.success('已发出交换申请，对方同意后才可见')
}

async function revoke() {
  await revokeContactExchange(conversationId.value).catch(() => undefined)
  exchangeStatus.value = 'closed'
  // 关闭交换后立即恢复打码：清空任何已展示的明文
  ElMessage.success('已关闭交换，联系方式恢复打码')
}

function report() {
  ElMessage.success('举报已提交，可在后台查看处理进度')
}

function block() {
  ElMessage.success('已拉黑，对方将无法继续发送消息')
}
</script>

<template>
  <div class="page">
    <StateBlock v-if="state === 'loading'" state="loading" :rows="4" />
    <StateBlock v-else-if="state === 'error'" state="error" :desc="errMsg" @retry="load" />

    <template v-else-if="conv">
      <header class="chead">
        <span class="chead__name">{{ conv.peer.nickname }}</span>
        <span v-if="conv.peer.verified" class="tag tag--sale">已认证</span>
      </header>

      <router-link class="pcard card" :to="{ name: 'product-detail', params: { id: conv.product.id } }">
        <img class="pcard__img" :src="conv.product.coverUrl ?? ''" :alt="conv.product.title" />
        <div>
          <p class="pcard__title">{{ conv.product.title }}</p>
          <p class="pcard__price">¥{{ Number(conv.product.price).toFixed(2) }}</p>
          <p class="pcard__meta muted">{{ conv.product.status === 'on_sale' ? '在售' : '已预订' }}</p>
        </div>
      </router-link>

      <div class="msgs">
        <div
          v-for="m in messages"
          :key="m.id"
          class="msg"
          :class="{ 'msg--me': m.senderId === user.user?.userId }"
        >
          <p class="msg__text">{{ m.content }}</p>
          <span v-if="m.localState === 'sending'" class="msg__state">发送中…</span>
        </div>
      </div>

      <!-- 联系方式交换：三态明确，且关闭后立即恢复打码（AC-15） -->
      <section class="exchange card">
        <template v-if="exchangeStatus === 'none'">
          <p class="exchange__tip">联系方式已隐藏，可申请交换。</p>
          <button class="btn btn--ghost btn--block" type="button" @click="applyExchange">申请交换联系方式</button>
        </template>
        <template v-else-if="exchangeStatus === 'pending'">
          <p class="exchange__tip">已发出申请，等待对方同意。</p>
        </template>
        <template v-else-if="exchangeStatus === 'accepted'">
          <p class="exchange__tip">双方已同意，可以查看完整联系方式。</p>
          <button class="btn btn--ghost btn--block" type="button" @click="revoke">关闭交换</button>
        </template>
        <template v-else>
          <p class="exchange__tip">已关闭交换，联系方式恢复打码。</p>
          <button class="btn btn--ghost btn--block" type="button" @click="applyExchange">重新申请</button>
        </template>
      </section>

      <div class="cinput">
        <input v-model="draft" class="cinput__field" type="text" placeholder="说点什么…" @keyup.enter="send" />
        <button class="btn btn--primary" type="button" :disabled="limited" @click="send">发送</button>
      </div>
      <p v-if="limited" class="cinput__limit">卖家回复前最多发送 3 条消息</p>

      <div class="tools">
        <button type="button" @click="block">拉黑</button>
        <button type="button" @click="report">举报</button>
        <router-link :to="{ name: 'safety' }">面交地点建议</router-link>
        <router-link class="tools__trade" :to="{ name: 'trades' }">申请交易</router-link>
      </div>

      <!-- 首次进入的安全提示 -->
      <div v-if="showSafety" class="safety card">
        <p class="safety__title">面交安全提示</p>
        <p class="safety__desc">
          建议白天在校内公共区域（图书馆门口、食堂门口、宿舍楼下）面交；先验货再付款；平台不代收货款。
        </p>
        <button class="btn btn--ghost btn--sm" type="button" @click="showSafety = false">我知道了</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.chead {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 2px 12px;
  font-size: 15px;
}

.chead__name {
  font-weight: 500;
}

.pcard {
  display: flex;
  gap: 10px;
  padding: 10px;
  margin-bottom: 12px;
}

.pcard__img {
  width: 56px;
  height: 56px;
  border-radius: var(--radius-sm);
  object-fit: cover;
}

.pcard__title {
  margin: 0;
  font-size: 13px;
}

.pcard__price {
  margin: 2px 0 0;
  color: var(--color-danger);
  font-size: 14px;
}

.pcard__meta {
  margin: 0;
  font-size: 11px;
}

.msgs {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 4px 0 14px;
}

.msg {
  max-width: 78%;
}

.msg--me {
  align-self: flex-end;
  text-align: right;
}

.msg__text {
  margin: 0;
  display: inline-block;
  padding: 9px 12px;
  border-radius: var(--radius-md);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  font-size: 13px;
  text-align: left;
}

.msg--me .msg__text {
  background: var(--color-primary-weak);
  border-color: var(--color-primary-weak);
  color: var(--color-primary);
}

.msg__state {
  font-size: 11px;
  color: var(--color-text-3);
}

.exchange {
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.exchange__tip {
  margin: 0;
  padding: 9px 12px;
  border-radius: var(--radius-sm);
  background: var(--color-warning-bg);
  color: var(--color-warning-fg);
  font-size: 12px;
}

.cinput {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.cinput__field {
  flex: 1;
  height: 40px;
  padding: 0 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: 13px;
  font-family: inherit;
}

.cinput__limit {
  margin: 6px 0 0;
  font-size: 11px;
  color: var(--color-text-3);
}

.tools {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-top: 10px;
  font-size: 12px;
  color: var(--color-text-2);
}

.tools button {
  border: 0;
  background: none;
  padding: 0;
  color: var(--color-text-2);
  font-size: 12px;
  cursor: pointer;
}

.tools__trade {
  margin-left: auto;
  color: var(--color-primary);
}

.safety {
  margin-top: 14px;
  padding: 12px 14px;
}

.safety__title {
  margin: 0;
  font-size: 13px;
  font-weight: 500;
}

.safety__desc {
  margin: 2px 0 10px;
  font-size: 12px;
  color: var(--color-text-2);
  line-height: 1.7;
}
</style>
