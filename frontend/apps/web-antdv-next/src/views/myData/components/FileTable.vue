<script setup lang="ts">
import type {
  ColumnType,
  Key,
  TableRowSelection,
} from 'antdv-next/dist/table/interface';

import type { FileItem } from '../types';

import { computed } from 'vue';

import { IconifyIcon } from '@vben/icons';

import { Dropdown, Menu, Table, Tooltip } from 'antdv-next';

import {
  compareFileTimestamp,
  getMyDataFileIcon,
  getMyDataIconColor,
} from '../utils';

interface Props {
  files: FileItem[];
  loading?: boolean;
  selectedKeys?: string[];
}

const props = withDefaults(defineProps<Props>(), {
  loading: false,
  selectedKeys: () => [],
});

const emit = defineEmits([
  'selection-change',
  'download',
  'delete',
  'enter',
  'rename',
  'move',
  'preview',
]);

const columns: ColumnType[] = [
  {
    title: '名称',
    dataIndex: 'name',
    key: 'name',
    sorter: (a, b) => String(a.name ?? '').localeCompare(String(b.name ?? '')),
    width: '40%',
  },
  {
    title: '大小',
    dataIndex: 'size',
    key: 'size',
    sorter: (a, b) => Number(a.rawSize ?? -1) - Number(b.rawSize ?? -1),
    width: '20%',
  },
  {
    title: '修改时间',
    dataIndex: 'updateTime',
    key: 'updateTime',
    sorter: (a, b) => compareFileTimestamp(a as FileItem, b as FileItem),
    width: '25%',
  },
  {
    title: '操作',
    key: 'action',
    width: '15%',
    align: 'center',
  },
];

const rowSelection = computed<TableRowSelection>(() => ({
  selectedRowKeys: props.selectedKeys,
  onChange: (_selectedRowKeys: Key[], selectedRows) => {
    emit('selection-change', selectedRows as FileItem[]);
  },
}));
</script>

<template>
  <Table
    :columns="columns"
    :data-source="files"
    :loading="loading"
    :row-selection="rowSelection"
    :scroll="{ x: 1000 }"
    :pagination="{ pageSize: 10 }"
    row-key="id"
  >
    <template #bodyCell="{ column, record }">
      <template v-if="column.key === 'name'">
        <div
          class="flex cursor-pointer items-center gap-2 transition-colors hover:text-blue-500"
          @click="
            record.type === 'folder'
              ? emit('enter', record)
              : emit('preview', record)
          "
        >
          <IconifyIcon
            :icon="getMyDataFileIcon(record as FileItem)"
            class="text-lg"
            :style="{ color: getMyDataIconColor(record as FileItem) }"
          />
          <span class="font-medium">{{ record.name }}</span>
        </div>
      </template>

      <template v-if="column.key === 'action'">
        <div class="flex items-center justify-center gap-1">
          <Tooltip title="下载">
            <div
              class="text-muted-foreground hover:bg-muted hover:text-primary flex h-8 w-8 cursor-pointer items-center justify-center rounded-full transition-colors"
              @click.stop="emit('download', record)"
            >
              <IconifyIcon icon="lucide:download" class="text-base" />
            </div>
          </Tooltip>

          <Tooltip title="删除">
            <div
              class="text-muted-foreground hover:bg-destructive/10 hover:text-destructive flex h-8 w-8 cursor-pointer items-center justify-center rounded-full transition-colors"
              @click.stop="emit('delete', record)"
            >
              <IconifyIcon icon="lucide:trash-2" class="text-base" />
            </div>
          </Tooltip>

          <Dropdown :trigger="['click']">
            <div
              class="text-muted-foreground hover:bg-muted hover:text-foreground flex h-8 w-8 cursor-pointer items-center justify-center rounded-full transition-colors"
              @click.stop
            >
              <IconifyIcon icon="lucide:more-horizontal" class="text-base" />
            </div>
            <template #popupRender>
              <Menu>
                <Menu.Item
                  @click="
                    record.type === 'folder'
                      ? emit('enter', record)
                      : emit('preview', record)
                  "
                >
                  <div class="flex min-w-[100px] items-center gap-2">
                    <IconifyIcon
                      :icon="
                        record.type === 'folder'
                          ? 'lucide:folder-open'
                          : 'lucide:eye'
                      "
                    />
                    {{ record.type === 'folder' ? '打开' : '预览' }}
                  </div>
                </Menu.Item>
                <Menu.Item @click="emit('download', record)">
                  <div class="flex items-center gap-2">
                    <IconifyIcon icon="lucide:download" /> 下载
                  </div>
                </Menu.Item>
                <Menu.Divider />
                <Menu.Item @click="emit('rename', record)">
                  <div class="flex items-center gap-2">
                    <IconifyIcon icon="lucide:pencil" /> 重命名
                  </div>
                </Menu.Item>
                <Menu.Item @click="emit('move', record)">
                  <div class="flex items-center gap-2">
                    <IconifyIcon icon="lucide:folder-input" /> 移动到
                  </div>
                </Menu.Item>
                <Menu.Divider />
                <Menu.Item danger @click="emit('delete', record)">
                  <div class="flex items-center gap-2">
                    <IconifyIcon icon="lucide:trash-2" /> 删除
                  </div>
                </Menu.Item>
              </Menu>
            </template>
          </Dropdown>
        </div>
      </template>
    </template>
  </Table>
</template>
