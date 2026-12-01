<script lang="ts" setup>
import type { AnalysisTool } from '#/api/analysis-tools';

import { Icon } from '@iconify/vue';
import { Button } from 'antdv-next';

defineProps<{
  tool: AnalysisTool | null;
}>();

const emit = defineEmits<{
  (e: 'back'): void;
}>();

const apiBaseUrl = import.meta.env.VITE_GLOB_API_URL || '';

const getFullImageUrl = (url: null | string | undefined) => {
  if (!url) return '';
  if (url.startsWith('http') || !url.includes('/')) return url;
  return `${apiBaseUrl}${url}`;
};
</script>

<template>
  <div class="header-bar">
    <div class="header-left">
      <Button
        type="text"
        shape="circle"
        class="back-btn"
        @click="emit('back')"
      >
        <Icon icon="lucide:arrow-left" style="font-size: 18px" />
      </Button>
      <div v-if="tool" class="tool-info">
        <div
          class="tool-icon"
          :style="{
            backgroundColor: tool.icon?.includes('/')
              ? 'transparent'
              : 'var(--workbench-primary-soft)',
            color: tool.color || 'hsl(var(--primary))',
            overflow: 'hidden',
          }"
        >
          <img
            v-if="tool.icon?.includes('/')"
            :src="getFullImageUrl(tool.icon)"
            alt="工具预览图"
            class="tool-preview-img"
          />
          <Icon v-else :icon="tool.icon?.trim() || 'lucide:bar-chart-3'" />
        </div>
        <h1 class="tool-title">{{ tool.title }}</h1>
      </div>
    </div>
  </div>
</template>

<style scoped>
.header-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  margin-bottom: 12px;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border-strong);
  border-radius: var(--radius-card);
}

.header-left {
  display: flex;
  gap: 12px;
  align-items: center;
}

.back-btn {
  color: var(--workbench-text);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control) !important;
  transition:
    color 160ms var(--ease-workbench),
    border-color 160ms var(--ease-workbench),
    background-color 160ms var(--ease-workbench);
}

.back-btn:hover {
  color: var(--swiss-signal);
  background-color: var(--workbench-surface-subtle);
  border-color: var(--workbench-border-strong);
}

.tool-info {
  display: flex;
  gap: 12px;
  align-items: center;
}

.tool-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  font-size: 20px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.tool-preview-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.tool-title {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--workbench-text);
  letter-spacing: -0.01em;
}
</style>
