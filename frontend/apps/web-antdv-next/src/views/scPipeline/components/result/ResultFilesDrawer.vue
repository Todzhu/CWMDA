<script lang="ts" setup>
import type { PipelineResultFile } from '#/api/sc-pipeline';

import { computed, ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import {
  Button,
  Drawer,
  Empty,
  Input,
  message,
  Space,
  Table,
  Tag,
} from 'antdv-next';

import { listPipelineResultFilesApi } from '#/api/sc-pipeline';
import { formatFileSize } from '#/shared';

import { downloadPipelineFile } from '../../composables/downloadPipelineFile';

interface FileBrowserItem {
  file?: PipelineResultFile;
  id: string;
  key: string;
  kind?: string;
  modified_at?: string;
  name: string;
  path: string;
  size?: number;
  type: 'file' | 'folder';
}

const props = defineProps<{
  open: boolean;
  pipelineId?: number | string;
}>();

const emit = defineEmits<{
  (e: 'preview', url: string, name: string): void;
  (e: 'update:open', value: boolean): void;
}>();

const fileBrowserLoading = ref(false);
const fileSearchKeyword = ref('');
const pipelineFiles = ref<PipelineResultFile[]>([]);
const currentResultDirectory = ref('');
const drawerWidth = 'min(980px, 96vw)';

const fileBrowserColumns: any[] = [
  { dataIndex: 'name', key: 'name', title: '名称', width: '48%' },
  { dataIndex: 'size', key: 'size', title: '大小', width: '14%' },
  { dataIndex: 'modified_at', key: 'modified_at', title: '修改时间', width: '22%' },
  { key: 'action', title: '操作', width: '16%', align: 'center' },
];

const normalizeResultDirectory = (path?: string) =>
  String(path || '').replace(/^\/+|\/+$/g, '');

const filteredPipelineFiles = computed(() => {
  const keyword = fileSearchKeyword.value.trim().toLowerCase();
  if (!keyword) return pipelineFiles.value;
  return pipelineFiles.value.filter((file) =>
    [file.name, file.path, file.directory, file.kind].some((value) =>
      String(value || '')
        .toLowerCase()
        .includes(keyword),
    ),
  );
});

const fileBrowserRows = computed<FileBrowserItem[]>(() => {
  const keyword = fileSearchKeyword.value.trim();
  if (keyword) {
    return filteredPipelineFiles.value
      .map((file) => ({
        file,
        id: `file:${file.path}`,
        key: `file:${file.path}`,
        kind: file.kind,
        modified_at: file.modified_at,
        name: file.name,
        path: file.path,
        size: file.size,
        type: 'file' as const,
      }))
      .sort((a, b) => a.path.localeCompare(b.path, undefined, { numeric: true }));
  }

  const currentDirectory = normalizeResultDirectory(
    currentResultDirectory.value,
  );
  const currentPrefix = currentDirectory ? `${currentDirectory}/` : '';
  const rows: FileBrowserItem[] = [];
  const folderMap = new Map<string, FileBrowserItem>();

  for (const file of pipelineFiles.value) {
    if (currentDirectory && !file.path.startsWith(currentPrefix)) continue;
    const relativePath = currentDirectory
      ? file.path.slice(currentPrefix.length)
      : file.path;
    const pathParts = relativePath.split('/').filter(Boolean);
    if (pathParts.length === 0) continue;

    if (pathParts.length === 1) {
      rows.push({
        file,
        id: `file:${file.path}`,
        key: `file:${file.path}`,
        kind: file.kind,
        modified_at: file.modified_at,
        name: file.name,
        path: file.path,
        size: file.size,
        type: 'file',
      });
      continue;
    }

    const folderName = pathParts[0] || '';
    const folderPath = currentDirectory
      ? `${currentDirectory}/${folderName}`
      : folderName;
    if (!folderMap.has(folderPath)) {
      const folder: FileBrowserItem = {
        id: `folder:${folderPath}`,
        key: `folder:${folderPath}`,
        name: folderName,
        path: folderPath,
        type: 'folder',
      };
      folderMap.set(folderPath, folder);
      rows.push(folder);
    }
  }

  return rows.sort((a, b) => {
    if (a.type !== b.type) return a.type === 'folder' ? -1 : 1;
    return a.name.localeCompare(b.name, undefined, { numeric: true });
  });
});

const fileBrowserBreadcrumbs = computed(() => {
  const parts = normalizeResultDirectory(currentResultDirectory.value)
    .split('/')
    .filter(Boolean);
  const breadcrumbs: Array<{ name: string; path: string }> = [
    { name: '全部结果文件', path: '' },
  ];
  let path = '';
  for (const part of parts) {
    path = path ? `${path}/${part}` : part;
    breadcrumbs.push({ name: part, path });
  }
  return breadcrumbs;
});

const fileKindLabel = (kind?: string) => {
  const labels: Record<string, string> = {
    h5ad: 'H5AD',
    html: 'HTML',
    image: '图片',
    pdf: 'PDF',
    rds: 'RDS',
    table: '表格',
  };
  return labels[kind || ''] || (kind || '文件').toUpperCase();
};

const fileKindColor = (kind?: string) => {
  const colors: Record<string, string> = {
    h5ad: 'purple',
    html: 'blue',
    image: 'green',
    pdf: 'red',
    rds: 'cyan',
    table: 'gold',
  };
  return colors[kind || ''] || 'default';
};

const fileBrowserIcon = (item: any) => {
  if (item.type === 'folder') return 'lucide:folder';
  const kind = item.kind;
  if (kind === 'image') return 'lucide:file-image';
  if (kind === 'html' || kind === 'pdf') return 'lucide:file-text';
  if (kind === 'table') return 'lucide:file-spreadsheet';
  if (kind === 'h5ad' || kind === 'rds') return 'lucide:database';
  return 'lucide:file';
};

const fileBrowserIconColor = (item: any) => {
  if (item.type === 'folder') return '#faad14';
  if (item.kind === 'image' || item.kind === 'pdf') return '#ff4d4f';
  if (item.kind === 'table') return '#52c41a';
  if (item.kind === 'html') return '#1890ff';
  if (item.kind === 'h5ad' || item.kind === 'rds') return '#722ed1';
  return 'var(--workbench-text-muted)';
};

const loadPipelineFiles = async () => {
  if (!props.pipelineId) {
    message.warning('未找到分析项目 ID，无法查看文件');
    return;
  }
  fileBrowserLoading.value = true;
  try {
    const data = await listPipelineResultFilesApi(props.pipelineId);
    pipelineFiles.value = data.files || [];
  } catch (error: any) {
    message.error(error?.message || error?.msg || '文件列表加载失败');
  } finally {
    fileBrowserLoading.value = false;
  }
};

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      currentResultDirectory.value = '';
      fileSearchKeyword.value = '';
      void loadPipelineFiles();
    }
  },
);

