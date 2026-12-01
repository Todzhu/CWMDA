<script lang="ts" setup>
import type { AnalysisTool } from '#/api/analysis-tools';

import { IconifyIcon } from '@vben/icons';
import { Button, Empty, Skeleton } from 'antdv-next';

defineProps<{
  loading: boolean;
  tools: AnalysisTool[];
}>();

const emit = defineEmits<{
  (e: 'openCatalog'): void;
  (e: 'selectTool', tool: AnalysisTool): void;
}>();

function getToolIcon(tool: AnalysisTool): string {
  return tool.icon?.trim() || 'lucide:bar-chart-3';
}

function isImageIcon(icon?: null | string): boolean {
  if (!icon) return false;
  return icon.startsWith('http') || icon.includes('/');
}

function getFullImageUrl(url?: null | string): string {
  if (!url) return '';
  if (url.startsWith('http')) return url;
  return `${import.meta.env.VITE_GLOB_API_URL || ''}${url}`;
}
</script>

<template>
  <section class="swiss-panel">
    <div class="panel-header">
      <div class="panel-title-wrap">
        <span class="panel-index font-mono-code">02</span>
        <div>
          <h2>推荐工具</h2>
          <span>高频分析组件直达入口</span>
        </div>
      </div>
      <Button size="small" @click="emit('openCatalog')">
        工具库
        <IconifyIcon icon="lucide:chevron-right" />
      </Button>
    </div>

    <div class="panel-body">
      <Skeleton v-if="loading" active />
      <Empty v-else-if="tools.length === 0" description="暂无工具" />
      <div v-else class="tool-grid">
        <button
          v-for="tool in tools"
          :key="tool.id"
          class="tool-item"
          type="button"
          @click="emit('selectTool', tool)"
        >
          <span class="tool-icon">
            <img
              v-if="isImageIcon(tool.icon)"
              :alt="tool.title"
              :src="getFullImageUrl(tool.icon)"
            />
            <IconifyIcon v-else :icon="getToolIcon(tool)" />
          </span>
          <span class="tool-content">
            <span class="tool-title">{{ tool.title }}</span>
            <span class="tool-desc">{{
              tool.description || tool.func_category || tool.omics_category
            }}</span>
          </span>
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.swiss-panel {
  overflow: hidden;
  background: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.panel-header {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  padding: 11px 16px;
  background: var(--workbench-surface-subtle);
  border-bottom: 1px solid var(--workbench-border);
}

.panel-title-wrap {
  display: flex;
  gap: 10px;
  align-items: baseline;
}

.panel-index {
  font-size: 11px;
  font-weight: 700;
  color: var(--swiss-signal);
}

.panel-header h2 {
  display: inline;
  margin: 0 8px 0 0;
  font-size: 14px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--workbench-text);
}

.panel-header span {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.panel-header :deep(.ant-btn) {
  display: inline-flex;
  gap: 4px;
  align-items: center;
}

.panel-body {
  padding: 16px;
}

.tool-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.tool-item {
  display: flex;
  gap: 12px;
  align-items: center;
  min-width: 0;
  padding: 12px 14px;
  text-align: left;
  cursor: pointer;
  background: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
  transition:
    border-color 160ms var(--ease-workbench),
    background-color 160ms var(--ease-workbench),
    box-shadow 160ms var(--ease-workbench);
}

.tool-item:hover {
  background: var(--workbench-surface);
  border-color: var(--workbench-border-strong);
  box-shadow: inset 3px 0 0 var(--swiss-signal);
}

.tool-icon {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  overflow: hidden;
  font-size: 18px;
  color: var(--workbench-text);
  background: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.tool-item:hover .tool-icon {
  color: var(--swiss-signal);
  border-color: var(--swiss-signal-border);
}

.tool-icon img {
  width: 24px;
  height: 24px;
  object-fit: contain;
}

.tool-content {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.tool-title {
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 13.5px;
  font-weight: 600;
  color: var(--workbench-text);
  white-space: nowrap;
}

.tool-desc {
  display: -webkit-box;
  overflow: hidden;
  -webkit-line-clamp: 2;
  font-size: 12px;
  line-height: 1.45;
  color: var(--workbench-text-muted);
  -webkit-box-orient: vertical;
}

@media (max-width: 920px) {
  .tool-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .tool-grid {
    grid-template-columns: 1fr;
  }
}
</style>
