<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createProduct, generateCopy, getCampuses, getCategories } from '@/api'
import CategoryPicker from '@/components/CategoryPicker.vue'
import CopyAskCard from '@/components/CopyAskCard.vue'
import ImagePicker from '@/components/ImagePicker.vue'
import PricingHint from '@/components/PricingHint.vue'
import PublishDraftCard from '@/components/PublishDraftCard.vue'
import { useUserStore } from '@/stores/user'
import { CONDITION_LEVELS } from '@/types/api'
import type { Campus, Category, ConditionLevel, CopyAsk, CopyDraft } from '@/types/api'

/**
 * F06 发布闲置
 * -----------------------------------------------------------------------------
 * 两条路分开走（走查 P0-1，原型 F06/F07）：
 *
 * - **生成**：入口只有一句话，生成后整张表单退场，换成草稿卡（成品样式），
 *   缺的项在标签上标出来，点标签就地改；
 * - **手填**：从「直接填写」进，看到的就是表单，跟生成互不干扰。
 *
 * 不能为了「表单消失」把图片和分类一起藏掉：图片是上架必填（后端校验至少 1 张），
 * 分类细分又决定建议价能不能出，所以草稿态这两样留在原地可操作。
 *
 * 三个接口共用的硬约束：生成、定价失败都不影响发布，拿不到就正常填。
 */
const router = useRouter()
const user = useUserStore()

type Mode = 'entry' | 'draft' | 'manual'
const mode = ref<Mode>('entry')

const campuses = ref<Campus[]>([])
const categories = ref<Category[]>([])
const submitting = ref(false)
const errors = reactive<Record<string, string>>({})

/** 已上传成功的图片 url（顺序即展示顺序，第一张当封面） */
const images = ref<string[]>([])
const uploading = ref(false)

const form = reactive({
  title: '',
  description: '',
  price: '',
  topCategoryId: null as number | null,
  categoryId: null as number | null,
  campusId: null as number | null,
  condition: null as ConditionLevel | null,
  supportMail: false,
})

/* --------------------------- 生成这条路的状态 --------------------------- */
/** 用户写的那句话；追问不会改写它，只在本轮请求里拼上去 */
const text = ref('')
const generating = ref(false)
const genError = ref('')
const catError = ref('')
const catOpen = ref(false)
const categoryBox = ref<HTMLElement | null>(null)

const asks = ref<CopyAsk[]>([])
const degraded = ref(false)
const askClosed = ref(false)
const updating = ref(false)
const draftReady = ref(false)
const askCard = ref<InstanceType<typeof CopyAskCard> | null>(null)

/**
 * 追问回答按 ask 键累积（走查 R-2/R-3）：每项只认自己的键（型号 → model、
 * 配件 → accessory…），每次请求把全部答案一起带上，前一项不会被后一项冲掉。
 * 成色不写进 `attributes.condition`——它必须是六档字面量（契约 3.2.1）；
 * 成色的回答只进 text，由服务端抽成六档后经 `prefill.condition` 回填。
 */
const askAnswers = ref<Partial<Record<CopyAsk, string>>>({})

/**
 * 上一次「应用生成结果」写进表单的标题/描述。
 * 表单值跟它不一样，就说明用户手改过——答追问（R-1）与重新生成（R-6）
 * 都以这一份判断为准，不去比较谁对。
 */
const applied = reactive({ title: '', description: '' })
const draftEdited = computed(
  () => form.title !== applied.title || form.description !== applied.description,
)
/** 手改过时点「重新生成」先停一下（R-6）；确认后才覆盖 */
const regenConfirm = ref(false)
/**
 * 手填态退回入口再点生成时，若表单里已有内容先确认（R-5）。
 * 生成会重写标题与描述，其他已填项只在空着时才补（applyDraft 的既有规则）。
 */
const overwriteConfirm = ref(false)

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

const topCategories = computed(() => categories.value.filter((c) => c.parentId === null))
const subCategories = computed(() =>
  form.topCategoryId === null
    ? []
    : categories.value.filter((c) => c.parentId === form.topCategoryId),
)
const categoryPath = computed(() => {
  const hit = categories.value.find((c) => c.id === form.categoryId)
  if (!hit) return ''
  const parent = categories.value.find((c) => c.id === hit.parentId)
  return parent ? `${parent.name} / ${hit.name}` : hit.name
})

/**
 * 换大类时把 categoryId 归到大类本身。
 * 不清成 null 是刻意的：商品归到「数码」本身是合法的，清空只会多拦一道没必要的提示。
 */
