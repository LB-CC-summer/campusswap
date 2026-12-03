<script setup lang="ts">
import { onMounted, ref } from 'vue'
import StateBlock from '@/components/StateBlock.vue'
import { getConversations } from '@/api'
import type { Conversation } from '@/types/api'

const state = ref<'loading' | 'ready' | 'error'>('loading')
const items = ref<Conversation[]>([])
const errMsg = ref('')

async function load() {
  state.value = 'loading'
  try {
    const res = await getConversations()
    items.value = res.items
    state.value = 'ready'
  } catch (e) {
    errMsg.value = e instanceof Error ? e.message : '请求失败'
    state.value = 'error'
  }
}

onMounted(load)

function timeText(iso: string) {
  const d = new Date(iso)
  const now = new Date()
  const sameDay = d.toDateString() === now.toDateString()
  return sameDay ? d.toTimeString().slice(0, 5) : `${d.getMonth() + 1}/${d.getDate()}`
}
</script>

<template>
  <div class="page">
    <h1 class="title">消息</h1>

    <StateBlock v-if="state === 'loading'" state="loading" :rows="3" />

    <StateBlock v-else-if="state === 'error'" state="error" :desc="errMsg" @retry="load" />

    <StateBlock
      v-else-if="!items.length"
      state="empty"
      title="还没有会话"
      desc="去集市找一件闲置，点「咨询卖家」就会在这里出现。"
    >
      <template #actions>
        <router-link class="btn btn--primary" :to="{ name: 'market' }">去集市看看</router-link>
      </template>
    </StateBlock>

    <ul v-else class="list">
      <li v-for="c in items" :key="c.id">
        <router-link class="row card" :to="{ name: 'chat', params: { conversationId: c.id } }">
          <img class="row__thumb" :src="c.product.coverUrl ?? ''" :alt="c.product.title" />
          <div class="row__main">
            <p class="row__head">
              <span class="row__name">{{ c.peer.nickname }}</span>
              <span v-if="c.peer.verified" class="tag tag--sale">已认证</span>
              <span class="row__time">{{ c.lastMessage ? timeText(c.lastMessage.createdAt) : '' }}</span>
            </p>
            <p class="row__last">{{ c.lastMessage?.content ?? '还没有消息' }}</p>
          </div>
          <span v-if="c.unreadCount" class="row__badge">{{ c.unreadCount }}</span>
        </router-link>
      </li>
    </ul>

    <aside class="notice card">
      <p class="notice__title">所有进度，都在站内同步</p>
      <p class="notice__desc">申请、接受和双方确认后，可前往交易中心查看。</p>
      <router-link class="btn btn--ghost btn--sm" :to="{ name: 'trades' }">查看交易中心</router-link>
    </aside>
  </div>
</template>

<style scoped>
.title {
  margin: 4px 0 14px;
  font-size: 17px;
  font-weight: 500;
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
}

.row__thumb {
  width: 48px;
  height: 48px;
  border-radius: var(--radius-sm);
  object-fit: cover;
  flex: none;
}

.row__main {
  flex: 1;
  min-width: 0;
}

.row__head {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
}

.row__name {
  font-weight: 500;
}

.row__time {
  margin-left: auto;
  font-size: 11px;
  color: var(--color-text-3);
}

.row__last {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--color-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row__badge {
  flex: none;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 9px;
  background: var(--color-danger);
  color: #fff;
  font-size: 11px;
  display: grid;
  place-items: center;
}

.notice {
  margin-top: 16px;
  padding: 12px 14px;
}

.notice__title {
  margin: 0;
  font-size: 13px;
  font-weight: 500;
}

.notice__desc {
  margin: 2px 0 10px;
  font-size: 12px;
  color: var(--color-text-3);
}
</style>
