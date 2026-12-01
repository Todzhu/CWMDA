<script lang="ts" setup>
import { computed, ref, watch } from 'vue';

import { Button, Modal, Space, Spin } from 'antdv-next';

import { getPipelineResultImageApi } from '#/api/sc-pipeline';

const props = defineProps<{
  activeKey: string;
  activeLabel: string;
  compareKey: string;
  compareMode: boolean;
  images: Record<string, string>;
  versionTag?: null | string;
}>();

const formatLabel = (key: string) => key.replace(/_/g, ' ');

const withVersion = (url: string) => {
  if (!url) return '';
  if (!props.versionTag) return url;
  const separator = url.includes('?') ? '&' : '?';
  return `${url}${separator}v=${encodeURIComponent(props.versionTag)}`;
};

const imagePreviewOpen = ref(false);
const imagePreviewSrc = ref('');
const imagePreviewTitle = ref('');
const imageSrc = ref('');
const imageLoading = ref(false);
const imageError = ref('');
const imageRetry = ref(0);
const compareImageSrc = ref('');
const compareImageLoading = ref(false);

const activeImageUrl = computed(() =>
  props.activeKey ? withVersion(props.images[props.activeKey] || '') : '',
);
const compareImageUrl = computed(() =>
  props.compareMode && props.compareKey
    ? withVersion(props.images[props.compareKey] || '')
    : '',
);

watch(
  [activeImageUrl, imageRetry],
  async ([url], _previous, onCleanup) => {
    let current = true;
    let objectUrl = '';
    const controller = new AbortController();
    onCleanup(() => {
      current = false;
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    });
    imagePreviewOpen.value = false;
    imagePreviewSrc.value = '';
    imageSrc.value = '';
    imageError.value = '';
    imageLoading.value = Boolean(url);
    if (!url) return;
    try {
      const blob = await getPipelineResultImageApi(url, controller.signal);
      if (!current) return;
      objectUrl = URL.createObjectURL(blob);
      imageSrc.value = objectUrl;
    } catch {
      if (current) imageError.value = '图片加载失败，请重试';
    } finally {
      if (current) imageLoading.value = false;
    }
  },
  { immediate: true },
);

watch(compareImageUrl, async (url, _previous, onCleanup) => {
  let current = true;
  let objectUrl = '';
  const controller = new AbortController();
  onCleanup(() => {
    current = false;
    controller.abort();
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  });
  compareImageSrc.value = '';
  compareImageLoading.value = Boolean(url);
  if (!url) return;
  try {
    const blob = await getPipelineResultImageApi(url, controller.signal);
    if (!current) return;
    objectUrl = URL.createObjectURL(blob);
    compareImageSrc.value = objectUrl;
  } catch {
    // ignore secondary compare error
  } finally {
    if (current) compareImageLoading.value = false;
  }
});

const openPreview = (imageKey?: string, customSrc?: string) => {
  const targetKey = imageKey || props.activeKey;
  const targetSrc = customSrc || (imageError.value ? '' : imageSrc.value);
  if (!targetSrc) return;
  imagePreviewSrc.value = targetSrc;
  imagePreviewTitle.value = formatLabel(targetKey);
  imagePreviewOpen.value = true;
};

const downloadCurrent = () => {
  if (!imageSrc.value || !props.activeKey) return;
  const link = document.createElement('a');
  link.href = imageSrc.value;
  link.download = `${props.activeKey.replace(/\s+/g, '_')}.png`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
};

defineExpose({
  downloadCurrent,
  hasImage: computed(() => Boolean(imageSrc.value)),
  openPreview,
});
</script>

<template>
  <div>
    <div class="image-preview-grid" :class="{ 'is-compare': compareMode }">
      <div class="image-preview" @click="openPreview(activeKey)">
        <Spin v-if="imageLoading" />
        <Space
          v-else-if="imageError"
          direction="vertical"
          align="center"
          role="alert"
        >
          <span>{{ imageError }}</span>
          <Button @click.stop="imageRetry++">重试</Button>
        </Space>
        <img
          v-else-if="imageSrc"
          :key="`${activeKey}-${versionTag || ''}`"
          :src="imageSrc"
          :alt="activeLabel"
          class="result-image"
          @error="imageError = '图片无法显示，请重试'"
        />
      </div>

      <div
        v-if="compareMode"
        class="image-preview compare-pane"
        @click="openPreview(compareKey, compareImageSrc)"
      >
        <div class="compare-pane-badge">{{ formatLabel(compareKey) }}</div>
        <Spin v-if="compareImageLoading" />
        <img
          v-else-if="compareImageSrc"
          :src="compareImageSrc"
          :alt="formatLabel(compareKey)"
          class="result-image"
        />
      </div>
    </div>

    <Modal
      v-model:open="imagePreviewOpen"
      :title="imagePreviewTitle"
      :footer="null"
      centered
      width="92vw"
      wrap-class-name="sc-pipeline-image-modal"
    >
      <div class="image-modal-body">
        <img :src="imagePreviewSrc" :alt="imagePreviewTitle" />
      </div>
    </Modal>
  </div>
</template>

<style scoped>
.image-preview-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
}

.image-preview-grid.is-compare {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.image-preview {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: clamp(460px, 58vh, 740px);
  padding: 12px;
  overflow: hidden;
  cursor: zoom-in;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.compare-pane-badge {
  position: absolute;
  top: 10px;
  left: 10px;
  z-index: 2;
  padding: 2px 8px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--workbench-text);
  background-color: hsl(var(--card) / 92%);
  border: 1px solid var(--workbench-border);
  border-radius: 6px;
}

.result-image {
  display: block;
  width: auto;
  max-width: 100%;
  height: auto;
  max-height: 72vh;
  object-fit: contain;
}

.image-modal-body {
  max-height: 82vh;
  overflow: auto;
  text-align: center;
}

.image-modal-body img {
  width: 100%;
  max-width: 100%;
  height: auto;
  object-fit: contain;
}

@media (max-width: 900px) {
  .image-preview {
    min-height: 280px;
  }

  .result-image {
    width: 100%;
  }
}
</style>
