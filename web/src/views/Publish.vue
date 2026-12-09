<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  createProduct,
  getCampuses,
  getCategories,
  UPLOAD_ACCEPT,
  UPLOAD_MAX_BYTES,
  uploadImage,
} from '@/api'
import CopyAssistant from '@/components/CopyAssistant.vue'
import PricingHint from '@/components/PricingHint.vue'
import { useUserStore } from '@/stores/user'
import { CONDITION_LEVELS } from '@/types/api'
import type { Campus, Category, ConditionLevel, CopyDraft } from '@/types/api'

/**
 * F06 发布闲置
 * -----------------------------------------------------------------------------
 * 本期口径：
 * - **图片必填**：后端 `POST /api/products` 上架时校验「至少 1 张图片」，
 *   前端必须同口径挡住，不能等提交后弹一个 400。
 * - AI 只产草稿、不直接上架（智能发布是 beta 阶段）。
 * - 跨市校区（isCrossCity）必须支持邮寄，否则冻结点会白跑一趟。
 */
const router = useRouter()
const user = useUserStore()

const campuses = ref<Campus[]>([])
const categories = ref<Category[]>([])
const submitting = ref(false)
const errors = reactive<Record<string, string>>({})

/** 已上传成功的图片 url（顺序即展示顺序，第一张当封面） */
const images = ref<string[]>([])
const uploading = ref(0)
const fileInput = ref<HTMLInputElement | null>(null)
const MAX_IMAGES = 9

const form = reactive({
  title: '',
  price: '',
  categoryId: null as number | null,
  campusId: null as number | null,
  condition: null as ConditionLevel | null,
  description: '',
  supportMail: false,
})

/**
 * 定价与文案两个接口都要求**二级类目**，传一级直接 400（契约 2.1）。
 * 页面允许「不细分（归入大类）」发布，所以要把「是不是二级」单独算出来，
 * 给两个辅助组件当开关：不是二级就不请求，也不显示半成品。
 */
