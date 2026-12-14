<script setup lang="ts">
/**
 * 图片上传（上架必填，后端 `POST /api/products` 校验至少 1 张）。
 *
 * 草稿态和手填态都要用同一块，所以抽成组件；选图时先按后端规则挡一遍
 * （格式、5MB、最多 9 张），不合格就不发请求——省一次往返，也避免 5 张里错 1 张整批失败。
 */
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { UPLOAD_ACCEPT, UPLOAD_MAX_BYTES, uploadImage } from '@/api'

const props = defineProps<{
  images: string[]
  error?: string
}>()

const emit = defineEmits<{
  'update:images': [urls: string[]]
  uploading: [busy: boolean]
}>()

const MAX_IMAGES = 9
const fileInput = ref<HTMLInputElement | null>(null)
const busy = ref(0)

watch(busy, (n) => emit('uploading', n > 0))

function pick() {
  fileInput.value?.click()
}

async function onPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const picked = Array.from(input.files ?? [])
  input.value = '' // 清空，允许再次选中同一张

  const next = [...props.images]
  for (const file of picked) {
    if (next.length >= MAX_IMAGES) {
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
    busy.value += 1
    try {
      next.push(await uploadImage(file))
      emit('update:images', [...next])
    } catch (e) {
      ElMessage.error(e instanceof Error ? e.message : '图片上传失败，请重试')
    } finally {
      busy.value -= 1
    }
  }
}

function remove(index: number) {
  const next = [...props.images]
  next.splice(index, 1)
  emit('update:images', next)
}
</script>

<template>
  <div class="ip">
    <span class="ip__label">图片<em>*</em></span>
    <div class="shots">
      <div v-for="(url, i) in images" :key="`${url}-${i}`" class="shot">
        <img :src="url" alt="商品图片" />
        <button class="shot__del" type="button" aria-label="删除这张图片" @click="remove(i)">×</button>
      </div>
      <button
        v-if="images.length < MAX_IMAGES"
        class="shot shot--add"
        type="button"
        :disabled="busy > 0"
        @click="pick"
      >
        <span class="shot__plus">＋</span>
        <small>{{ busy > 0 ? '上传中…' : '添加图片' }}</small>
      </button>
    </div>
    <input
      ref="fileInput"
      class="shot__input"
      type="file"
      accept="image/jpeg,image/png,image/webp"
      multiple
      @change="onPicked"
    />
    <span v-if="error" class="ip__err">{{ error }}</span>
    <p class="ip__hint">第一张作封面；最多 9 张，单张不超过 5MB，支持 jpg / png / webp。</p>
  </div>
</template>

<style scoped>
.ip {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
  margin-top: var(--space-16);
}

.ip__label {
  font-size: var(--font-size-md);
  color: var(--color-text-2);
}

.ip__label em {
  font-style: normal;
  color: var(--color-danger);
  margin-left: 2px;
}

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

.ip__err {
  font-size: var(--font-size-sm);
  color: var(--color-danger);
}

.ip__hint {
  margin: 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-3);
}
</style>