watch(
  () => form.topCategoryId,
  (id) => {
    form.categoryId = id
    catError.value = ''
  },
)

const currentCampus = computed(() => campuses.value.find((c) => c.id === form.campusId) ?? null)
/** 跨市校区：只能邮寄，界面直接锁死开关并说明原因（AC-18） */
const mailLocked = computed(() => currentCampus.value?.isCrossCity === true)

watch(mailLocked, (locked) => {
  if (locked) form.supportMail = true
})

/** 校区不一致这类提示：用户自己动过校区就清掉，否则会一直挂在页面上 */
const campusHint = ref('')
watch(
  () => form.campusId,
  () => {
    campusHint.value = ''
  },
)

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

/* ------------------------------ 草稿草稿 ------------------------------ */

/** 表单已选成色时，追问里不再出现「成色」这一项（走查 P0-2） */
const visibleAsks = computed(() =>
  asks.value.filter((a) => !(a === 'condition' && form.condition)),
)

/** none = 不占位；open = 展开追问；closed = 留一行「补两句更准 ›」 */
const askSlot = computed<'none' | 'open' | 'closed'>(() => {
  if (!draftReady.value || visibleAsks.value.length === 0) return 'none'
  return askClosed.value ? 'closed' : 'open'
})

/**
 * 把生成结果写进表单。
 *
 * - 标题与描述是**生成结果**，直接覆盖——用户点生成就是为了换文案，改不改由他决定；
 * - `prefill` 只在字段**空着**的时候填（契约 3.5：已有值不覆盖，这是体验事故高发点）；
 * - 成色只有空着才填，值是六档之一，直接塞进下拉不做别名映射（契约 3.2.1）；
 * - `keepEdited`（答追问时传）：用户手改过标题 / 描述就不覆盖——追问是「补一项信息」，
 *   不是「换一版文案」（走查 R-1）。
 */
function applyDraft(draft: CopyDraft, opts: { keepEdited?: boolean } = {}) {
  const keepEdited = opts.keepEdited === true && draftEdited.value
  if (!keepEdited) {
    form.title = draft.title
    form.description = draft.description
    applied.title = draft.title
    applied.description = draft.description
  }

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
  if (!form.condition && draft.prefill.condition) {
    form.condition = draft.prefill.condition
  }

  asks.value = draft.asks ?? []
  degraded.value = draft.degraded
  askClosed.value = false
  draftReady.value = true
}

/**
 * 点生成时没选到细分：不弹一行红字把人拦在原地，而是把分类区展开、滚到眼前、
 * 标出来——用户的原话一个字不丢，选完再点一次就成（走查 P1-1）。
 */
