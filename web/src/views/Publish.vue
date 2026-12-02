<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createProduct, getCampuses, getCategories } from '@/api'
import { useUserStore } from '@/stores/user'
import type { Campus, Category } from '@/types/api'

/**
 * F06 发布闲置
 * -----------------------------------------------------------------------------
 * 本期口径（Alpha 冲刺清单 3.4-7）：
 * - 类目联动、必填校验必须做；**图片上传有余量再做**，本期先不做。
 * - AI 只产草稿、不直接上架（智能发布是 beta 阶段）。
 * - 跨市校区（isCrossCity）必须支持邮寄，否则冻结点会白跑一趟。
 */
const router = useRouter()
const user = useUserStore()

const campuses = ref<Campus[]>([])
const categories = ref<Category[]>([])
const submitting = ref(false)
const errors = reactive<Record<string, string>>({})

const form = reactive({
  title: '',
  price: '',
  categoryId: null as number | null,
  campusId: null as number | null,
  description: '',
  supportMail: false,
})

const currentCampus = computed(() => campuses.value.find((c) => c.id === form.campusId) ?? null)
/** 跨市校区：只能邮寄，界面直接锁死开关并说明原因（AC-18） */
const mailLocked = computed(() => currentCampus.value?.isCrossCity === true)

/**
 * 切到跨市校区要**真的把开关勾上**，不能只在提交时强制为 true——
 * 否则界面上是「未勾选且灰掉」，说明文字却写「已自动勾选」，自相矛盾。
 */
watch(mailLocked, (locked) => {
  if (locked) form.supportMail = true
})

onMounted(async () => {
  if (!user.isLoggedIn) {
    router.replace({ name: 'login', query: { redirect: '/publish' } })
    return
  }
  try {
    const [cs, cats] = await Promise.all([getCampuses(), getCategories()])
    campuses.value = cs
    categories.value = cats
    form.campusId = cs[0]?.id ?? null
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '基础数据加载失败，请重试')
  }
})

function validate(): boolean {
  Object.keys(errors).forEach((k) => delete errors[k])

  const title = form.title.trim()
  if (!title) errors.title = '请填写商品标题'
  else if (title.length < 4) errors.title = '标题至少 4 个字，写清品牌型号更容易成交'
  else if (title.length > 40) errors.title = '标题不要超过 40 个字'

  const price = Number(form.price)
  if (form.price === '') errors.price = '请填写价格'
  else if (Number.isNaN(price) || price <= 0) errors.price = '价格需为大于 0 的数字'
  else if (price > 100000) errors.price = '价格上限 100000 元'

  if (!form.categoryId) errors.categoryId = '请选择分类'
  if (!form.campusId) errors.campusId = '请选择校区'

  return Object.keys(errors).length === 0
}

async function submit() {
  if (submitting.value) return
  if (!validate()) {
    ElMessage.warning('还有必填项没填完')
    return
  }

  submitting.value = true
  try {
    const created = await createProduct({
      title: form.title.trim(),
      price: Number(form.price),
      categoryId: form.categoryId ?? undefined,
      campusId: form.campusId ?? undefined,
      description: form.description.trim() || null,
      supportMail: mailLocked.value ? true : form.supportMail,
    })
    ElMessage.success('发布成功')
    router.replace({ name: 'product-detail', params: { id: created.id } })
  } catch (e) {
    // 接口失败不白屏：把后端 message 原样提示出来
    ElMessage.error(e instanceof Error ? e.message : '发布失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="page">
    <h1 class="page__title">发布闲置</h1>
    <p class="page__tip">卖同校同学，成交更快。标清校区与履约方式，能少一半来回问。</p>

    <form class="form" novalidate @submit.prevent="submit">
      <label class="field">
        <span class="field__label">标题<em>*</em></span>
        <input v-model="form.title" class="field__input" type="text" placeholder="例如：AOC 24 英寸显示器，带底座" />
        <span v-if="errors.title" class="field__err">{{ errors.title }}</span>
      </label>

      <label class="field">
        <span class="field__label">价格（元）<em>*</em></span>
        <input v-model="form.price" class="field__input" type="number" inputmode="decimal" placeholder="0.00" />
        <span v-if="errors.price" class="field__err">{{ errors.price }}</span>
      </label>

      <label class="field">
        <span class="field__label">分类<em>*</em></span>
        <select v-model="form.categoryId" class="field__input">
          <option :value="null" disabled>请选择分类</option>
          <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
        <span v-if="errors.categoryId" class="field__err">{{ errors.categoryId }}</span>
      </label>

      <label class="field">
        <span class="field__label">校区<em>*</em></span>
        <select v-model="form.campusId" class="field__input">
          <option :value="null" disabled>请选择校区</option>
          <option v-for="c in campuses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
        <span v-if="errors.campusId" class="field__err">{{ errors.campusId }}</span>
      </label>

      <div class="field">
        <span class="field__label">履约方式</span>
        <label class="check">
          <input v-model="form.supportMail" type="checkbox" :disabled="mailLocked" />
          <span>支持邮寄（加价或运费另议）</span>
        </label>
        <p v-if="mailLocked" class="field__hint">
          {{ currentCampus?.name }}属跨市校区，只能邮寄，已自动勾选。
        </p>
        <p v-else class="field__hint">不勾选即仅面交，建议约在公共区域当面验货。</p>
      </div>

      <label class="field">
        <span class="field__label">描述</span>
        <textarea
          v-model="form.description"
          class="field__input field__input--area"
          rows="4"
          placeholder="成色、入手时间、有无配件、为什么出"
        />
        <p class="field__hint">图片上传在 beta 阶段开放；本期把成色、配件写清楚，同样能成交。</p>
      </label>

      <button class="btn btn--primary btn--block" type="submit" :disabled="submitting">
        {{ submitting ? '发布中…' : '发布' }}
      </button>
      <p class="form__note">发布后商品进入在售状态，可随时在详情页看到。</p>
    </form>
  </div>
</template>

<style scoped>
.page__title {
  margin: 0 0 var(--space-4);
  font-size: var(--font-size-3xl);
  font-weight: var(--font-weight-bold);
  line-height: var(--leading-tight);
}

.page__tip {
  margin: 0 0 var(--space-20);
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.form {
  display: flex;
  flex-direction: column;
  gap: var(--space-16);
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}

.field__label {
  font-size: var(--font-size-md);
  color: var(--color-text-2);
}

.field__label em {
  font-style: normal;
  color: var(--color-danger);
  margin-left: 2px;
}

.field__input {
  width: 100%;
  height: 44px;
  padding: 0 var(--space-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-size: var(--font-size-base);
  outline: none;
}

.field__input:focus {
  border-color: var(--color-primary);
}

.field__input--area {
  height: auto;
  padding: var(--space-10) var(--space-12);
  line-height: var(--leading-normal);
  resize: vertical;
}

.field__err {
  font-size: var(--font-size-sm);
  color: var(--color-danger);
}

.field__hint {
  margin: 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}

.check {
  display: flex;
  align-items: center;
  gap: var(--space-8);
  font-size: var(--font-size-base);
  color: var(--color-text-1);
}

.form__note {
  margin: 0;
  text-align: center;
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}
</style>