const enterResultFolder = (item: any) => {
  if (item.type !== 'folder') return;
  currentResultDirectory.value = item.path;
  fileSearchKeyword.value = '';
};

const openFilePreview = (item: any) => {
  if (item.type === 'folder') {
    enterResultFolder(item);
    return;
  }
  if (item.file?.preview_url) {
    emit('update:open', false);
    emit('preview', item.file.preview_url, item.name);
  }
};

const saveFile = async (url: string, name: string) => {
  try {
    await downloadPipelineFile(url, name);
  } catch (error: any) {
    message.error(error?.message || error?.msg || '文件下载失败');
  }
};

const jumpToResultDirectory = (path: string) => {
  currentResultDirectory.value = normalizeResultDirectory(path);
  fileSearchKeyword.value = '';
};

const goToParentResultDirectory = () => {
  const parts = normalizeResultDirectory(currentResultDirectory.value)
    .split('/')
    .filter(Boolean);
  parts.pop();
  currentResultDirectory.value = parts.join('/');
};
</script>

<template>
  <Drawer
    :open="open"
    title="全部结果文件"
    placement="right"
    :width="drawerWidth"
    destroy-on-close
    class="file-browser-drawer"
    @update:open="(val) => emit('update:open', val)"
  >
    <div class="file-browser">
      <div class="file-browser-toolbar">
        <Input
          v-model:value="fileSearchKeyword"
          allow-clear
          placeholder="搜索文件名或目录"
        >
          <template #prefix>
            <Icon icon="lucide:search" />
          </template>
        </Input>
        <Space>
          <Tag color="blue">{{ filteredPipelineFiles.length }} 个文件</Tag>
          <Button
            size="small"
            :loading="fileBrowserLoading"
            @click="loadPipelineFiles"
          >
            <Icon icon="lucide:rotate-cw" />
            刷新
          </Button>
        </Space>
      </div>
      <div class="file-browser-nav">
        <Button
          size="small"
          :disabled="!currentResultDirectory"
          @click="goToParentResultDirectory"
        >
          <Icon icon="lucide:arrow-left" />
          返回上级
        </Button>
        <div class="file-browser-breadcrumbs">
          <button
            v-for="(item, index) in fileBrowserBreadcrumbs"
            :key="item.path || 'root'"
            class="file-browser-breadcrumb"
            :class="{ active: index === fileBrowserBreadcrumbs.length - 1 }"
            type="button"
            @click="jumpToResultDirectory(item.path)"
          >
            {{ item.name }}
          </button>
        </div>
      </div>
      <div class="file-table-panel">
        <div
          v-if="fileBrowserLoading && !fileBrowserRows.length"
          class="file-table-empty"
        >
          加载中...
        </div>
        <Empty
          v-else-if="!fileBrowserRows.length"
          description="暂无文件"
          class="file-table-empty"
        />
        <Table
          v-else
          class="file-browser-table"
          row-key="key"
          size="small"
          :columns="fileBrowserColumns"
          :data-source="fileBrowserRows"
          :loading="fileBrowserLoading"
          :pagination="false"
          :scroll="{ x: 820, y: 'calc(100vh - 300px)' }"
        >
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'name'">
              <div
                class="file-browser-name-cell"
                @click="
                  record.type === 'folder'
                    ? enterResultFolder(record)
                    : openFilePreview(record)
                "
              >
                <Icon
                  :icon="fileBrowserIcon(record)"
                  class="file-browser-row-icon"
                  :style="{ color: fileBrowserIconColor(record) }"
                />
                <div class="file-browser-name-copy">
                  <div class="file-browser-row-name">
                    <span>{{ record.name }}</span>
                    <Tag
                      v-if="record.type === 'file' && record.kind"
                      :color="fileKindColor(record.kind)"
                    >
                      {{ fileKindLabel(record.kind) }}
                    </Tag>
                  </div>
                  <div
                    v-if="fileSearchKeyword && record.type === 'file'"
                    class="file-browser-row-path"
                  >
                    {{ record.path }}
                  </div>
                </div>
              </div>
            </template>
            <template v-else-if="column.key === 'size'">
              <span>{{
                record.type === 'folder' ? '-' : formatFileSize(record.size)
              }}</span>
            </template>
            <template v-else-if="column.key === 'modified_at'">
              <span>{{ record.modified_at || '-' }}</span>
            </template>
            <template v-else-if="column.key === 'action'">
              <Space :size="4">
                <Button
                  v-if="record.type === 'folder'"
                  size="small"
                  type="link"
                  @click.stop="enterResultFolder(record)"
                >
                  打开
                </Button>
                <Button
                  v-if="record.type === 'file' && record.file?.preview_url"
                  size="small"
                  type="link"
                  @click="openFilePreview(record)"
                >
                  预览
                </Button>
                <Button
                  v-if="record.type === 'file'"
                  size="small"
                  type="link"
                  @click="
                    record.file && saveFile(record.file.download_url, record.name)
                  "
                >
                  下载
                </Button>
              </Space>
            </template>
          </template>
        </Table>
      </div>
    </div>
  </Drawer>