async function focusCategory() {
  catOpen.value = true
  catError.value =
    form.topCategoryId === null
      ? '生成前先选一个分类'
      : subCategories.value.length === 0
        ? '这个大类没有细分，可以直接点下面的「直接填写」'
        : '生成前先把分类选到细分'
  await nextTick()
  categoryBox.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

/** 已有填写内容（从手填或草稿退回入口时，生成会重写标题与描述） */
const hasExistingContent = computed(
  () =>
    form.title.trim() !== '' ||
    form.description.trim() !== '' ||
    form.price !== '' ||
    form.condition !== null ||
    images.value.length > 0,
)

async function generate(opts: { skipOverwriteConfirm?: boolean } = {}) {
  if (generating.value) return
  genError.value = ''
  catError.value = ''

  if (!text.value.trim()) {
    genError.value = '先写一句话，说说要卖什么'
    return
  }
  if (!subCategoryId.value) {
    await focusCategory()
    return
  }
  // R-5：入口态已有内容（手填后「用一句话生成」或草稿改回手填再回来），先生成前确认
  if (!opts.skipOverwriteConfirm && mode.value === 'entry' && hasExistingContent.value) {
    overwriteConfirm.value = true
    return
  }

  generating.value = true
  try {
    const draft = await generateCopy({
      text: text.value.trim(),
      categoryId: subCategoryId.value,
      campusId: form.campusId,
      attributes: form.condition ? { condition: form.condition } : {},
    })
    applyDraft(draft)
    askAnswers.value = {}
    regenConfirm.value = false
    mode.value = 'draft'
  } catch (e) {
    const msg = e instanceof Error ? e.message : '文案生成失败，可以直接手写'
    if (mode.value === 'entry') genError.value = msg
    else ElMessage.error(msg)
  } finally {
    generating.value = false
  }
}

/** 重新生成：手改过标题/描述就先确认（R-6），没改过直接重来 */
function requestRegenerate() {
  if (generating.value) return
  if (draftEdited.value) {
    regenConfirm.value = true
    return
  }
  void generate()
}

function confirmRegenerate() {
  regenConfirm.value = false
  void generate()
}

function cancelRegenerate() {
  regenConfirm.value = false
}

function confirmOverwrite() {
  overwriteConfirm.value = false
  void generate({ skipOverwriteConfirm: true })
}

function cancelOverwrite() {
  overwriteConfirm.value = false
}

/** 追问答案里允许进 attributes 的键（condition 必须六档，不在此列） */
const ASK_ATTR_KEYS = ['model', 'usage', 'defect', 'accessory'] as const

/**
 * 答追问：把这一句按**当前问的 ask 键**写进 attributes，累积保存，
 * 每次请求全量带上（走查 R-2/R-3）。
 * 成色不写 attributes.condition——自由句会让后端按六档校验报 400；
 * 成色的回答只拼进 text，由服务端抽取后经 prefill.condition 回填（契约 3.2.1）。
 * 手改过的标题 / 描述不覆盖（R-1），没改过就照常更新。
 */
async function onAskSubmit(answer: string) {
  const ask = visibleAsks.value[0]
  if (!ask || !subCategoryId.value || updating.value) return
  const next: Partial<Record<CopyAsk, string>> = { ...askAnswers.value, [ask]: answer }
  const attrs: Record<string, string> = {}
  if (form.condition) attrs.condition = form.condition
  for (const key of ASK_ATTR_KEYS) {
    const v = next[key]?.trim()
    if (v) attrs[key] = v
  }
  updating.value = true
  try {
    const draft = await generateCopy({
      // 原文 + 历次全部答案：答过的越多，后端越不会回头再问同一项
      text: [text.value.trim(), ...Object.values(next)].join(' ').slice(0, 200),
      categoryId: subCategoryId.value,
      campusId: form.campusId,
      attributes: attrs,
    })
    askAnswers.value = next
    applyDraft(draft, { keepEdited: true })
    askCard.value?.reset()
    ElMessage.success('已补进草稿')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '没更新成功，可以直接改上面的字')
  } finally {
    updating.value = false
  }
}

function toggleMail() {
  if (mailLocked.value) return
  form.supportMail = !form.supportMail
}

/* ------------------------------- 发布 ------------------------------- */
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

