<script setup lang="ts">
import type { StorageUsage } from '#/api/my-data';

import type { FileItem, MyDataUploadProgress } from './types';

import { computed, onMounted, ref } from 'vue';

import { Page } from '@vben/common-ui';
import { IconifyIcon } from '@vben/icons';

import { Breadcrumb, message, Modal, Progress } from 'antdv-next';

import {
  batchDeleteMyDataFiles,
  createMyDataFolder,
  deleteMyDataFile,
  downloadMyDataFile,
  getMyDataFiles,
  getMyDataFolders,
  getStorageUsage,
  moveMyDataFile,
  renameMyDataFile,
  uploadMyDataFile,
} from '#/api/my-data';
import { formatFileSize, triggerBlobDownload } from '#/shared';

import FileGrid from './components/FileGrid.vue';
import FilePreviewModal from './components/FilePreviewModal.vue';
import FileTable from './components/FileTable.vue';
import FileToolbar from './components/FileToolbar.vue';
import FileUploadModal from './components/FileUploadModal.vue';
import MoveModal from './components/MoveModal.vue';
import NewFolderModal from './components/NewFolderModal.vue';
import RenameModal from './components/RenameModal.vue';
import { transformApiFileItem } from './utils';

// State
const loading = ref(false);
const currentFolderId = ref<null | number>(null);
const breadcrumbs = ref<{ id: null | number; name: string }[]>([
  { id: null, name: '我的数据' },
]);
const searchKeyword = ref('');
const allFiles = ref<FileItem[]>([]);
const allFolders = ref<FileItem[]>([]);
const storageUsage = ref<null | StorageUsage>(null);
const selectedFiles = ref<FileItem[]>([]);
const viewMode = ref('list');
const newFolderModalOpen = ref(false);
const uploadModalOpen = ref(false);
const uploading = ref(false);
const uploadProgress = ref<MyDataUploadProgress>({
  current: 0,
  fileName: '',
  filePercent: 0,
  total: 0,
});
const renameModalOpen = ref(false);
const moveModalOpen = ref(false);
const previewModalOpen = ref(false);
const currentRenameFile = ref<FileItem | null>(null);
const currentMoveFile = ref<FileItem | null>(null);
const currentPreviewFile = ref<FileItem | null>(null);

// Computed
const files = computed(() => allFiles.value);
const selectedFileIds = computed(() => selectedFiles.value.map((f) => f.id));

const clearSelection = () => {
  selectedFiles.value = [];
};

// Fetch files from API
const fetchFiles = async () => {
  loading.value = true;
  clearSelection();
  try {
    const params: { keyword?: string; parent_id?: number } = {};
    if (searchKeyword.value.trim()) {
      params.keyword = searchKeyword.value.trim();
    } else if (currentFolderId.value !== null) {
      params.parent_id = currentFolderId.value;
    }
    const res = await getMyDataFiles(params);
    allFiles.value = res.items.map((item) => transformApiFileItem(item));
    clearSelection();
  } catch (error: any) {
    console.error('Fetch files error:', error);
    message.error(error.message || '获取文件列表失败');
  } finally {
    loading.value = false;
  }
};

const breadcrumbItems = computed(() =>
  breadcrumbs.value.map((item, index) => ({
    key: item.id ?? 'root',
    title: item.name,
    class:
      index === breadcrumbs.value.length - 1
        ? 'cursor-pointer text-xl font-bold text-foreground'
        : 'cursor-pointer text-lg font-medium text-muted-foreground hover:text-primary',
    onClick: () => handleBreadcrumbClick(item, index),
  })),
);

const fetchStorageUsage = async () => {
  try {
    storageUsage.value = await getStorageUsage();
  } catch (error) {
    console.error('Fetch storage usage error:', error);
  }
};

onMounted(() => {
  fetchFiles();
  fetchStorageUsage();
});

// Handlers
const handleSearch = (value: string) => {
  searchKeyword.value = value;
  clearSelection();
  fetchFiles();
  fetchStorageUsage();
};

const handleViewChange = (mode: string) => {
  viewMode.value = mode;
  clearSelection();
};

const handleSelectionChange = (selection: FileItem[]) => {
  selectedFiles.value = selection;
};

const handleUpload = () => {
  uploadModalOpen.value = true;
};

const handleUploadFiles = async (filesToUpload: File[]) => {
  uploading.value = true;
  uploadProgress.value = {
    current: 0,
    fileName: '',
    filePercent: 0,
    total: filesToUpload.length,
  };

  let successCount = 0;
  let failCount = 0;

  let index = 0;
  for (const file of filesToUpload) {
    index++;
    uploadProgress.value = {
      current: index,
      fileName: file.name,
      filePercent: 0,
      total: filesToUpload.length,
    };

    try {
      await uploadMyDataFile(file, currentFolderId.value, {
        onUploadProgress: (percent) => {
          uploadProgress.value = {
            ...uploadProgress.value,
            filePercent: percent,
          };
        },
      });
      uploadProgress.value = {
        ...uploadProgress.value,
        filePercent: 100,
      };
      successCount++;
    } catch (error: any) {
      failCount++;
      message.error(`${file.name} 上传失败: ${error.message}`);
    }
  }

  uploading.value = false;
  uploadModalOpen.value = false;

  if (successCount > 0) {
    message.success(
      `成功上传 ${successCount} 个文件${failCount > 0 ? `，${failCount} 个失败` : ''}`,
    );
  }

  fetchFiles();
  fetchStorageUsage();
};