const subCategoryId = computed(() => {
  const id = form.categoryId
  if (id === null) return null
  const cat = categories.value.find((c) => c.id === id)
  return cat && cat.parentId !== null ? id : null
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

/* ------------------------------- 分类 ------------------------------- */
/**
 * 分类是两级的：一级的 parentId 为 null，二级挂在一级下。
 * 后端 `/categories` 返回的是**全量平铺**，直接塞进一个 select 会出现
 * 「数码」和「电脑外设」并列的层级混排——用户根本分不清自己选的是哪一层。
 *
 * 所以拆成「大类 + 细分」：大类必选；该大类下有二级时才出现细分下拉，
 * 细分默认落到「不细分（归入某大类）」，既不卡着不让发，也不会误提交。
 */
const topCategoryId = ref<number | null>(null)

const topCategories = computed(() => categories.value.filter((c) => c.parentId === null))
const subCategories = computed(() =>
  topCategoryId.value === null
    ? []
    : categories.value.filter((c) => c.parentId === topCategoryId.value),
)
const topCategoryName = computed(
  () => topCategories.value.find((c) => c.id === topCategoryId.value)?.name ?? '',
)

/**
 * 换大类时把 categoryId 归到大类本身。
 * 不清成 null 是刻意的：否则用户换完大类不选细分就提交，校验会拦一道没必要的提示，
 * 而这个商品归到「数码」本身是完全合法的。
 */
watch(topCategoryId, (id) => {
  form.categoryId = id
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

/**
 * 选图上传：前端先按后端的规则挡一遍（格式、5MB、最多 9 张），
 * 都不合格就不发请求——省一次往返，也避免 5 张里错 1 张时整批失败。
 */
function pickImages() {
  fileInput.value?.click()
}

async function onFilesPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const picked = Array.from(input.files ?? [])
  input.value = '' // 清空，允许再次选中同一张

  for (const file of picked) {
    if (images.value.length >= MAX_IMAGES) {
      ElMessage.warning(`最多上传 ${MAX_IMAGES} 张`)
      break
    }
    if (!UPLOAD_ACCEPT.includes(file.type)) {
      ElMessage.warning(`${file.name} 不是 jpg / png / webp，已跳过`)
      continue
    }
    if (file.size > UPLOAD_MAX_BYTES) {
      ElMessage.warning(`${file.name} 超过 5MB，已跳过`)
      continue
    }
    uploading.value += 1
    try {
      images.value.push(await uploadImage(file))
    } catch (e) {
      ElMessage.error(e instanceof Error ? e.message : '图片上传失败，请重试')
    } finally {
      uploading.value -= 1
    }
  }
}

function removeImage(index: number) {
  images.value.splice(index, 1)
}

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
  // 与后端一致：上架必须有图
  if (!images.value.length && !uploading.value) errors.images = '至少上传 1 张实拍图'

  return Object.keys(errors).length === 0
}

/**
 * 发布助手产出的草稿填进表单。
 *
 * - 标题与描述是**生成结果**，直接覆盖——用户点生成就是为了换文案，改不改由他决定；
 * - `prefill` 只在字段**空着**的时候填（契约 3.5：已有值不覆盖，这是体验事故高发点）。
 *
 * 不用 ElMessage 报「已填入」：生成后标题描述就在眼前，再弹一次只会和校区的
 * 不一致提示叠成一片，把发布助手的输入区遮住（窄屏下尤其明显）。
 */
const campusHint = ref('')

function onCopyApplied(draft: CopyDraft) {
  form.title = draft.title
  form.description = draft.description

  if (draft.prefill.price != null && form.price === '') {
    form.price = String(draft.prefill.price)
  }
  if (draft.prefill.campus && !form.campusId) {
    const hit = campuses.value.find((c) => c.name === draft.prefill.campus)
    if (hit) form.campusId = hit.id
  } else if (draft.prefill.campus && currentCampus.value?.name !== draft.prefill.campus) {
    /*
     * 表单里的校区是 onMounted 时默认填的第一个，不是用户主动选的。
     * 用户原句提到另一个校区却不提醒，发布出去就是「描述写东风路、商品挂大学城」。
     * 不替他改（改了就成了擅自覆盖），给一条行内提示让他确认。
     */
    campusHint.value = `文案里提到「${draft.prefill.campus}」，当前选的是「${currentCampus.value?.name}」，提交前确认一下`
  }
  if (draft.prefill.supportMail === true && !form.supportMail) {
    form.supportMail = true
  }
  /*
   * 成色只有「下拉还是空的」才填（契约 3.2.1）。
   * prefill.condition 一定是六档之一，直接塞进下拉，不做别名映射——
   * 映射写两处就会和后端分叉。表单已经选了的一律不动，冲突以表单为准。
   */
  if (!form.condition && draft.prefill.condition) {
    form.condition = draft.prefill.condition
  }
}

/** 用户自己动过校区就不再提示，否则这条提示会一直挂在页面上 */
watch(
  () => form.campusId,
  () => {
    campusHint.value = ''
  },
)

/** 「用这个价」只在用户点了之后才填，绝不自动覆盖他手输的数字 */
function onPriceApplied(price: number) {
  form.price = String(price)
}

async function submit() {
  if (submitting.value) return
  if (uploading.value) {
    ElMessage.warning('图片还在上传，稍等一下')
    return
  }
  if (!validate()) {
    ElMessage.warning('还有必填项没填完')
    return
  }

  submitting.value = true
  try {
    const created = await createProduct({
      title: form.title.trim(),
      price: Number(form.price),
      categoryId: form.categoryId as number,
      campusId: form.campusId as number,
      description: form.description.trim() || null,
      supportMail: mailLocked.value ? true : form.supportMail,
      images: images.value,
      // 成色键固定 condition（英文），值取六档中文；不选就不带这个键
      attributes: form.condition ? { condition: form.condition } : undefined,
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

    <CopyAssistant
      :category-id="subCategoryId"
      :campus-id="form.campusId"
      :condition="form.condition"
      @apply="onCopyApplied"
    />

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

      <!-- 建议价：样本不足时整块不渲染，绝不影响发布 -->
      <PricingHint
        :category-id="subCategoryId"
        :campus-id="form.campusId"
        :condition="form.condition"
        @apply="onPriceApplied"
      />

      <label class="field">
        <span class="field__label">分类<em>*</em></span>
        <div class="field__row">
          <select v-model="topCategoryId" class="field__input">
            <option :value="null" disabled>请选择大类</option>
            <option v-for="c in topCategories" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
          <!-- 只有该大类下面挂了二级才显示，避免出现一个空下拉 -->
          <select v-if="subCategories.length" v-model="form.categoryId" class="field__input">
            <option :value="topCategoryId">不细分（归入{{ topCategoryName }}）</option>
            <option v-for="c in subCategories" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </div>
        <span v-if="errors.categoryId" class="field__err">{{ errors.categoryId }}</span>
      </label>

      <label class="field">
        <span class="field__label">成色</span>
        <select v-model="form.condition" class="field__input">
          <option :value="null">不填写（详情页会提示补充）</option>
          <option v-for="lv in CONDITION_LEVELS" :key="lv" :value="lv">{{ lv }}</option>
        </select>
        <p class="field__hint">选填，填了建议价更准；不填详情页会提示补充。</p>
      </label>

      <label class="field">
        <span class="field__label">校区<em>*</em></span>
        <select v-model="form.campusId" class="field__input">
          <option :value="null" disabled>请选择校区</option>
          <option v-for="c in campuses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
        <span v-if="errors.campusId" class="field__err">{{ errors.campusId }}</span>
        <p v-if="campusHint" class="field__hint field__hint--warn">{{ campusHint }}</p>
      </label>

      <div class="field">
        <span class="field__label">履约方式</span>
        <label class="check">
          <input v-model="form.supportMail" type="checkbox" :disabled="mailLocked" />
          <span>可邮寄（运费另议）</span>
        </label>
        <p v-if="mailLocked" class="field__hint">
          {{ currentCampus?.name }}属跨市校区，只能邮寄，已自动勾选。
        </p>
        <p v-else class="field__hint">不勾选即仅面交，建议约在公共区域当面验货。</p>
      </div>

      <div class="field">
        <span class="field__label">图片<em>*</em></span>
        <div class="shots">
          <div v-for="(url, i) in images" :key="`${url}-${i}`" class="shot">
            <img :src="url" alt="商品图片" />
            <button class="shot__del" type="button" aria-label="删除这张图片" @click="removeImage(i)">
              ×
            </button>
          </div>
          <button
            v-if="images.length < MAX_IMAGES"
            class="shot shot--add"
            type="button"
            :disabled="uploading > 0"
            @click="pickImages"
          >
            <span class="shot__plus">＋</span>
            <small>{{ uploading > 0 ? '上传中…' : '添加图片' }}</small>
          </button>
        </div>
        <input
          ref="fileInput"
          class="shot__input"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          multiple
          @change="onFilesPicked"
        />
        <span v-if="errors.images" class="field__err">{{ errors.images }}</span>
        <p class="field__hint">第一张作封面；最多 9 张，单张不超过 5MB，支持 jpg / png / webp。</p>
      </div>

      <label class="field">
        <span class="field__label">描述</span>
        <textarea
          v-model="form.description"
          class="field__input field__input--area"
          rows="4"
          placeholder="成色、入手时间、有无配件、为什么出"
        />
        <p class="field__hint">写清成色与配件，能少一半来回问。标题和描述里不要留手机号、微信或 QQ。</p>
      </label>

      <button
        class="btn btn--primary btn--block"
        type="submit"
        :disabled="submitting || uploading > 0"
      >
        {{ submitting ? '发布中…' : uploading > 0 ? '图片上传中…' : '发布' }}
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

/* 两级分类并排：只有大类时有二级才会出现两个，单个时自动占满一行 */
.field__row {
  display: flex;
  gap: var(--space-8);
}

.field__row > .field__input {
  flex: 1;
  min-width: 0;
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

/* 校区不一致这类提示：给一点颜色，但不至于像报错 */
.field__hint--warn {
  color: var(--color-warning-fg);
  font-size: var(--font-size-xs);
  line-height: var(--leading-normal);
}

/* ---------- 图片上传 ---------- */
.shots {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--space-8);
}

.shot {
  position: relative;
  aspect-ratio: 1;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--color-bg-page);
}

.shot img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.shot__del {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 22px;
  height: 22px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: var(--color-text-1);
  color: var(--color-on-primary);
  font-size: var(--font-size-base);
  line-height: 1;
  opacity: 0.75;
  cursor: pointer;
}

.shot--add {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  border-style: dashed;
  background: var(--color-surface);
  color: var(--color-text-3);
  cursor: pointer;
}

.shot--add:disabled {
  cursor: progress;
}

.shot__plus {
  font-size: var(--font-size-2xl);
  line-height: 1;
}

.shot--add small {
  font-size: var(--font-size-2xs);
}

.shot__input {
  display: none;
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
