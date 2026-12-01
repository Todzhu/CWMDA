<template>
  <Page class="task-detail">
    <!-- 顶部返回 + 任务信息 -->
    <div class="header">
      <Button type="link" @click="router.back()">
        <Icon icon="lucide:arrow-left" />
        返回任务列表
      </Button>
    </div>

    <Spin :spinning="loading">
      <!-- 任务信息卡片 -->
      <Card v-if="task" class="info-card">
        <div class="info-header">
          <h2 class="info-title">
            <Icon icon="lucide:folder-open" class="folder-icon" />
            {{ task.task_name || `任务 #${task.id}` }}
          </h2>
          <Space>
            <Badge
              :status="statusConfig[task.status]?.color as any"
              :text="statusConfig[task.status]?.text"
            />
            <Popconfirm
              v-if="task.status === 'pending' || task.status === 'running'"
              title="确定要取消此任务吗？"
              ok-text="取消任务"
              cancel-text="继续运行"
              @confirm="handleCancelTask"
            >
              <Button size="small" danger :loading="cancelling">
                <Icon icon="lucide:stop-circle" />
                取消任务
              </Button>
            </Popconfirm>
          </Space>
        </div>
        <Descriptions :column="4" size="small" :items="descriptionItems" />
      </Card>

      <!-- 结果文件列表 -->
      <Card title="结果文件" class="files-card">
        <template #extra>
          <Space>
            <Button
              v-if="task?.status === 'completed' && files.length > 0"
              size="small"
              :loading="downloadingAll"
              @click="handleDownloadAll"
            >
              <Icon icon="lucide:archive" />
              打包下载
            </Button>
            <Button
              v-if="task?.status === 'completed' && files.length > 0"
              type="primary"
              size="small"
              :loading="savingToMyData"
              @click="handleSaveToMyData"
            >
              <Icon icon="lucide:save" />
              保存到我的数据
            </Button>
            <Segmented v-model:value="viewMode" :options="viewOptions" size="small" />
          </Space>
        </template>

        <Empty v-if="files.length === 0" description="暂无结果文件" />

        <!-- 网格视图 -->
        <div v-else-if="viewMode === 'grid'" class="file-grid">
          <div
            v-for="file in files"
            :key="file.name"
            class="file-card"
            @click="handlePreview(file)"
          >
            <!-- 图片缩略图 -->
            <div v-if="file.type === 'image'" class="file-preview">
              <img :src="blobUrls[file.name] || ''" :alt="file.name" />
            </div>
            <div v-else class="file-preview file-icon-wrapper">
              <Icon :icon="getFileIcon(file.type)" class="file-type-icon" />
            </div>
            <div class="file-info">
              <div class="file-name" :title="file.name">{{ file.name }}</div>
              <div class="file-size">{{ formatSize(file.size) }}</div>
            </div>
            <div class="file-actions" @click.stop>
              <Tooltip title="下载">
                <Button type="text" size="small" @click="handleDownload(file)">
                  <Icon icon="lucide:download" />
                </Button>
              </Tooltip>
            </div>
          </div>
        </div>

        <!-- 列表视图 -->
        <Table
          v-else
          :columns="fileColumns"
          :data-source="files"
          :pagination="false"
          row-key="name"
          size="small"
        >
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'name'">
              <Space>
                <Icon :icon="getFileIcon(record.type)" style="font-size: 18px" />
                <a @click="handlePreview(asTaskFile(record))">{{ record.name }}</a>
              </Space>
            </template>
            <template v-else-if="column.key === 'size'">
              {{ formatSize(record.size) }}
            </template>
            <template v-else-if="column.key === 'type'">
              <Tag :color="typeColors[record.type]">{{ typeLabels[record.type] }}</Tag>
            </template>
            <template v-else-if="column.key === 'action'">
              <Space>
                <Button
                  v-if="record.type === 'image'"
                  type="link"
                  size="small"
                  @click="handlePreview(asTaskFile(record))"
                >
                  预览
                </Button>
                <Button type="link" size="small" @click="handleDownload(asTaskFile(record))">
                  下载
                </Button>
              </Space>
            </template>
          </template>
        </Table>
      </Card>
    </Spin>

    <!-- 图片预览 -->
    <Image
      :src="previewSrc"
      :style="{ display: 'none' }"
      :preview="{
        visible: previewVisible,
        onVisibleChange: (v: boolean) => (previewVisible = v),
      }"
    />
  </Page>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import {
  Badge,
  Button,
  Card,
  Descriptions,
  Empty,
  Image,
  Popconfirm,
  Segmented,
  Space,
  Spin,
  Table,
  Tag,
  Tooltip,
  message,
} from 'antdv-next';
import type { DescriptionsItemType } from 'antdv-next';
import { Page } from '@vben/common-ui';
import { Icon } from '@iconify/vue';