const handleNewFolder = () => {
  newFolderModalOpen.value = true;
};

const handleCreateFolder = async (name: string) => {
  try {
    await createMyDataFolder({ name, parent_id: currentFolderId.value });
    message.success(`文件夹 "${name}" 创建成功`);
    fetchFiles();
  } catch (error: any) {
    message.error(error.message || '创建文件夹失败');
  }
};

const handleDownload = async (file: FileItem) => {
  if (file.type === 'folder') {
    message.warning('暂不支持下载文件夹');
    return;
  }

  message.loading({ content: `正在准备下载 ${file.name}...`, key: 'download' });
  try {
    const res = await downloadMyDataFile(Number(file.id));
    const blob = res instanceof Blob ? res : new Blob([res as any]);
    triggerBlobDownload(blob, file.name);
    message.success({ content: '下载开始', key: 'download' });
  } catch (error: any) {
    message.error({ content: error.message || '下载失败', key: 'download' });
  }
};

const handleDelete = (file: FileItem) => {
  Modal.confirm({
    title: '确认删除',
    content: `是否确认删除 "${file.name}" ?`,
    okText: '删除',
    okType: 'danger',
    cancelText: '取消',
    async onOk() {
      try {
        await deleteMyDataFile(Number(file.id));
        clearSelection();
        message.success('删除成功');
        fetchFiles();
        fetchStorageUsage();
      } catch (error: any) {
        message.error(error.message || '删除失败');
      }
    },
  });
};

const handleBatchDelete = () => {
  if (selectedFiles.value.length === 0) return;
  const idsToDelete = selectedFiles.value.map((f) => Number(f.id));
  Modal.confirm({
    title: '确认删除',
    content: `是否确认删除选中的 ${idsToDelete.length} 个文件?`,
    okText: '删除',
    okType: 'danger',
    cancelText: '取消',
    async onOk() {
      try {
        await batchDeleteMyDataFiles(idsToDelete);
        clearSelection();
        message.success('批量删除成功');
        fetchFiles();
        fetchStorageUsage();
      } catch (error: any) {
        message.error(error.message || '删除失败');
      }
    },
  });
};

const handleRename = (file: FileItem) => {
  currentRenameFile.value = file;
  renameModalOpen.value = true;
};

const handleRenameSubmit = async (newName: string) => {
  if (!currentRenameFile.value) return;
  try {
    await renameMyDataFile(Number(currentRenameFile.value.id), newName);
    message.success('重命名成功');
    fetchFiles();
  } catch (error: any) {
    message.error(error.message || '重命名失败');
  }
};

const handleMove = async (file: FileItem) => {
  currentMoveFile.value = file;
  try {
    const folders = await getMyDataFolders();
    allFolders.value = folders.map((item) => transformApiFileItem(item));
  } catch (error) {
    console.error('Fetch folders error:', error);
    allFolders.value = allFiles.value.filter((f) => f.type === 'folder');
  }
  moveModalOpen.value = true;
};

const handleMoveSubmit = async (targetFolderId: string) => {
  if (!currentMoveFile.value) return;

  if (currentMoveFile.value.id === targetFolderId) {
    message.error('不能移动到自身');
    return;
  }

  const newParentId = targetFolderId === 'root' ? null : Number(targetFolderId);

  try {
    await moveMyDataFile(Number(currentMoveFile.value.id), newParentId);
    message.success('移动成功');
    currentMoveFile.value = null;
    fetchFiles();
  } catch (error: any) {
    message.error(error.message || '移动失败');
  }
};

// 构建全量文件夹目录树（禁用被移动文件夹及其所有子文件夹）
const folderTreeData = computed(() => {
  const folders =
    allFolders.value.length > 0
      ? allFolders.value
      : allFiles.value.filter((f) => f.type === 'folder');

  const disabledIds = new Set<string>();
  if (currentMoveFile.value?.type === 'folder') {
    const queue = [currentMoveFile.value.id];
    while (queue.length > 0) {
      const id = queue.shift()!;
      disabledIds.add(id);
      for (const f of folders) {
        if (f.parentId === id && !disabledIds.has(f.id)) {
          queue.push(f.id);
        }
      }
    }
  }

  const buildTree = (parentId: null | string): any[] => {
    return folders
      .filter((f) => f.parentId === parentId)
      .map((f) => ({
        title: f.name,
        key: f.id,
        children: buildTree(f.id),
        disabled: disabledIds.has(f.id),
      }));
  };

  return [
    {
      title: '我的数据 (根目录)',
      key: 'root',
      children: buildTree(null),
    },
  ];
});

