<script lang="ts" setup>
import type { InputFileItem } from './types';

import { Button, Input, Popconfirm, Switch, Table } from 'antdv-next';

const props = defineProps<{
  inputFiles: InputFileItem[];
}>();

const emit = defineEmits<{
  (e: 'add'): void;
  (e: 'remove', index: number): void;
}>();

const inputColumns = [
  {
    title: '序号',
    dataIndex: 'index',
    width: 50,
    align: 'center' as const,
    customRender: ({ index }: { index: number }) => index + 1,
  },
  { title: 'Key', dataIndex: 'key', width: 100 },
  { title: '标签', dataIndex: 'label', width: 120 },
  { title: '必填', dataIndex: 'required', width: 60 },
  { title: '扩展名', dataIndex: 'extensions' },
  { title: '操作', dataIndex: 'action', width: 60 },
];
</script>

<template>
  <div>
    <div class="tab-actions">
      <Button type="primary" size="small" @click="emit('add')">
        + 添加文件
      </Button>
    </div>
    <Table
      :columns="inputColumns"
      :data-source="props.inputFiles"
      :pagination="false"
      size="small"
    >
      <template #bodyCell="{ column, record, index }">
        <template v-if="column.dataIndex === 'key'">
          <Input v-model:value="record.key" size="small" />
        </template>
        <template v-else-if="column.dataIndex === 'label'">
          <Input v-model:value="record.label" size="small" />
        </template>
        <template v-else-if="column.dataIndex === 'required'">
          <Switch v-model:checked="record.required" size="small" />
        </template>
        <template v-else-if="column.dataIndex === 'extensions'">
          <Input
            v-model:value="record.extensions"
            size="small"
            placeholder=".txt, .csv"
          />
        </template>
        <template v-else-if="column.dataIndex === 'action'">
          <Popconfirm title="确定删除?" @confirm="emit('remove', index)">
            <Button type="link" danger size="small">删除</Button>
          </Popconfirm>
        </template>
      </template>
    </Table>
  </div>
</template>

<style scoped>
.tab-actions {
  margin-bottom: 12px;
}
</style>
