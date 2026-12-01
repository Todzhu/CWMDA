<script lang="ts" setup>
import type { DataFileConfig } from './data-file-selector';
import type { RdsPreviewData } from './RdsPreviewCard.vue';
import type { TableFilePreview } from './table-file-preview';

import { Icon } from '@iconify/vue';
import { Button, Input, Upload } from 'antdv-next';

import FileTablePreview from './FileTablePreview.vue';
import RdsPreviewCard from './RdsPreviewCard.vue';

export interface FileSlotState {
  data: string[][];
  fileId?: number;
  fileName: string;
  fileType: 'binary' | 'tabular';
  fileUrl?: string;
  loading: boolean;
  previewError?: string;
  tablePreview?: TableFilePreview;
}

defineProps<{
  acceptedFiles?: string;
  acceptedFilesLabel: string;
  config: DataFileConfig;
  fileState?: FileSlotState;
  rdsLoading: boolean;
  rdsPreview: null | RdsPreviewData;
  showLabelInPreview?: boolean;
}>();

const emit = defineEmits<{
  (e: 'openPlatform', key: string): void;
  (e: 'uploadLocal', key: string, file: File): void;
}>();
</script>

<template>
  <div class="binary-slot">
    <div class="file-input-row">
      <label class="input-label">
        <span v-if="config.required" class="required">*</span>
        <span class="label-text">{{ config.label || config.key }}：</span>
      </label>

      <Input
        :value="fileState?.fileName || '请选择文件'"
        readonly
        class="filename-input filename-input--selectable"
        placeholder="请选择文件"
        role="button"
        :aria-label="`从我的数据选择${config.label || config.key}`"
        @click="emit('openPlatform', config.key)"
        @keydown.enter="emit('openPlatform', config.key)"
        @keydown.space.prevent="emit('openPlatform', config.key)"
      />

      <div class="action-buttons">
        <Button
          type="primary"
          class="btn-import"
          :aria-label="`从我的数据选择${config.label || config.key}`"
          @click="emit('openPlatform', config.key)"
        >
          <Icon icon="lucide:folder-open" />
          我的数据
        </Button>
        <Upload
          :show-upload-list="false"
          :before-upload="
            (file: File) => {
              emit('uploadLocal', config.key, file);
              return false;
            }
          "
          :accept="acceptedFiles"
        >
          <Button :aria-label="`从本地上传${config.label || config.key}`">
            <Icon icon="lucide:upload" />
            本地上传
          </Button>
        </Upload>
      </div>
    </div>

    <FileTablePreview
      v-if="fileState?.tablePreview"
      :preview="fileState.tablePreview"
      :file-name="fileState.fileName || ''"
    />
    <p v-else-if="fileState?.previewError" role="status" class="preview-error">
      {{ fileState.previewError }}
    </p>

    <RdsPreviewCard
      :label="showLabelInPreview ? config.label || config.key : undefined"
      :loading="rdsLoading"
      :preview="rdsPreview"
    />

    <div
      class="binary-file-card"
      :class="{
        'card-success': Boolean(fileState?.fileName) && !rdsLoading,
      }"
      role="button"
      tabindex="0"
      :aria-label="`从我的数据选择${config.label || config.key}`"
      @click="emit('openPlatform', config.key)"
      @keydown.enter="emit('openPlatform', config.key)"
      @keydown.space.prevent="emit('openPlatform', config.key)"
    >
      <Icon
        :icon="fileState?.fileName ? 'lucide:check-circle-2' : 'lucide:file-text'"
        class="file-card-icon"
      />
      <div class="file-card-info">
        <div class="file-card-name">
          {{
            fileState?.fileName || `请选择${config.label || config.key}文件`
          }}
        </div>
        <div class="file-card-hint">
          {{
            fileState?.fileName
              ? '文件已选择，可以进行下一步'
              : `点击此处从“我的数据”选择，或上传本地 ${acceptedFilesLabel} 文件`
          }}
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.binary-slot {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.file-input-row {
  display: flex;
  gap: 12px;
  align-items: center;
}

.input-label {
  display: flex;
  gap: 4px;
  align-items: center;
  justify-content: flex-end;
  min-width: 120px;
  font-size: 14px;
  color: var(--workbench-text);
}

.label-text {
  display: flex;
  gap: 2px;
  align-items: center;
}

.required {
  color: hsl(var(--destructive));
}

.filename-input {
  flex: 1;
  min-width: 140px;
  max-width: 280px;
}

.filename-input--selectable {
  cursor: pointer;
  transition:
    border-color 180ms var(--ease-workbench),
    box-shadow 180ms var(--ease-workbench);
}

.filename-input--selectable:hover {
  border-color: hsl(var(--primary));
}

.action-buttons {
  display: flex;
  gap: 8px;
}

.action-buttons :deep(.ant-btn) {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  justify-content: center;
}

.btn-import {
  min-width: 64px;
}

.preview-error {
  margin: 0;
  font-size: 12px;
  color: hsl(var(--warning));
}

.binary-file-card {
  display: flex;
  gap: 16px;
  align-items: center;
  min-height: 76px;
  padding: 16px 20px;
  cursor: pointer;
  background-color: var(--workbench-surface-subtle);
  border: 1.5px dashed var(--workbench-border);
  border-radius: var(--radius-card);
  transition:
    border-color 180ms var(--ease-workbench),
    background-color 180ms var(--ease-workbench),
    box-shadow 180ms var(--ease-workbench);
}

.binary-file-card:hover {
  border-color: hsl(var(--primary));
  box-shadow: 0 6px 18px hsl(var(--primary) / 10%);
}

.binary-file-card.card-success {
  background-color: var(--workbench-success-soft);
  border-color: var(--workbench-success-border);
  border-style: solid;
}

.binary-file-card.card-success .file-card-icon,
.binary-file-card.card-success .file-card-name,
.binary-file-card.card-success .file-card-hint {
  color: hsl(var(--success));
}

.file-card-icon {
  flex-shrink: 0;
  font-size: 40px;
  color: var(--workbench-text-muted);
}

.file-card-info {
  flex: 1;
  min-width: 0;
}

.file-card-name {
  margin-bottom: 4px;
  font-size: 15px;
  font-weight: 600;
  color: var(--workbench-text);
  overflow-wrap: anywhere;
}

.file-card-hint {
  font-size: 13px;
  color: var(--workbench-text-muted);
}
</style>