async function submit() {
  if (submitting.value) return
  if (uploading.value) {
    ElMessage.warning('图片还在上传，稍等一下')
    return
  }
  if (!validate()) {
    ElMessage.warning(Object.values(errors)[0] ?? '还有必填项没填完')
    return
  }

  submitting.value = true
  try {
    await createProduct({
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
    // 发布完回集市首页：Market 重新挂载会按「最新发布」重查列表，刚发的排最前
    // （对齐教程 2.2 与一页纸「跳回集市」的口径，不再停在详情页）
    router.replace({ name: 'market' })
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '发布失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}

function toManual() {
  mode.value = 'manual'
  window.scrollTo({ top: 0 })
}

function toEntry() {
  mode.value = 'entry'
  window.scrollTo({ top: 0 })
}
</script>

<template>
  <div class="page">
    <h1 class="page__title">发布闲置</h1>

    <!-- ------------------------------ 入口 ------------------------------ -->
    <template v-if="mode === 'entry'">
      <p class="page__tip">说一句就能发，剩下的帮你填好。</p>

      <textarea
        v-model="text"
        class="entry__input"
        rows="4"
        maxlength="200"
        placeholder="例如：毕业出台灯 25 块，东风路校区，九成新，仅面交"
      />
      <div class="entry__meta">
        <span v-if="genError" class="entry__err">{{ genError }}</span>
        <span class="entry__count">{{ text.length }} / 200</span>
      </div>

      <div ref="categoryBox" class="entry__cat">
        <div v-if="!catOpen" class="entry__cat-row" role="button" tabindex="0" @click="catOpen = true">
          <span class="entry__cat-lbl">分类</span>
          <span class="entry__cat-val" :class="{ 'is-miss': catError }">
            {{ categoryPath || '未选择' }} ›
          </span>
        </div>
        <template v-else>
          <p class="entry__cat-lbl entry__cat-lbl--top">分类（生成要选到细分）</p>
          <CategoryPicker
            v-model:top-id="form.topCategoryId"
            v-model:sub-id="form.categoryId"
            :categories="categories"
            :error="catError"
          />
        </template>
      </div>

      <button class="btn btn--primary btn--block" type="button" :disabled="generating" @click="generate()">
        {{ generating ? '生成中…' : '生成草稿' }}
      </button>
      <button class="entry__manual" type="button" @click="toManual">或者 直接填写</button>

      <!-- R-5：手填过内容后回到入口再生成，先确认覆盖 -->
      <div v-if="overwriteConfirm" class="regen-mask" role="dialog" aria-modal="true" aria-label="确认覆盖已有内容">
        <div class="regen-box">
          <p class="regen-title">已有填写内容，仍要生成吗</p>
          <p class="regen-desc">生成会重写标题和描述；价格、校区、分类、成色和图片如果已经填了会保留。</p>
          <div class="regen-actions">
            <button class="btn btn--ghost" type="button" @click="cancelOverwrite">取消</button>
            <button class="btn btn--primary" type="button" @click="confirmOverwrite">覆盖并生成</button>
          </div>
        </div>
      </div>
    </template>

    <!-- ------------------------------ 草稿 ------------------------------ -->
    <template v-else-if="mode === 'draft'">
      <div class="draftbar">
        <span class="draftbar__k">草稿，可直接改</span>
        <div class="draftbar__actions">
          <!-- R-5：草稿态转手填，已生成内容留在同一份表单里不丢 -->
          <button class="draftbar__re" type="button" @click="toManual">改为逐项填写</button>
          <button class="draftbar__re" type="button" :disabled="generating" @click="requestRegenerate">
            {{ generating ? '生成中…' : '重新生成' }}
          </button>
        </div>
      </div>

      <!-- R-6：手改过标题 / 描述的重新生成先确认；取消就什么都不动 -->
      <div v-if="regenConfirm" class="regen-mask" role="dialog" aria-modal="true" aria-label="确认重新生成">
        <div class="regen-box">
          <p class="regen-title">重新生成会覆盖你改过的标题和描述</p>
          <p class="regen-desc">想保留手改的内容点取消；确认就用新一版文案替换。</p>
          <div class="regen-actions">
            <button class="btn btn--ghost" type="button" @click="cancelRegenerate">取消</button>
            <button class="btn btn--primary" type="button" @click="confirmRegenerate">覆盖并重新生成</button>
          </div>
        </div>
      </div>

      <PublishDraftCard
        v-model:title="form.title"
        v-model:description="form.description"
        v-model:price="form.price"
        v-model:condition="form.condition"
        v-model:top-category-id="form.topCategoryId"
        v-model:category-id="form.categoryId"
        v-model:campus-id="form.campusId"
        :support-mail="form.supportMail"
        :mail-locked="mailLocked"
        :categories="categories"
        :campuses="campuses"
        :errors="errors"
        :campus-hint="campusHint"
        @toggle-mail="toggleMail"
      />

      <!-- 建议价：样本不足时整块不渲染，点「用这个价」才写进价格 -->
      <div class="price-hint">
        <PricingHint
          :category-id="subCategoryId"
          :campus-id="form.campusId"
          :condition="form.condition"
          @apply="form.price = String($event)"
        />
      </div>

      <p v-if="degraded" class="note">已生成简版，可自行补充</p>

      <CopyAskCard
        v-if="askSlot === 'open'"
        ref="askCard"
        :asks="visibleAsks"
        :loading="updating"
        @submit="onAskSubmit"
        @close="askClosed = true"
      />
      <button v-else-if="askSlot === 'closed'" class="ask-reopen" type="button" @click="askClosed = false">
        补两句更准 ›
      </button>

      <ImagePicker v-model:images="images" :error="errors.images" @uploading="uploading = $event" />

      <button
        class="btn btn--primary btn--block publish-btn"
        type="button"
        :disabled="submitting || uploading"
        @click="submit"
      >
        {{ submitting ? '发布中…' : uploading ? '图片上传中…' : '发布' }}
      </button>
      <p class="form__note">发布后商品进入在售状态，可随时在详情页看到。</p>
    </template>

    <!-- ------------------------------ 手填 ------------------------------ -->
    <template v-else>
      <div class="draftbar">
        <span class="draftbar__k">逐项填写</span>
        <button class="draftbar__re" type="button" @click="toEntry">用一句话生成</button>
      </div>

      <form class="form" novalidate @submit.prevent="submit">
        <label class="field">
          <span class="field__label">标题<em>*</em></span>
          <input v-model="form.title" class="field__input" type="text" maxlength="40" placeholder="例如：AOC 24 英寸显示器，带底座" />
          <span v-if="errors.title" class="field__err">{{ errors.title }}</span>
        </label>

        <label class="field">
          <span class="field__label">价格（元）<em>*</em></span>
          <input v-model="form.price" class="field__input" type="number" inputmode="decimal" placeholder="0.00" />
          <span v-if="errors.price" class="field__err">{{ errors.price }}</span>
        </label>

        <PricingHint
          :category-id="subCategoryId"
          :campus-id="form.campusId"
          :condition="form.condition"
          @apply="form.price = String($event)"
        />

        <div class="field">
          <span class="field__label">分类<em>*</em></span>
          <CategoryPicker
            v-model:top-id="form.topCategoryId"
            v-model:sub-id="form.categoryId"
            :categories="categories"
            :error="errors.categoryId"
          />
        </div>

        <label class="field">
          <span class="field__label">成色</span>
          <select v-model="form.condition" class="field__input">
            <option :value="null">不填写</option>
            <option v-for="lv in CONDITION_LEVELS" :key="lv" :value="lv">{{ lv }}</option>
          </select>
          <p class="field__hint">选了建议价更准</p>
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

        <ImagePicker v-model:images="images" :error="errors.images" @uploading="uploading = $event" />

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

        <button class="btn btn--primary btn--block" type="submit" :disabled="submitting || uploading">
          {{ submitting ? '发布中…' : uploading ? '图片上传中…' : '发布' }}
        </button>
        <p class="form__note">发布后商品进入在售状态，可随时在详情页看到。</p>
      </form>
    </template>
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
  margin: 0 0 var(--space-16);
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

/* ---------- 入口 ---------- */
.entry__input {
  width: 100%;
  padding: var(--space-14);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  color: var(--color-text-1);
  font-size: var(--font-size-base);
  line-height: var(--leading-normal);
  resize: none;
  outline: none;
}

.entry__input:focus {
  border-color: var(--color-primary);
}

.entry__meta {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-8);
  margin: var(--space-6) 0 var(--space-12);
  min-height: 18px;
}

.entry__err {
  font-size: var(--font-size-sm);
  color: var(--color-danger);
}

.entry__count {
  margin-left: auto;
  font-size: var(--font-size-xs);
  color: var(--color-text-4);
}

.entry__cat {
  margin-bottom: var(--space-16);
}

.entry__cat-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 44px;
  padding: 0 var(--space-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  cursor: pointer;
}

.entry__cat-lbl {
  margin: 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.entry__cat-lbl--top {
  margin-bottom: var(--space-6);
}

.entry__cat-val {
  font-size: var(--font-size-sm);
  color: var(--color-text-2);
}

.entry__cat-val.is-miss {
  color: var(--color-danger);
}

.entry__manual {
  display: block;
  width: 100%;
  margin-top: var(--space-12);
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--color-primary);
  font-size: var(--font-size-sm);
  cursor: pointer;
}

/* ---------- 草稿 / 手填的顶栏 ---------- */
.draftbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-10);
}

.draftbar__k {
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}

.draftbar__actions {
  display: flex;
  align-items: center;
  gap: var(--space-12);
  white-space: nowrap;
}

.draftbar__re {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--color-primary);
  font-size: var(--font-size-sm);
  cursor: pointer;
}