import {
  cancelTask,
  downloadAllTaskFiles,
  getTaskFiles,
  getTaskFileUrl,
  getTaskStatus,
  saveTaskFilesToMyData,
  type TaskFile,
  type TaskStatusResponse,
} from '#/api/analysis-tools';
import { fetchAuthenticatedBlob } from '#/api/request';
import { formatDateTime, formatFileSize, triggerBlobDownload } from '#/shared';

const route = useRoute();
const router = useRouter();

/** 统一走 requestClient 加载受鉴权保护的文件 blob */
const authFetch = async (url: string): Promise<Blob> => {
  return fetchAuthenticatedBlob(url);
};

const loading = ref(true);
const task = ref<TaskStatusResponse | null>(null);
const files = ref<TaskFile[]>([]);
const viewMode = ref<'grid' | 'list'>('grid');
const previewVisible = ref(false);
const previewSrc = ref('');
const blobUrls = ref<Record<string, string>>({});

const viewOptions = [
  { label: '网格', value: 'grid' },
  { label: '列表', value: 'list' },
];

const statusConfig: Record<string, { color: string; text: string }> = {
  pending: { color: 'default', text: '等待中' },
  running: { color: 'processing', text: '运行中' },
  completed: { color: 'success', text: '已完成' },
  failed: { color: 'error', text: '失败' },
  cancelling: { color: 'warning', text: '取消中' },
  cancelled: { color: 'warning', text: '已取消' },
};

const cancelling = ref(false);
const savingToMyData = ref(false);
const downloadingAll = ref(false);

let viewVersion = 0;
let refreshVersion = 0;
let pollTimer: ReturnType<typeof setTimeout> | undefined;

function clearFiles() {
  files.value = [];
  previewVisible.value = false;
  previewSrc.value = '';
  Object.values(blobUrls.value).forEach((url) => URL.revokeObjectURL(url));
  blobUrls.value = {};
}

function stopPolling() {
  clearTimeout(pollTimer);
  pollTimer = undefined;
}

const isActive = (status?: TaskStatusResponse['status']) =>
  status === 'pending' || status === 'running' || status === 'cancelling';

async function refreshTask(id: number, version: number, refreshFiles = false) {
  const request = ++refreshVersion;
  const current = () => version === viewVersion && request === refreshVersion;
  let needsFiles = refreshFiles;
  stopPolling();
  try {
    const updated = await getTaskStatus(id);
    if (!current()) return;
    if (updated.id !== id) throw new Error('任务详情与请求不匹配');
    const reachedTerminal = isActive(task.value?.status) && !isActive(updated.status);
    task.value = updated;
    needsFiles ||= reachedTerminal;
    if (needsFiles) {
      clearFiles();
      const result = await getTaskFiles(id);
      if (!current()) return;
      files.value = result;
      needsFiles = false;
      for (const file of result) {
        if (file.type === 'image') void loadBlobUrl(id, version, file.name);
      }
    }
  } catch {
    if (current()) message.error('获取任务信息失败');
  } finally {
    if (current()) {
      loading.value = false;
      if (task.value && (isActive(task.value.status) || needsFiles)) {
        pollTimer = setTimeout(() => void refreshTask(id, version, needsFiles), 3000);
      }
    }
  }
}

const handleCancelTask = async () => {
  if (!task.value || cancelling.value) return;
  const { id } = task.value;
  const version = viewVersion;
  cancelling.value = true;
  try {
    const result = await cancelTask(id);
    if (version !== viewVersion || !task.value) return;
    task.value.status = result.status;
    message.success(result.status === 'cancelled' ? '任务已取消' : '取消请求已提交');
    await refreshTask(id, version, !isActive(result.status));
  } catch (e: any) {
    if (version === viewVersion) message.error(e?.msg || e?.detail || '取消任务失败');
  } finally {
    if (version === viewVersion) cancelling.value = false;
  }
};

const handleSaveToMyData = async () => {
  if (!task.value) return;
  const version = viewVersion;
  savingToMyData.value = true;
  try {
    const res = await saveTaskFilesToMyData(task.value.id);
    if (version === viewVersion) message.success(`已保存到我的数据「${res.folder_name}」（${res.saved_count} 个文件）`);
  } catch (e: any) {
    if (version === viewVersion) message.error(e?.msg || e?.detail || '保存到我的数据失败');
  } finally {
    if (version === viewVersion) savingToMyData.value = false;
  }
};

const typeLabels: Record<string, string> = {
  image: '图片',
  table: '表格',
  pdf: 'PDF',
  binary: '二进制',
};

const typeColors: Record<string, string> = {
  image: 'green',
  table: 'blue',
  pdf: 'orange',
  binary: 'default',
};

const fileColumns = [
  { title: '文件名', key: 'name', dataIndex: 'name' },
  { title: '大小', key: 'size', dataIndex: 'size', width: 120 },
  { title: '类型', key: 'type', dataIndex: 'type', width: 100 },
  { title: '操作', key: 'action', width: 150 },
];

