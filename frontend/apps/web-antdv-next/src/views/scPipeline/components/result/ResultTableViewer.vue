<script lang="ts" setup>
import { computed, ref, watch } from 'vue';

import { Table } from 'antdv-next';

const props = defineProps<{
  columns: string[];
  data: Record<string, unknown>[];
  searchKeyword: string;
  tableKey: string;
}>();

const tableCurrentPage = ref(1);
const tablePageSize = ref(10);
const tableScroll = { x: 'max-content', y: 420 };

watch(
  () => [props.tableKey, props.searchKeyword],
  () => {
    tableCurrentPage.value = 1;
  },
);

const PVAL_COL_PATTERN = /^(pvals?|pvals?_adj|fdr|qval|padj)$/i;

const formatTableCellValue = (colName: string, val: unknown): unknown => {
  if (val === null || val === undefined || val === '') return val;
  if (
    typeof val === 'number' ||
    (typeof val === 'string' && /^-?\d+\.\d+$/.test(val.trim()))
  ) {
    const num = Number(val);
    if (!Number.isFinite(num)) return val;
    if (PVAL_COL_PATTERN.test(colName)) {
      if (num === 0) return '0';
      if (Math.abs(num) > 0 && Math.abs(num) < 0.0001) {
        return num.toExponential(2);
      }
      return String(Number(num.toFixed(4)));
    }
    const str = String(val);
    const dotIdx = str.indexOf('.');
    if (dotIdx !== -1 && str.length - dotIdx - 1 > 4) {
      return String(Number(num.toFixed(4)));
    }
  }
  return val;
};

const tableColumns = computed(() =>
  props.columns.map((col) => {
    const column: Record<string, unknown> = {
      title: col,
      dataIndex: col,
      key: col,
      sorter: (a: Record<string, unknown>, b: Record<string, unknown>) => {
        const va = a?.[col];
        const vb = b?.[col];
        const na = Number(va);
        const nb = Number(vb);
        if (
          va !== '' &&
          vb !== '' &&
          Number.isFinite(na) &&
          Number.isFinite(nb)
        ) {
          return na - nb;
        }
        return String(va ?? '').localeCompare(String(vb ?? ''), undefined, {
          numeric: true,
        });
      },
      customRender: ({ text }: { text: unknown }) =>
        formatTableCellValue(col, text),
    };
    if (col.toLowerCase() === 'cluster') {
      column.filters = Array.from(
        new Set(
          props.data
            .map((row) => row[col])
            .filter((value) => value !== undefined && value !== null),
        ),
      )
        .sort((left, right) =>
          String(left).localeCompare(String(right), undefined, {
            numeric: true,
          }),
        )
        .map((value) => ({ text: String(value), value: String(value) }));
      column.onFilter = (value: unknown, record: Record<string, unknown>) =>
        String(record[col]) === String(value);
    }
    return column;
  }),
);

const filteredData = computed(() => {
  const kw = props.searchKeyword.trim().toLowerCase();
  if (!kw) return props.data;
  return props.data.filter((row) =>
    Object.values(row).some(
      (val) =>
        val !== null &&
        val !== undefined &&
        String(val).toLowerCase().includes(kw),
    ),
  );
});

const tablePagination = computed(() => ({
  current: tableCurrentPage.value,
  pageSize: tablePageSize.value,
  pageSizeOptions: ['10', '20', '50', '100'],
  showSizeChanger: true,
  showTotal: (total: number) => `共 ${total} 条`,
  onChange: (page: number, pageSize: number) => {
    tableCurrentPage.value = page;
    tablePageSize.value = pageSize;
  },
  onShowSizeChange: (_current: number, size: number) => {
    tableCurrentPage.value = 1;
    tablePageSize.value = size;
  },
}));

const handleTableChange = (pagination: any) => {
  if (pagination?.current) tableCurrentPage.value = pagination.current;
  if (pagination?.pageSize) tablePageSize.value = pagination.pageSize;
};
</script>

<template>
  <div class="table-viewer">
    <Table
      :columns="tableColumns"
      :data-source="filteredData"
      :pagination="tablePagination"
      :scroll="tableScroll"
      size="small"
      bordered
      @change="handleTableChange"
    />
  </div>
</template>

<style scoped>
.table-viewer {
  width: 100%;
  max-width: 100%;
  overflow-x: auto;
}

.table-viewer :deep(.ant-table-wrapper) {
  min-width: 0;
}

.table-viewer :deep(.ant-table-cell) {
  white-space: nowrap;
}
</style>
