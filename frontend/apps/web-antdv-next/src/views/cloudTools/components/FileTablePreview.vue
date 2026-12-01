<script setup lang="ts">
import type { TableFilePreview } from './table-file-preview';

import { computed } from 'vue';

import { Table } from 'antdv-next';

const props = defineProps<{ fileName: string; preview: TableFilePreview }>();
const columns = computed(() =>
  props.preview.headers.map((title, index) => ({
    title: title || '行标识',
    dataIndex: `column_${index}`,
    key: `column_${index}`,
    width: index === 0 ? 190 : 150,
    ellipsis: true,
  })),
);
const rows = computed(() =>
  props.preview.rows.map((row, key) =>
    Object.fromEntries([
      ['key', key],
      ...row.map((value, index) => [`column_${index}`, value]),
    ]),
  ),
);
</script>

<template>
  <section class="file-table-preview" aria-label="文件数据预览">
    <div class="preview-heading">
      <strong> {{ fileName }} · 数据预览 </strong>
      <span> 只读 </span>
    </div>
    <p class="preview-note">
      {{ preview.truncated ? '仅预览前' : '预览' }}
      {{ preview.rows.length.toLocaleString() }} 行数据，分析使用完整原文件。
      <span v-if="preview.columnsTruncated">
        当前仅展示前 {{ preview.headers.length }} 列。
      </span>
    </p>
    <Table
      :columns="columns"
      :data-source="rows"
      :pagination="{ pageSize: 20, showSizeChanger: false, size: 'small' }"
      :scroll="{ x: 'max-content', y: 300 }"
      size="small"
      bordered
    />
  </section>
</template>

<style scoped>
.file-table-preview {
  min-width: 0;
  padding: 12px;
  overflow: hidden;
  background: var(--component-background, #fff);
  border: 1px solid #e5e7eb;
  border-radius: 8px;
}

.preview-heading {
  display: flex;
  gap: 12px;
  align-items: baseline;
  justify-content: space-between;
  font-size: 14px;
}

.preview-heading span,
.preview-note {
  font-size: 12px;
  color: #64748b;
}

.preview-note {
  margin: 8px 0 12px;
  line-height: 1.6;
}

.file-table-preview :deep(.ant-table-cell) {
  font-size: 12px;
}

.dark .file-table-preview {
  color: #ddd;
  background: #202020;
  border-color: #454545;
}

.dark .preview-heading span,
.dark .preview-note {
  color: #b5b5b5;
}
</style>
