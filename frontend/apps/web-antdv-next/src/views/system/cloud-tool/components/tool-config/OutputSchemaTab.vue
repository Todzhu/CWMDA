<script lang="ts" setup>
import type { OutputItem } from './types';

import {
  Button,
  Input,
  Popconfirm,
  Select,
  SelectOption,
  Switch,
  Table,
} from 'antdv-next';

const props = defineProps<{
  outputItems: OutputItem[];
}>();

const emit = defineEmits<{
  (e: 'add'): void;
  (e: 'remove', index: number): void;
}>();

const outputColumns = [
  {
    title: '序号',
    dataIndex: 'index',
    width: 50,
    align: 'center' as const,
    customRender: ({ index }: { index: number }) => index + 1,
  },
  { title: 'Key', dataIndex: 'key', width: 80 },
  { title: '路径', dataIndex: 'path' },
  { title: '类型', dataIndex: 'type', width: 80 },
  { title: '标题', dataIndex: 'title', width: 100 },
  {
    title: '展示',
    dataIndex: 'visible',
    width: 64,
    align: 'center' as const,
  },
  { title: '操作', dataIndex: 'action', width: 60 },
];

const handleVisibleChange = (record: OutputItem, checked: unknown) => {
  record.visible = Boolean(checked) ? undefined : false;
};
</script>

<template>
  <div>
    <div class="tab-actions">
      <Button type="primary" size="small" @click="emit('add')">
        + 添加输出
      </Button>
    </div>
    <Table
      :columns="outputColumns"
      :data-source="props.outputItems"
      :pagination="false"
      size="small"
    >
      <template #bodyCell="{ column, record, index }">
        <template v-if="column.dataIndex === 'key'">
          <Input v-model:value="record.key" size="small" />
        </template>
        <template v-else-if="column.dataIndex === 'path'">
          <Input
            v-model:value="record.path"
            size="small"
            placeholder="result/plot.json"
          />
        </template>
        <template v-else-if="column.dataIndex === 'type'">
          <Select
            v-model:value="record.type"
            size="small"
            style="width: 100%"
          >
            <SelectOption value="echarts">ECharts</SelectOption>
            <SelectOption value="image">Image (图片)</SelectOption>
            <SelectOption value="table">Table</SelectOption>
            <SelectOption value="download">Download</SelectOption>
            <SelectOption value="pdf">PDF</SelectOption>
          </Select>
        </template>
        <template v-else-if="column.dataIndex === 'title'">
          <Input v-model:value="record.title" size="small" />
        </template>
        <template v-else-if="column.dataIndex === 'visible'">
          <Switch
            :checked="record.visible !== false"
            size="small"
            @change="(val) => handleVisibleChange(record as OutputItem, val)"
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