const getFileIcon = (type: string) => {
  switch (type) {
    case 'image': return 'lucide:file-image';
    case 'table': return 'lucide:file-spreadsheet';
    case 'pdf': return 'lucide:file-text';
    default: return 'lucide:file';
  }
};

const formatSize = (bytes: number) => formatFileSize(bytes);

const formatTime = (time: null | string) =>
  formatDateTime(time, { assumeUtc: true });

const handleDownloadAll = async () => {
  if (!task.value) return;
  const { id } = task.value;
  const version = viewVersion;
  downloadingAll.value = true;
  try {
    const zipBlob = await downloadAllTaskFiles(id);
    if (version !== viewVersion) return;
    triggerBlobDownload(zipBlob, `task_${id}_results.zip`);
    message.success('结果打包下载完成');
  } catch (e: any) {
    if (version === viewVersion) message.error(e?.msg || e?.detail || '打包下载失败，请单独下载文件');
  } finally {
    if (version === viewVersion) downloadingAll.value = false;
  }
};

const descriptionItems = computed<DescriptionsItemType[]>(() => [
  { key: 'tool', label: '工具', children: task.value?.tool_name || '未知' },
  { key: 'created', label: '创建时间', children: formatTime(task.value?.created_at ?? null) },
  { key: 'completed', label: '完成时间', children: formatTime(task.value?.completed_at ?? null) },
  { key: 'files', label: '文件数', children: `${files.value.length} 个` },
]);

const asTaskFile = (file: unknown) => file as TaskFile;

const handlePreview = async (file: TaskFile) => {
  if (!task.value) return;
  if (file.type !== 'image') {
    await handleDownload(file);
    return;
  }
  const version = viewVersion;
  await loadBlobUrl(task.value.id, version, file.name);
  const url = blobUrls.value[file.name];
  if (version !== viewVersion || !url) return;
  previewSrc.value = url;
  previewVisible.value = true;
};

const handleDownload = async (file: TaskFile) => {
  if (!task.value) return;
  const version = viewVersion;
  try {
    const blob = await authFetch(getTaskFileUrl(task.value.id, file.name));
    if (version === viewVersion) triggerBlobDownload(blob, file.name);
  } catch {
    if (version === viewVersion) message.error('下载失败');
  }
};

async function loadBlobUrl(id: number, version: number, filename: string) {
  if (blobUrls.value[filename]) return;
  const listedFiles = files.value;
  try {
    const blob = await authFetch(getTaskFileUrl(id, filename));
    if (version === viewVersion && files.value === listedFiles && !blobUrls.value[filename]) {
      blobUrls.value[filename] = URL.createObjectURL(blob);
    }
  } catch (error) {
    if (version === viewVersion) console.error('加载任务图片失败', filename, error);
  }
}

watch(() => route.params.taskId, (rawId, _, onCleanup) => {
  const version = ++viewVersion;
  const id = Number(rawId);
  task.value = null;
  cancelling.value = false;
  savingToMyData.value = false;
  downloadingAll.value = false;
  loading.value = Number.isSafeInteger(id) && id > 0;
  onCleanup(() => {
    ++viewVersion;
    stopPolling();
    clearFiles();
  });
  if (loading.value) void refreshTask(id, version, true);
}, { immediate: true, flush: 'sync' });
</script>

<style scoped>
.task-detail {
  padding: 24px;
  background: var(--workbench-bg-layout);
}

.header {
  margin-bottom: 16px;
}

.info-card {
  margin-bottom: 16px;
  border-radius: 12px;
}

.info-header {
  display: flex;
  gap: 16px;
  align-items: center;
  margin-bottom: 16px;
}

.info-title {
  display: flex;
  gap: 8px;
  align-items: center;
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--workbench-text);
}

.folder-icon {
  font-size: 24px;
  color: hsl(var(--primary));
}

.files-card {
  border-radius: var(--radius-card);
}

/* 网格视图 */
.file-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 16px;
}

.file-card {
  overflow: hidden;
  cursor: pointer;
  background: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
  transition:
    border-color 0.2s var(--ease-workbench),
    background-color 0.2s var(--ease-workbench);
}

.file-card:hover {
  background: var(--workbench-surface-hover);
  border-color: hsl(var(--primary));
}

.file-preview {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 140px;
  overflow: hidden;
  background: var(--workbench-surface-subtle);
}

.file-preview img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.file-icon-wrapper {
  background: var(--workbench-surface-subtle);
}

.file-type-icon {
  font-size: 48px;
  color: var(--workbench-text-muted);
}

.file-info {
  padding: 8px 12px 4px;
}

.file-name {
  overflow: hidden;
  font-size: 13px;
  font-weight: 500;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-size {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
}

.file-actions {
  display: flex;
  justify-content: flex-end;
  padding: 0 8px 8px;
}
</style>