/* 重新生成覆盖确认（R-6） */
.regen-mask {
  position: fixed;
  inset: 0;
  z-index: var(--z-dialog);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-20);
  background: rgba(15, 23, 42, 0.45);
}

.regen-box {
  width: min(100%, 320px);
  padding: var(--space-16);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
}

.regen-title {
  margin: 0;
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-1);
}

.regen-desc {
  margin: var(--space-6) 0 var(--space-14);
  font-size: var(--font-size-sm);
  line-height: var(--leading-normal);
  color: var(--color-text-2);
}

.regen-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-8);
}

.price-hint {
  margin-top: var(--space-12);
}

.note {
  margin: var(--space-8) 0 0;
  font-size: var(--font-size-xs);
  color: var(--color-text-3);
}

/* 追问关掉后只留这一行，点一下能回来（走查 ref-5） */
.ask-reopen {
  width: 100%;
  margin-top: var(--space-12);
  padding: var(--space-10) var(--space-14);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  color: var(--color-primary);
  font-size: var(--font-size-sm);
  text-align: left;
  cursor: pointer;
}

.publish-btn {
  margin-top: var(--space-20);
}

/* ---------- 手填表单 ---------- */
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

.field__hint--warn {
  color: var(--color-warning-fg);
  font-size: var(--font-size-xs);
  line-height: var(--leading-normal);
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
