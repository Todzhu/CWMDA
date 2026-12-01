<script lang="ts" setup>
import type { PipelineState } from '../types/pipeline';

import { Icon } from '@iconify/vue';
import { Button, Progress, Select, Tag } from 'antdv-next';

defineProps<{
  completedStepCount: number;
  hasRunning: boolean;
  pipeline: PipelineState;
  pipelineId: string;
  progressPercent: number;
  savingToMyData: boolean;
  statusBadge: { color: string; icon: string; text: string };
  switchOptions: Array<{ label: string; value: string }>;
  totalStepCount: number;
}>();

const emit = defineEmits<{
  (e: 'back'): void;
  (e: 'refresh'): void;
  (e: 'saveToMyData'): void;
  (e: 'searchOptions', keyword: string): void;
  (e: 'switchPipeline', id?: string): void;
}>();
</script>

<template>
  <div class="page-header">
    <div class="header-left">
      <Button class="back-btn" @click="emit('back')">
        <Icon icon="lucide:arrow-left" />
        项目列表
      </Button>
      <div class="pipeline-info">
        <div class="pipeline-title-row">
          <h1 class="pipeline-name" :title="pipeline.name">
            <Icon icon="lucide:dna" class="name-icon" />
            <span>{{ pipeline.name }}</span>
          </h1>
          <Tag :color="statusBadge.color" class="status-tag">
            <Icon
              :icon="statusBadge.icon"
              :class="{ spinning: statusBadge.icon === 'lucide:loader-circle' }"
            />
            {{ statusBadge.text }}
          </Tag>
          <span class="meta-item">
            <Icon icon="lucide:calendar" />
            {{ new Date(pipeline.createdAt).toLocaleDateString('zh-CN') }}
          </span>
          <span v-if="pipeline.species" class="meta-item species-pill">
            <Icon icon="lucide:flask-conical" />
            {{ pipeline.species }}
          </span>
        </div>
      </div>
    </div>

    <div class="header-right">
      <div
        v-if="totalStepCount > 0"
        class="header-progress"
        title="分析流程总体完成进度"
      >
        <span class="header-progress-label">总进度</span>
        <Progress
          :percent="progressPercent"
          :stroke-width="6"
          :stroke-color="completedStepCount === totalStepCount ? '#15803d' : '#ea580c'"
          style="width: 140px; margin: 0"
        />
        <Tag
          :color="completedStepCount === totalStepCount ? 'success' : 'default'"
          class="progress-count-tag"
        >
          {{ completedStepCount }}/{{ totalStepCount }} 已完成
        </Tag>
      </div>
      <Select
        class="project-switch"
        :value="pipelineId"
        :options="switchOptions"
        show-search
        :filter-option="false"
        placeholder="切换分析项目"
        @search="(kw) => emit('searchOptions', kw)"
        @change="(val) => emit('switchPipeline', val ? String(val) : undefined)"
      />
      <Button
        v-if="completedStepCount > 0"
        :loading="savingToMyData"
        :disabled="hasRunning"
        @click="emit('saveToMyData')"
      >
        <Icon icon="lucide:folder-plus" />
        保存至我的数据
      </Button>
      <Button @click="emit('refresh')">
        <Icon icon="lucide:rotate-cw" />
        刷新
      </Button>
    </div>
  </div>
</template>

<style scoped>
.page-header {
  display: flex;
  flex: none;
  gap: 16px;
  align-items: center;
  justify-content: space-between;
  padding: 10px 18px;
  background-color: var(--workbench-surface);
  border-bottom: 1px solid var(--workbench-border-strong);
}

.header-left {
  display: flex;
  flex: 1;
  gap: 12px;
  align-items: center;
  min-width: 0;
}

.back-btn {
  display: inline-flex;
  flex: none;
  gap: 4px;
  align-items: center;
}

.pipeline-info {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}

.pipeline-title-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  min-width: 0;
}

.pipeline-name {
  display: flex;
  gap: 8px;
  align-items: center;
  max-width: 480px;
  margin: 0;
  overflow: hidden;
  font-size: 17px;
  font-weight: 600;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pipeline-name span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.name-icon {
  flex: none;
  font-size: 20px;
  color: hsl(var(--primary));
}

.status-tag {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  margin-inline-end: 0;
}

.meta-item {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
}

.species-pill {
  padding: 1px 8px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.header-right {
  display: flex;
  flex: none;
  gap: 10px;
  align-items: center;
}

.header-progress {
  display: flex;
  gap: 8px;
  align-items: center;
  padding: 4px 10px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.header-progress-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--workbench-text-muted);
  white-space: nowrap;
}

.progress-count-tag {
  margin-inline-end: 0;
  font-variant-numeric: tabular-nums;
}

.project-switch {
  width: 240px;
}

.spinning {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 1200px) {
  .page-header {
    flex-wrap: wrap;
  }

  .header-right {
    flex-wrap: wrap;
    width: 100%;
  }
}
</style>
