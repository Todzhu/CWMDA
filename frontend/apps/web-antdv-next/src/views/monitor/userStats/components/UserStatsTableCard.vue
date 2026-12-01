<script lang="ts" setup>
import type { UserStatsUserItem } from '#/api';

import { computed } from 'vue';

import { Card, InputSearch, Table, Tag } from 'antdv-next';

import { formatDateTime } from '#/shared';

const props = defineProps<{
  days: number;
  keyword: string;
  loading: boolean;
  page: number;
  pageSize: number;
  total: number;
  users: UserStatsUserItem[];
}>();

const emit = defineEmits<{
  (e: 'pageChange', page: number, pageSize: number): void;
  (e: 'search', keyword: string): void;
  (e: 'update:keyword', value: string): void;
}>();

// 后端分页表格不附带误导性的单页客户端 sorter
const columns = [
  {
    dataIndex: 'username',
    fixed: 'left' as const,
    title: '用户名',
    width: 140,
  },
  { dataIndex: 'nickname', title: '昵称', width: 140 },
  { dataIndex: 'status', title: '状态', width: 90 },
  { dataIndex: 'login_count', title: '登录次数', width: 105 },
  { dataIndex: 'operation_count', title: '操作次数', width: 105 },
  { dataIndex: 'analysis_task_count', title: '分析任务', width: 105 },
  { dataIndex: 'report_count', title: '报账报告', width: 105 },
  { dataIndex: 'sc_pipeline_count', title: '单细胞', width: 100 },
  { dataIndex: 'file_count', title: '文件数', width: 95 },
  { dataIndex: 'storage_text', title: '存储占用', width: 125 },
  { dataIndex: 'last_login_time', title: '最后登录', width: 175 },
  { dataIndex: 'last_active_time', title: '最近活跃', width: 175 },
];

const tablePagination = computed(() => ({
  current: props.page,
  pageSize: props.pageSize,
  showSizeChanger: true,
  showTotal: (total: number) => `共 ${total} 条`,
  total: props.total,
}));

const handleTableChange = (pagination: any) => {
  const nextPage = pagination?.current || 1;
  const nextSize = pagination?.pageSize || 20;
  if (nextPage !== props.page || nextSize !== props.pageSize) {
    emit('pageChange', nextPage, nextSize);
  }
};
</script>

<template>
  <Card :title="`用户使用明细（近 ${days} 天）`" class="users-card">
    <template #extra>
      <InputSearch
        :value="keyword"
        allow-clear
        class="user-search"
        placeholder="搜索用户名或昵称"
        @search="(val) => emit('search', val)"
        @update:value="(val) => emit('update:keyword', val)"
      />
    </template>
    <Table
      :columns="columns"
      :data-source="users"
      :loading="loading"
      :pagination="tablePagination"
      :scroll="{ x: 1480 }"
      row-key="user_id"
      size="small"
      @change="handleTableChange"
    >
      <template #bodyCell="{ column, record }">
        <template v-if="column.dataIndex === 'status'">
          <Tag :color="record.status === 1 ? 'success' : 'default'">
            {{ record.status === 1 ? '正常' : '停用' }}
          </Tag>
        </template>
        <template v-else-if="column.dataIndex === 'last_login_time'">
          {{ formatDateTime(record.last_login_time) }}
        </template>
        <template v-else-if="column.dataIndex === 'last_active_time'">
          {{ formatDateTime(record.last_active_time) }}
        </template>
      </template>
    </Table>
  </Card>
</template>

<style scoped>
.users-card {
  min-height: 0;
}

.user-search {
  width: 240px;
}

@media (max-width: 768px) {
  .user-search {
    width: 100%;
  }
}
</style>
