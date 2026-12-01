<script lang="ts" setup>
/**
 * 单细胞分析项目详情弹窗
 */
import type { PipelineState } from '../types/pipeline';

import { Icon } from '@iconify/vue';
import { Button, Modal, Progress, Tag } from 'antdv-next';

export interface PipelineStatusView {
  color: string;
  icon: string;
  text: string;
}

const props = defineProps<{
  currentStepLabel: string;
  hasAnyReport: boolean;
  hasHtmlReport: boolean;
  open: boolean;
  pipeline: null | PipelineState;
  progressPercent: number;
  progressText: string;
  reportDownloadLoading: boolean;
  status: PipelineStatusView;
  updatedAtText: string;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'downloadReport', id: string): void;
  (e: 'edit', pipeline: PipelineState): void;
  (e: 'openWorkspace', id: string): void;
  (e: 'update:open', value: boolean): void;
  (e: 'viewReport', pipeline: PipelineState): void;
}>();

const handleCancel = () => {
  emit('update:open', false);
  emit('close');
};
</script>

<template>
  <Modal
    :open="props.open"
    :title="props.pipeline?.name || '项目详情'"
    :footer="null"
    :width="920"
    @update:open="(val: boolean) => emit('update:open', val)"
    @cancel="handleCancel"
  >
    <div v-if="props.pipeline" class="project-detail-modal">
      <div class="detail-header">
        <div>
          <div class="detail-title">{{ props.pipeline.name }}</div>
          <div class="detail-subtitle">
            {{ props.pipeline.description || '暂无项目描述' }}
          </div>
        </div>
        <Tag :color="props.status.color">
          <Icon :icon="props.status.icon" />
          {{ props.status.text }}
        </Tag>
      </div>

      <div class="detail-progress">
        <div class="progress-top">
          <span>分析进度</span>
          <span>{{ props.progressText }}</span>
        </div>
        <Progress :percent="props.progressPercent" :stroke-width="8" />
      </div>

      <div class="detail-grid">
        <div class="detail-cell">
          <span>当前步骤</span>
          <strong>{{ props.currentStepLabel }}</strong>
        </div>
        <div class="detail-cell">
          <span>样本物种</span>
          <strong>{{ props.pipeline.species || '-' }}</strong>
        </div>
        <div class="detail-cell">
          <span>最近更新时间</span>
          <strong>{{ props.updatedAtText }}</strong>
        </div>
        <div class="detail-cell">
          <span>报告状态</span>
          <strong>{{ props.hasAnyReport ? '可下载' : '未生成' }}</strong>
        </div>
      </div>

      <div v-if="props.pipeline.dataPath" class="detail-data-path">
        <Icon icon="lucide:folder" />
        <span>{{ props.pipeline.dataPath }}</span>
      </div>

      <div class="detail-actions">
        <Button type="primary" @click="emit('openWorkspace', props.pipeline.id)">
          <Icon icon="lucide:play-circle" />
          继续分析
        </Button>
        <Button
          :disabled="!props.hasHtmlReport"
          @click="emit('viewReport', props.pipeline)"
        >
          <Icon icon="lucide:file-search" />
          查看报告
        </Button>
        <Button
          :disabled="!props.hasAnyReport"
          :loading="props.reportDownloadLoading"
          @click="emit('downloadReport', props.pipeline.id)"
        >
          <Icon icon="lucide:download" />
          下载报告
        </Button>
        <Button @click="emit('edit', props.pipeline)">
          <Icon icon="lucide:pencil" />
          编辑
        </Button>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.project-detail-modal {
  padding-top: 2px;
}

.detail-header {
  display: flex;
  gap: 16px;
  align-items: flex-start;
  justify-content: space-between;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--workbench-border);
}

.detail-title {
  font-size: 20px;
  font-weight: 700;
  color: var(--workbench-text);
}

.detail-subtitle {
  margin-top: 6px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--workbench-text-muted);
}

.detail-progress {
  padding: 18px 0 8px;
}

.progress-top {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-top: 14px;
}

.detail-cell {
  min-width: 0;
  padding: 14px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.detail-cell span {
  display: block;
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.detail-cell strong {
  display: block;
  overflow: hidden;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-data-path {
  display: flex;
  gap: 8px;
  align-items: center;
  padding: 12px 14px;
  margin-top: 14px;
  font-family: var(--font-mono);
  font-size: 12.5px;
  color: var(--workbench-text-muted);
  background-color: var(--workbench-surface-subtle);
  border: 1px dashed var(--workbench-border);
  border-radius: var(--radius-control);
}

.detail-data-path span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  padding-top: 18px;
  margin-top: 18px;
  border-top: 1px solid var(--workbench-border);
}

@media (max-width: 1280px) {
  .detail-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