// Navigation
const handleEnterFolder = (folder: FileItem) => {
  currentFolderId.value = Number(folder.id);
  breadcrumbs.value.push({ id: Number(folder.id), name: folder.name });
  clearSelection();
  searchKeyword.value = '';
  fetchFiles();
  fetchStorageUsage();
};

const handleBreadcrumbClick = (
  item: { id: null | number; name: string },
  index: number,
) => {
  currentFolderId.value = item.id;
  breadcrumbs.value = breadcrumbs.value.slice(0, index + 1);
  clearSelection();
  searchKeyword.value = '';
  fetchFiles();
  fetchStorageUsage();
};

const handleNavUp = () => {
  if (breadcrumbs.value.length > 1) {
    const parent = breadcrumbs.value[breadcrumbs.value.length - 2];
    if (parent) {
      handleBreadcrumbClick(parent, breadcrumbs.value.length - 2);
    }
  }
};

const handlePreview = (file: FileItem) => {
  currentPreviewFile.value = file;
  previewModalOpen.value = true;
};
</script>

<template>
  <Page>
    <div
      class="bg-card flex h-[calc(100vh-140px)] flex-col overflow-hidden rounded-[3px] border border-[#121212] p-4"
    >
      <!-- Breadcrumb Navigation + Storage Quota -->
      <div class="mb-4 flex flex-wrap items-center justify-between gap-4 border-b border-[#c8c8c2] px-2 pb-3">
        <div class="flex items-center">
          <div class="mr-3 h-5 w-1 bg-[#ea580c]"></div>

          <IconifyIcon
            v-if="currentFolderId !== null"
            icon="lucide:arrow-left"
            class="text-muted-foreground hover:text-primary mr-3 cursor-pointer text-lg transition-colors"
            @click="handleNavUp"
          />
          <Breadcrumb :items="breadcrumbItems" separator="/" />
        </div>

        <div
          v-if="storageUsage"
          class="border-border bg-muted text-muted-foreground font-mono-code tabular-nums flex items-center gap-3 rounded-[2px] border px-3 py-1.5 text-xs"
        >
          <span>
            存储空间：{{ formatFileSize(storageUsage.used) }} /
            {{ formatFileSize(storageUsage.quota) }}
          </span>
          <div class="w-28">
            <Progress
              :percent="storageUsage.percent"
              size="small"
              :stroke-color="storageUsage.percent >= 90 ? '#dc2626' : '#ea580c'"
              :status="storageUsage.percent >= 90 ? 'exception' : 'normal'"
              :show-info="false"
            />
          </div>
          <span class="text-foreground font-semibold">{{ storageUsage.percent }}%</span>
        </div>
      </div>

      <!-- Toolbar -->
      <FileToolbar
        :selected-count="selectedFiles.length"
        @search="handleSearch"
        @view-change="handleViewChange"
        @upload="handleUpload"
        @new-folder="handleNewFolder"
        @batch-delete="handleBatchDelete"
      />

      <!-- File List Content -->
      <div class="mt-2 flex-1 overflow-auto">
        <FileTable
          v-if="viewMode === 'list'"
          :files="files"
          :loading="loading"
          :selected-keys="selectedFileIds"
          @selection-change="handleSelectionChange"
          @download="handleDownload"
          @delete="handleDelete"
          @enter="handleEnterFolder"
          @rename="handleRename"
          @move="handleMove"
          @preview="handlePreview"
        />
        <FileGrid
          v-else
          :files="files"
          :selected-keys="selectedFileIds"
          @selection-change="handleSelectionChange"
          @download="handleDownload"
          @delete="handleDelete"
          @enter="handleEnterFolder"
          @preview="handlePreview"
        />
      </div>
    </div>

    <!-- New Folder Modal -->
    <NewFolderModal
      v-model:open="newFolderModalOpen"
      @create="handleCreateFolder"
    />

    <!-- File Upload Modal -->
    <FileUploadModal
      v-model:open="uploadModalOpen"
      :loading="uploading"
      :progress="uploadProgress"
      @upload="handleUploadFiles"
    />

    <!-- Rename Modal -->
    <RenameModal
      v-model:open="renameModalOpen"
      :name="currentRenameFile?.name || ''"
      @ok="handleRenameSubmit"
    />

    <!-- Move Modal -->
    <MoveModal
      v-model:open="moveModalOpen"
      :tree-data="folderTreeData"
      @ok="handleMoveSubmit"
    />

    <!-- Preview Modal -->
    <FilePreviewModal
      v-model:open="previewModalOpen"
      :file="currentPreviewFile"
    />
  </Page>
</template>

<style scoped>
:deep(.ant-table-thead > tr > th) {
  font-weight: 600;
  background-color: var(--workbench-surface-subtle);
}
</style>
