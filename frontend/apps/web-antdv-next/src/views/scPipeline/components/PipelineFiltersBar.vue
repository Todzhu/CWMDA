<script lang="ts" setup>
/**
 * 单细胞分析列表筛选工具栏
 */
import { Icon } from '@iconify/vue';
import { Button, Input, Select } from 'antdv-next';

import { STEP_LABELS, STEP_ORDER } from '../types/pipeline';

const props = defineProps<{
  hasActiveFilters: boolean;
  keyword: string;
  report?: string;
  species?: string;
  status?: string;
  stepType?: string;
}>();

const emit = defineEmits<{
  (e: 'refresh'): void;
  (e: 'reset'): void;
  (e: 'update:keyword', value: string): void;
  (e: 'update:report', value: string | undefined): void;
  (e: 'update:species', value: string | undefined): void;
  (e: 'update:status', value: string | undefined): void;
  (e: 'update:stepType', value: string | undefined): void;
}>();

const statusFilterOptions = [
  { value: 'created', label: '待开始' },
  { value: 'running', label: '进行中' },
  { value: 'queued', label: '排队中' },
  { value: 'completed', label: '已完成' },
  { value: 'paused', label: '已暂停' },
  { value: 'error', label: '失败' },
];

const reportFilterOptions = [
  { value: 'ready', label: '可下载' },
  { value: 'missing', label: '未生成' },
];

const stepFilterOptions = STEP_ORDER.map((value) => ({
  value,
  label: STEP_LABELS[value],
}));

const speciesFilterOptions = [
  'human',
  'mouse',
  'rat',
  'zebrafish',
  'drosophila',
  'other',
].map((value) => ({ value, label: value }));
</script>

<template>
  <div class="panel-header table-panel-header">
    <div>
      <div class="panel-title">分析项目</div>
      <div class="panel-subtitle">
        以表格查看所有项目，详情在弹窗中打开，流程在独立页签中继续
      </div>
    </div>
    <div class="project-filters">
      <Input
        :value="props.keyword"
        allow-clear
        class="filter-keyword"
        placeholder="搜索项目名称/编号"
        @update:value="(val: string) => emit('update:keyword', val ?? '')"
      >
        <template #prefix>
          <Icon icon="lucide:search" />
        </template>
      </Input>
      <Select
        :value="props.status"
        :options="statusFilterOptions"
        allow-clear
        class="filter-select"
        popup-class-name="pipeline-filter-dropdown"
        placeholder="状态"
        @update:value="(val: any) => emit('update:status', val || undefined)"
      />
      <Select
        :value="props.stepType"
        :options="stepFilterOptions"
        allow-clear
        class="filter-select"
        popup-class-name="pipeline-filter-dropdown"
        placeholder="当前步骤"
        @update:value="(val: any) => emit('update:stepType', val || undefined)"
      />
      <Select
        :value="props.species"
        :options="speciesFilterOptions"
        allow-clear
        class="filter-select"
        popup-class-name="pipeline-filter-dropdown"
        placeholder="物种"
        @update:value="(val: any) => emit('update:species', val || undefined)"
      />
      <Select
        :value="props.report"
        :options="reportFilterOptions"
        allow-clear
        class="filter-select"
        popup-class-name="pipeline-filter-dropdown"
        placeholder="报告"
        @update:value="(val: any) => emit('update:report', val || undefined)"
      />
      <Button :disabled="!props.hasActiveFilters" @click="emit('reset')">
        <Icon icon="lucide:filter-x" />
        重置
      </Button>
    </div>
    <Button @click="emit('refresh')">
      <Icon icon="lucide:rotate-cw" />
      刷新
    </Button>
  </div>
</template>

<style scoped>
.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid var(--workbench-border);
}

.table-panel-header {
  flex: none;
  gap: 14px;
}

.panel-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--workbench-text);
}

.panel-subtitle {
  margin-top: 3px;
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.project-filters {
  display: flex;
  flex: 1;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  justify-content: flex-end;
  min-width: 360px;
}

.filter-keyword {
  width: 220px;
}

.filter-keyword :deep(.ant-input-prefix) {
  color: var(--workbench-text-muted);
}

.filter-select {
  width: 136px;
}

.filter-select :deep(.ant-select-selection-item),
.filter-select :deep(.ant-select-selection-placeholder) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 1280px) {
  .table-panel-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .project-filters {
    justify-content: flex-start;
    width: 100%;
    min-width: 0;
  }
}

@media (max-width: 900px) {
  .filter-keyword,
  .filter-select {
    width: 100%;
  }
}
</style>

<style>
.pipeline-filter-dropdown {
  min-width: 136px !important;
}

.pipeline-filter-dropdown .ant-select-item-option-content {
  overflow: visible;
  text-overflow: clip;
  white-space: nowrap;
}
</style>
