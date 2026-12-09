<script setup lang="ts">
/**
 * 发布助手：一句话 → 标题与描述（契约 3.5 的前端行为）
 *
 * - 生成结果**只填表单、不自动提交**，用户可以继续改；
 * - `asks` 非空时展开追问卡片，答完带 attributes 重新生成一次，不落库；
 * - 「不用了」直接收起，已生成的内容保留，不追问第二次；
 * - 失败不能挡住发布：生成 400 时把后端 msg 原样贴在输入框下方，其他错误轻提示。
 */
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { generateCopy } from '@/api'
import { ApiError } from '@/api/request'
import { CONDITION_LEVELS, copyAskText } from '@/types/api'
import type { AttributeValue, ConditionLevel, CopyAsk, CopyDraft } from '@/types/api'

const props = defineProps<{
  /** 二级类目 id；未选到细分时为 null，此时不请求 */
  categoryId: number | null
  campusId: number | null
  condition: ConditionLevel | null
}>()

const emit = defineEmits<{
  apply: [draft: CopyDraft]
  /** 追问里选了成色，同步回表单，让建议价也跟着重算 */
  condition: [level: ConditionLevel]
}>()

const text = ref('')
const generating = ref(false)
const errorMsg = ref('')
const asks = ref<CopyAsk[]>([])
const degraded = ref(false)
const answers = reactive<Record<string, string>>({})

function buildAttrs(): Record<string, AttributeValue> {
  const attrs: Record<string, AttributeValue> = {}
  // 追问里刚选的成色优先：父组件的 form.condition 要通过下一轮渲染才更新
  const cond = (answers.condition as ConditionLevel | undefined) || props.condition
  if (cond) attrs.condition = cond
  for (const a of asks.value) {
    if (a === 'condition') continue
    const v = answers[a]?.trim()
    if (v) attrs[a] = v
  }
  return attrs
}

async function generate() {
  if (generating.value) return
  errorMsg.value = ''

  if (!text.value.trim()) {
    errorMsg.value = '先写一句话，说说要卖什么'
    return
  }
  if (!props.categoryId) {
    // 接口要二级类目，传一级是 400；在这里挡住比让用户吃一个后端错误好
    errorMsg.value = '先在下面把分类选到细分，生成会准很多'
    return
  }

  generating.value = true
  try {
    const draft = await generateCopy({
      text: text.value.trim(),
      categoryId: props.categoryId,
      campusId: props.campusId,
      attributes: buildAttrs(),
    })

    emit('apply', draft)
    asks.value = draft.asks ?? []
    degraded.value = draft.degraded

    if (answers.condition) emit('condition', answers.condition as ConditionLevel)

    if (!draft.asks?.length) {
      answers.condition = ''
    }
  } catch (e) {
    if (e instanceof ApiError && e.code === 400) {
      // 「别只写类目，说说具体是什么」——后端判定只做一份，原样展示
      errorMsg.value = e.message
    } else {
      ElMessage.error(e instanceof Error ? e.message : '文案生成失败，可以直接手写')
    }
  } finally {
    generating.value = false
  }
}

function dismissAsks() {
  asks.value = []
  for (const k of Object.keys(answers)) delete answers[k]
}
</script>

<template>
  <section class="ca card">
    <p class="ca__title">一句话生成标题和描述</p>
    <textarea
      v-model="text"
      class="ca__input"
      rows="2"
      maxlength="200"
      placeholder="例如：毕业出台灯 25 块，东风路校区，九成新，仅面交"
    />
    <p v-if="errorMsg" class="ca__err">{{ errorMsg }}</p>

    <div class="ca__actions">
      <button class="ca__go" type="button" :disabled="generating" @click="generate">
        {{ generating ? '生成中…' : asks.length ? '用这些重新生成' : '生成' }}
      </button>
      <span class="ca__hint">生成后可直接修改，不满意就自己写</span>
    </div>

    <p v-if="degraded" class="ca__note">已生成简版，可手动补充。</p>

    <!-- 追问：按后端给的顺序渲染，最多 3 项 -->
    <div v-if="asks.length" class="ca__asks">
      <p class="ca__asks-title">再补两句，文案会更准</p>
      <label v-for="a in asks" :key="a" class="ca__ask">
        <span class="ca__ask-label">{{ copyAskText[a].label }}</span>
        <select v-if="a === 'condition'" v-model="answers[a]" class="ca__ask-input">
          <option value="">请选择</option>
          <option v-for="lv in CONDITION_LEVELS" :key="lv" :value="lv">{{ lv }}</option>
        </select>
        <input
          v-else
          v-model="answers[a]"
          class="ca__ask-input"
          type="text"
          :placeholder="copyAskText[a].placeholder"
        />
      </label>
      <button class="ca__skip" type="button" @click="dismissAsks">不用了</button>
    </div>
  </section>
</template>

<style scoped>
.ca {
  margin-bottom: var(--space-20);
  padding: var(--space-14);
  background: var(--color-bg-page);
}

.ca__title {
  margin: 0 0 var(--space-8);
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.ca__input {
  width: 100%;
  padding: var(--space-10) var(--space-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-size: var(--font-size-base);
  line-height: var(--leading-normal);
  resize: vertical;
  outline: none;
}

.ca__input:focus {
  border-color: var(--color-primary);
}

.ca__err {
  margin: var(--space-6) 0 0;
  font-size: var(--font-size-sm);
  color: var(--color-danger);
}

.ca__actions {
  display: flex;
  align-items: center;
  gap: var(--space-10);
  margin-top: var(--space-10);
}

.ca__go {
  flex: none;
  padding: var(--space-8) var(--space-16);
  border: 0;
  border-radius: var(--radius-md);
  background: var(--color-primary);
  color: var(--color-on-primary);
  font-size: var(--font-size-sm);
  cursor: pointer;
}

.ca__go:disabled {
  opacity: 0.6;
  cursor: progress;
}

.ca__hint {
  font-size: var(--font-size-xs);
  color: var(--color-text-3);
}

.ca__note {
  margin: var(--space-8) 0 0;
  font-size: var(--font-size-xs);
  color: var(--color-text-3);
}

.ca__asks {
  margin-top: var(--space-12);
  padding-top: var(--space-12);
  border-top: 1px dashed var(--color-border);
}

.ca__asks-title {
  margin: 0 0 var(--space-8);
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.ca__ask {
  display: flex;
  align-items: center;
  gap: var(--space-10);
  margin-bottom: var(--space-8);
}

.ca__ask-label {
  flex: none;
  width: 68px;
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}

.ca__ask-input {
  flex: 1;
  min-width: 0;
  height: 38px;
  padding: 0 var(--space-10);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-size: var(--font-size-sm);
  outline: none;
}

.ca__skip {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--color-text-3);
  font-size: var(--font-size-xs);
  text-decoration: underline;
  cursor: pointer;
}
</style>