</template>

<style scoped>
.file-browser {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.file-browser-toolbar {
  display: grid;
  grid-template-columns: minmax(220px, 420px) auto;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
}

.file-browser-nav {
  display: flex;
  gap: 10px;
  align-items: center;
  min-width: 0;
  padding: 2px 0;
}

.file-browser-breadcrumbs {
  display: flex;
  gap: 4px;
  align-items: center;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
}

.file-browser-breadcrumb {
  max-width: 180px;
  padding: 0;
  overflow: hidden;
  color: var(--workbench-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  background: transparent;
  border: 0;
}

.file-browser-breadcrumb::after {
  margin-left: 4px;
  color: var(--workbench-text-muted);
  content: '>';
}

.file-browser-breadcrumb:last-child::after {
  content: '';
}

.file-browser-breadcrumb.active {
  font-weight: 600;
  color: var(--workbench-text);
  cursor: default;
}

.file-table-panel {
  min-height: 360px;
  overflow: hidden;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.file-table-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 280px;
  color: var(--workbench-text-muted);
}

.file-browser-table :deep(.ant-table-thead > tr > th) {
  font-weight: 600;
  background-color: var(--workbench-surface-subtle);
}

.file-browser-name-cell {
  display: flex;
  gap: 10px;
  align-items: center;
  min-width: 0;
  cursor: pointer;
}

.file-browser-name-cell:hover {
  color: hsl(var(--primary));
}

.file-browser-row-icon {
  flex: 0 0 auto;
  font-size: 18px;
}

.file-browser-name-copy {
  min-width: 0;
}

.file-browser-row-name {
  display: flex;
  gap: 8px;
  align-items: center;
  min-width: 0;
  font-weight: 500;
}

.file-browser-row-name > span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-browser-row-path {
  max-width: 520px;
  margin-top: 2px;
  overflow: hidden;
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--workbench-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
