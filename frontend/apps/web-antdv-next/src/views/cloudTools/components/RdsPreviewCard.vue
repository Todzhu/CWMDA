<script lang="ts" setup>
import { computed } from 'vue';

import { Spin, Table } from 'antdv-next';

export interface RdsPreviewColumn {
  examples: string | string[];
  n_unique: number;
  name: string;
  type: string;
  values?: null | string | string[];
}

export interface RdsPreviewData {
  assays: string[];
  columns: RdsPreviewColumn[];
  n_cells: number;
  n_columns: number;
  n_genes: number;
}

const props = defineProps<{
  label?: string;
  loading: boolean;
  preview: null | RdsPreviewData;
}>();

const rdsMetaColumns = [
  {
    title: 'Feature',
    dataIndex: 'name',
    width: 150,
    customRender: ({ text }: any) => text,
  },
  { title: '类型', dataIndex: 'type', width: 100 },
  {
    title: '唯一值',
    dataIndex: 'n_unique',
    width: 80,
    align: 'center' as const,
  },
  { title: '取值示例 / 范围', dataIndex: 'examples_text', ellipsis: true },
];

const rdsPreviewRows = computed(() =>
  (props.preview?.columns ?? []).map((col) => ({
    ...col,
    key: col.name,
    examples_text: Array.isArray(col.examples)
      ? col.examples.join(', ')
      : col.examples,
  })),
);
</script>

<template>
  <div v-if="loading" class="rds-loading-card">
    <Spin size="small" />
    <span>正在解析 {{ label ? `${label} ` : '' }}RDS/H5AD metadata...</span>
  </div>
  <div v-else-if="preview" class="rds-preview-card">
    <div class="rds-preview-header">
      <div>
        <div class="rds-preview-title">
          Metadata 表格{{ label ? `（${label}）` : '' }}
        </div>
        <div class="rds-preview-subtitle">
          可用于后续参数选择的细胞 feature 和典型取值
        </div>
      </div>
      <span class="rds-summary-text">
        {{ preview.n_cells.toLocaleString() }} 细胞 ·
        {{ preview.n_genes.toLocaleString() }} 基因 ·
        {{ preview.n_columns }} metadata 列
      </span>
    </div>
    <Table
      :columns="rdsMetaColumns"
      :data-source="rdsPreviewRows"
      :pagination="
        rdsPreviewRows.length > 8 ? { pageSize: 8, size: 'small' } : false
      "
      size="small"
      bordered
    />
  </div>
</template>

<style scoped>
.rds-loading-card {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 12px 14px;
  color: var(--workbench-text-muted);
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.rds-preview-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-primary-border);
  border-radius: 10px;
}

.rds-preview-header {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  justify-content: space-between;
}

.rds-preview-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--workbench-text);
}

.rds-preview-subtitle {
  margin-top: 2px;
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.rds-summary-text {
  flex-shrink: 0;
  padding: 3px 8px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
  border-radius: 6px;
}

.rds-preview-card :deep(.ant-table-wrapper) {
  overflow: hidden;
}

.rds-preview-card :deep(.ant-table-cell) {
  font-size: 12px;
}
</style>
