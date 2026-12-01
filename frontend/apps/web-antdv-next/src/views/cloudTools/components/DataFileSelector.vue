<script lang="ts" setup>
import type { FileSlotState } from './BinaryFileSlot.vue';
import type {
  DataFileConfig,
  DataFileExample,
  DataFileInputSchema,
} from './data-file-selector';
import type { RdsPreviewData } from './RdsPreviewCard.vue';

import { computed, ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import {
  Button,
  Input,
  message,
  Space,
  Spin,
  TabPane,
  Tabs,
  Upload,
} from 'antdv-next';

import { previewRdsApi, uploadTempFile } from '#/api/analysis-tools';
import { previewMyDataText } from '#/api/my-data';
import { fetchAuthenticatedBlob, fetchAuthenticatedText } from '#/api/request';
import { triggerBlobDownload } from '#/shared';

import BinaryFileSlot from './BinaryFileSlot.vue';
import {
  BINARY_EXTENSIONS,
  formatAcceptedExtensions,
  getCompleteExamples,
  getExampleFilename,
  getFileAccept,
  isBinaryFile,
  isBinaryMode,
  isFileAccepted,
  resolveFileConfigs,
} from './data-file-selector';
import { parseDelimitedText, serializeDelimitedText } from './delimited-text';
import FileTablePreview from './FileTablePreview.vue';
import PlatformFileSelector from './PlatformFileSelector.vue';
import RdsPreviewCard from './RdsPreviewCard.vue';
import SpreadsheetPreview from './SpreadsheetPreview.vue';
import {
  fetchTableFilePreview,
  isTablePreviewFile,
  readTableFilePreview,
} from './table-file-preview';

const props = defineProps<{
  exampleData?: DataFileExample[] | null;
  schema: DataFileInputSchema | null;
}>();

const emit = defineEmits<{
  (e: 'examplesLoaded', examples: DataFileExample[]): void;
  (e: 'headersChange', headers: Record<string, string[]>): void;
  (e: 'nextStep'): void;
}>();

const fileConfigs = computed<DataFileConfig[]>(() =>
  resolveFileConfigs(props.schema, props.exampleData),
);

const activeTab = ref<string>('');

watch(
  fileConfigs,
  (configs) => {
    if (configs.length === 0) {
      activeTab.value = '';
      return;
    }
    if (!configs.some((c) => c.key === activeTab.value)) {
      activeTab.value = configs[0]!.key;
    }
  },
  { immediate: true },
);

const allBinaryMode = computed(() =>
  isBinaryMode(fileConfigs.value, props.exampleData),
);

const binaryFallbackExtensions = BINARY_EXTENSIONS.map(
  (extension) => `.${extension}`,
);

const getConfigByKey = (key: string) =>
  fileConfigs.value.find((config) => config.key === key);

const getAcceptedFiles = (config: DataFileConfig) =>
  getFileAccept(config, allBinaryMode.value ? binaryFallbackExtensions : []);

const getAcceptedFilesLabel = (config: DataFileConfig) =>
  formatAcceptedExtensions(getAcceptedFiles(config));

const fileDataMap = ref<Record<string, FileSlotState>>({});

const emptyFileSlot = (fileType: FileSlotState['fileType']): FileSlotState => ({
  data: [],
  fileName: '',
  loading: false,
  fileType,
});

watch(
  fileConfigs,
  (configs) => {
    for (const config of configs) {
      fileDataMap.value[config.key] ??= emptyFileSlot('tabular');
    }
  },
  { immediate: true },
);

const loadTablePreview = async (key: string, file?: File) => {
  const data = fileDataMap.value[key];
  if (!data) return;
  try {
    const preview = file
      ? await readTableFilePreview(file.stream())
      : await fetchTableFilePreview(data.fileUrl || '');
    if (fileDataMap.value[key] !== data) return;
    if (preview) data.tablePreview = preview;
  } catch (error) {
    if (fileDataMap.value[key] !== data) return;
    console.error('Table preview failed:', error);
    data.previewError =
      '文件已选择，但数据预览读取失败。请重新加载或下载原文件检查。';
  }
};

const exampleLoading = ref(false);
const rdsPreviewMap = ref<Record<string, null | RdsPreviewData>>({});
const rdsPreviewLoadingMap = ref<Record<string, boolean>>({});

// A new slot detaches readers still waiting on the previous selection.
const replaceFile = (key: string, fileType: FileSlotState['fileType']) => {
  fileDataMap.value[key] = emptyFileSlot(fileType);
  rdsPreviewMap.value[key] = null;
  rdsPreviewLoadingMap.value[key] = false;
  return fileDataMap.value[key]!;
};

const rdsPreview = computed(
  () =>
    rdsPreviewMap.value[activeTab.value] ??
    Object.values(rdsPreviewMap.value).find(Boolean) ??
    null,
);
const rdsPreviewLoading = computed(
  () =>
    Boolean(rdsPreviewLoadingMap.value[activeTab.value]) ||
    Object.values(rdsPreviewLoadingMap.value).some(Boolean),
);

const triggerRdsPreview = async (fileUrl: string, targetKey: string) => {
  const slot = fileDataMap.value[targetKey];
  rdsPreviewLoadingMap.value[targetKey] = true;
  rdsPreviewMap.value[targetKey] = null;
  try {
    const previewData = await previewRdsApi(fileUrl);
    if (fileDataMap.value[targetKey] !== slot) return;
    if (previewData && previewData.n_cells !== undefined) {
      rdsPreviewMap.value[targetKey] = {
        ...previewData,
        assays: previewData.assays ?? [],
      };
    } else {
      console.warn(
        '[RDS] previewData missing n_cells, full resp:',
        JSON.stringify(previewData).slice(0, 500),
      );
    }
  } catch (error: any) {
    console.error(
      '[RDS] preview failed:',
      error?.message || error,
      error?.response?.status,
      error?.response?.data,
    );
  }
  if (fileDataMap.value[targetKey] === slot) {
    rdsPreviewLoadingMap.value[targetKey] = false;
  }
};

const completeExamples = computed(() =>
  getCompleteExamples(fileConfigs.value, props.exampleData),
);
const activeExample = computed(() =>
  completeExamples.value.find((example) => example.key === activeTab.value),
);

const loadAllExamples = async () => {
  const examples = completeExamples.value;
  if (!examples.length || exampleLoading.value) return;
  exampleLoading.value = true;
  message.loading({
    content: '正在加载示例数据...',
    key: 'exampleLoad',
    duration: 0,
  });

  try {
    for (const example of examples) {
      await loadExampleForFile(example.key, example);
    }
    emit('examplesLoaded', examples);
    if (
      examples.some((example) => fileDataMap.value[example.key]?.previewError)
    ) {
      message.warning({
        content: '示例文件已选择，但部分数据预览未能加载',
        key: 'exampleLoad',
      });
    } else {
      message.success({ content: '示例数据加载完成', key: 'exampleLoad' });
    }
  } catch (error) {
    console.error('Error loading examples:', error);
    message.error({ content: '示例数据加载失败', key: 'exampleLoad' });
  } finally {
    exampleLoading.value = false;
  }
};

const loadExampleForFile = async (key: string, example: DataFileExample) => {
  const filename = getExampleFilename(example);
  const binary = isBinaryFile(filename);
  const fileData = replaceFile(key, binary ? 'binary' : 'tabular');
  fileData.loading = true;

  try {
    if (binary) {
      fileData.fileUrl = example.url;
      if (isTablePreviewFile(filename)) await loadTablePreview(key);
      if (/\.(?:rds|h5ad)$/i.test(filename)) {
        await triggerRdsPreview(example.url, key);
      }
    } else {
      const content = await fetchAuthenticatedText(example.url);
      fileData.data = parseDelimitedText(content);
      if (!fileData.data.length) throw new Error('示例数据表为空');
    }
    fileData.fileName = example.name || filename;
    emitFileHeaders();
  } finally {
    fileData.loading = false;
  }
};

const downloadExample = async () => {
  const example = activeExample.value;
  if (!example) return;
  try {
    const blob = await fetchAuthenticatedBlob(example.url);
    triggerBlobDownload(blob, getExampleFilename(example) || example.key);
    message.success('示例数据已下载');
  } catch (error) {
    console.error('Download error:', error);
    message.error('下载失败');
  }
};

const handleImportForKey = async (key: string, file: File) => {
  if (isBinaryFile(file.name)) return handleBinaryImportForKey(key, file);
  if (!isFileAccepted(file.name, getConfigByKey(key))) {
    message.error('文件格式不支持');
    return false;
  }
  const fileData = replaceFile(key, 'tabular');
  fileData.loading = true;
  message.loading({ content: '正在解析文件，请稍候...', key: 'fileImport' });

  try {
    const content = await file.text();
    fileData.data = parseDelimitedText(content);
    fileData.fileName = file.name;
    emitFileHeaders();
    activeTab.value = key;
    message.success({ content: `${file.name} 导入成功`, key: 'fileImport' });
  } catch (error) {
    console.error('Import error:', error);
    message.error({ content: '文件导入失败', key: 'fileImport' });
  } finally {
    fileData.loading = false;
  }

  return false;
};

const handleBinaryImportForKey = async (key: string, file: File) => {
  const config = getConfigByKey(key);
  if (!isFileAccepted(file.name, config, binaryFallbackExtensions)) {
    message.error(
      `文件格式不支持，请选择 ${formatAcceptedExtensions(getAcceptedFiles(config ?? { key }))} 文件`,
    );
    return false;
  }

  const fileData = replaceFile(key, 'binary');
  const ext = file.name.split('.').pop()?.toLowerCase();
  const isRds =
    ext === 'rds' || ext === 'rdata' || ext === 'rda' || ext === 'h5ad';

  fileData.fileName = file.name;
  fileData.loading = true;
  if (isRds) {
    rdsPreviewLoadingMap.value[key] = true;
    rdsPreviewMap.value[key] = null;
  }

  try {
    message.loading({
      content: isRds ? '正在上传并解析文件...' : '正在上传文件...',
      key: 'fileUploadPreview',
      duration: 0,
    });
    const res = await uploadTempFile(file);
    if (fileDataMap.value[key] !== fileData) return false;
    const tempPath = (res as { temp_path?: string })?.temp_path;
    if (!tempPath) throw new Error('上传接口未返回临时文件路径');

    fileData.fileUrl = tempPath;
    if (isTablePreviewFile(file.name)) await loadTablePreview(key, file);
    if (isRds) await triggerRdsPreview(tempPath, key);
    emitFileHeaders();
    message.success({
      content: `${file.name} 已加载`,
      key: 'fileUploadPreview',
    });
  } catch (error) {
    console.error('Binary file upload failed:', error);
    fileData.fileUrl = undefined;
    fileData.fileName = '';
    fileData.data = [];
    if (isRds && fileDataMap.value[key] === fileData)
      rdsPreviewMap.value[key] = null;
    message.error({
      content: `${file.name} 上传失败`,
      key: 'fileUploadPreview',
    });
  } finally {
    fileData.loading = false;
    if (fileDataMap.value[key] === fileData)
      rdsPreviewLoadingMap.value[key] = false;
  }

  return false;
};

const handleClearForKey = (key: string) => {
  const fileData = fileDataMap.value[key];
  if (!fileData) return;
  replaceFile(key, fileData.fileType);
  emitFileHeaders();
  message.info('数据已清空');
};

const emitFileHeaders = () => {
  const allHeaders: Record<string, string[]> = {};
  for (const [fileKey, fileData] of Object.entries(fileDataMap.value)) {
    const keyRdsPreview = rdsPreviewMap.value[fileKey];
    if (fileData.tablePreview?.headers.length) {
      allHeaders[fileKey] = fileData.tablePreview.headers.filter((header) =>
        header.trim(),
      );
    } else if (fileData.data && fileData.data.length > 0 && fileData.data[0]) {
      const headers = fileData.data[0].filter((h) => h.trim() !== '');
      if (headers.length > 0) allHeaders[fileKey] = headers;
    } else if (
      fileData.fileType === 'binary' &&
      keyRdsPreview?.columns?.length
    ) {
      allHeaders[fileKey] = keyRdsPreview.columns
        .map((col) => col.name)
        .filter(Boolean);
    }
  }
  emit('headersChange', allHeaders);
};

const handleDataChange = (key: string, data: string[][]) => {
  const fileData = fileDataMap.value[key];
  if (fileData) {
    fileData.data = data;
    fileData.fileId = undefined;
    fileData.fileUrl = undefined;
    emitFileHeaders();
  }
};

const goNext = () => emit('nextStep');

const getFileContents = (): Record<string, string> => {
  const contents: Record<string, string> = {};
  for (const config of fileConfigs.value) {
    const slot = fileDataMap.value[config.key];
    if (
      slot?.fileType === 'tabular' &&
      slot.data.some((row) => row.some((value) => String(value ?? '').trim()))
    ) {
      contents[config.key] = serializeDelimitedText(slot.data);
    }
  }
  return contents;
};

const setFileContents = (contents: Record<string, string>) => {
  for (const [key, csvContent] of Object.entries(contents)) {
    if (!csvContent) continue;
    const fileData = replaceFile(key, 'tabular');
    fileData.data = parseDelimitedText(csvContent);
    fileData.fileName = `${key}.csv (历史数据)`;
    emitFileHeaders();
  }
};

const platformSelectorOpen = ref(false);
const currentSelectorKey = ref('');
const currentSelectorAccept = computed(() => {
  const config = getConfigByKey(currentSelectorKey.value);
  return config ? getAcceptedFiles(config) : undefined;
});

const openPlatformSelector = (key: string) => {
  if (!key) return;
  currentSelectorKey.value = key;
  platformSelectorOpen.value = true;
};

const handlePlatformFileSelect = async (file: any) => {
  if (!currentSelectorKey.value) return;

  const key = currentSelectorKey.value;
  const config = getConfigByKey(key);
  if (
    !isFileAccepted(
      file.name,
      config,
      allBinaryMode.value ? binaryFallbackExtensions : [],
    )
  ) {
    message.error(
      `文件格式不支持，请选择 ${formatAcceptedExtensions(currentSelectorAccept.value)} 文件`,
    );
    return;
  }

  const fileData = replaceFile(key, 'tabular');
  const ext = file.name.split('.').pop()?.toLowerCase();
  const isRds =
    ext === 'rds' || ext === 'rdata' || ext === 'rda' || ext === 'h5ad';

  if (isRds) {
    rdsPreviewLoadingMap.value[key] = true;
    rdsPreviewMap.value[key] = null;
  }

  fileData.fileName = file.name;
  fileData.fileId = Number(file.id);
  fileData.fileType = isBinaryFile(file.name) ? 'binary' : 'tabular';
  activeTab.value = key;

  if (isRds && file.id) {
    const fileUrl = `/api/v1/sys/my-data/download/${file.id}`;
    fileData.fileUrl = fileUrl;
    message.loading({
      content: '正在解析文件元数据...',
      key: 'platformFilePreview',
      duration: 0,
    });
    try {
      await triggerRdsPreview(fileUrl, key);
      message.success({
        content: `${file.name} 已加载`,
        key: 'platformFilePreview',
      });
    } catch {
      rdsPreviewLoadingMap.value[key] = false;
      message.success({
        content: `${file.name} 已选择`,
        key: 'platformFilePreview',
      });
    }
  } else if (isBinaryFile(file.name)) {
    message.success(`已选择文件: ${file.name}`);
  }

  if (!isBinaryFile(file.name)) {
    const fileUrl = `/api/v1/sys/my-data/download/${file.id}`;
    const rawSize = typeof file.rawSize === 'number' ? file.rawSize : 0;
    if (rawSize > 2 * 1024 * 1024) {
      try {
        fileData.loading = true;
        fileData.data = [];
        fileData.fileUrl = fileUrl;
        const head = await previewMyDataText(Number(file.id), 64 * 1024);
        const rows = parseDelimitedText(head.content);
        if (rows.length > 0 && rows[0]) {
          fileData.tablePreview = {
            headers: rows[0],
            rows: rows.slice(1, 21),
            rowLimit: 20,
            truncated: head.truncated || rows.length > 21,
            columnsTruncated: false,
          };
        }
        message.info(
          `大文件 (${file.size}) 将在后端直接读取，前端仅展示前段预览`,
        );
      } catch (error) {
        console.error('Preview large platform table failed:', error);
        fileData.previewError = '文件已选择，提交时将由后端直接读取完整文件';
      } finally {
        fileData.loading = false;
      }
    } else {
      try {
        fileData.loading = true;
        const content = await fetchAuthenticatedText(fileUrl);
        if (fileDataMap.value[key] !== fileData) return;
        const rows = parseDelimitedText(content);
        if (!rows.length) throw new Error('文件内容为空');
        fileData.data = rows;
        message.success(`已加载 ${file.name}`);
      } catch (error) {
        if (fileDataMap.value[key] !== fileData) return;
        replaceFile(key, 'tabular');
        console.error('Parse platform table failed:', error);
        message.error(`${file.name} 读取失败，请重新选择 CSV、TSV 或 TXT 表格`);
      } finally {
        fileData.loading = false;
      }
    }
  }

  if (isBinaryFile(file.name) && isTablePreviewFile(file.name) && file.id) {
    fileData.fileUrl = `/api/v1/sys/my-data/download/${file.id}`;
    fileData.data = [];
    fileData.loading = true;
    try {
      await loadTablePreview(key);
    } finally {
      fileData.loading = false;
    }
  }

  emitFileHeaders();
};

const getFileUrls = (): Record<string, string> => {
  const urls: Record<string, string> = {};
  for (const config of fileConfigs.value) {
    const fileData = fileDataMap.value[config.key];
    if (fileData?.fileType === 'binary' && fileData.fileUrl) {
      urls[config.key] = fileData.fileUrl;
    }
  }
  return urls;
};

const getFileIds = (): Record<string, number> => {
  const ids: Record<string, number> = {};
  for (const config of fileConfigs.value) {
    const fileData = fileDataMap.value[config.key];
    if (fileData?.fileId) ids[config.key] = fileData.fileId;
  }
  return ids;
};

const downloadBinaryFile = async (key: string) => {
  const fileData = fileDataMap.value[key];
  if (!fileData?.fileUrl) return;
  try {
    const blob = await fetchAuthenticatedBlob(fileData.fileUrl);
    triggerBlobDownload(blob, fileData.fileName || `${key}.bin`);
  } catch {
    message.error('下载失败');
  }
};

const filesLoading = computed(
  () =>
    rdsPreviewLoading.value ||
    exampleLoading.value ||
    Object.values(fileDataMap.value).some((file) => file.loading),
);

defineExpose({
  filesLoading,
  fillAllExamples: loadAllExamples,
  getFileContents,
  setFileContents,
  getFileUrls,
  getFileIds,
  rdsPreview,
  rdsPreviewMap,
});
</script>

<template>
  <div class="data-file-selector">
    <div v-if="completeExamples.length" class="toolbar">
      <Space>
        <Button
          type="primary"
          :loading="exampleLoading"
          @click="loadAllExamples"
        >
          示 例
        </Button>
        <Button v-if="!allBinaryMode && activeExample" @click="downloadExample">
          下载示例 数据表
        </Button>
        <span v-if="allBinaryMode" class="binary-hint-text">
          <Icon icon="lucide:info" class="hint-icon-inline" />
          点击「示例」按钮加载示例数据文件
        </span>
      </Space>
    </div>

    <!-- 全二进制模式：每个输入文件独立显示 -->
    <div v-if="allBinaryMode" class="binary-files-list">
      <BinaryFileSlot
        v-for="config in fileConfigs"
        :key="config.key"
        :accepted-files="getAcceptedFiles(config)"
        :accepted-files-label="getAcceptedFilesLabel(config)"
        :config="config"
        :file-state="fileDataMap[config.key]"
        :rds-loading="Boolean(rdsPreviewLoadingMap[config.key])"
        :rds-preview="rdsPreviewMap[config.key] ?? null"
        :show-label-in-preview="fileConfigs.length > 1"
        @open-platform="openPlatformSelector"
        @upload-local="handleBinaryImportForKey"
      />
    </div>

    <!-- 普通模式：表格编辑 + 支持从「我的数据」选择 -->
    <template v-else>
      <div
        v-for="config in fileConfigs"
        :key="config.key"
        class="file-input-row"
      >
        <label class="input-label">
          <span v-if="config.required" class="required">*</span>
          <a-tooltip v-if="config.description" :title="config.description">
            <span class="label-text has-desc">
              {{ config.label || config.key }}
              <Icon icon="lucide:help-circle" class="desc-icon" />：
            </span>
          </a-tooltip>
          <span v-else class="label-text">
            {{ config.label || config.key }}：
          </span>
        </label>

        <Input
          :value="fileDataMap[config.key]?.fileName || '请编辑下方表格'"
          readonly
          class="filename-input"
          placeholder="请编辑下方表格"
        />

        <div class="action-buttons">
          <Button
            class="btn-mydata"
            :aria-label="`从我的数据选择${config.label || config.key}`"
            @click="openPlatformSelector(config.key)"
          >
            <Icon icon="lucide:folder-open" />
            我的数据
          </Button>
          <Upload
            :show-upload-list="false"
            :before-upload="
              (file: File) => handleImportForKey(config.key, file)
            "
            accept=".csv,.txt,.tsv,.xls,.xlsx"
          >
            <Button type="primary" class="btn-import">导 入</Button>
          </Upload>
          <Button
            danger
            class="btn-clear"
            @click="handleClearForKey(config.key)"
          >
            清 空
          </Button>
        </div>
      </div>

      <div class="table-tabs">
        <Tabs v-model:active-key="activeTab" size="small">
          <TabPane
            v-for="config in fileConfigs"
            :key="config.key"
            :tab="config.label || config.key"
          />
        </Tabs>
      </div>

      <div class="spreadsheet-area">
        <Spin :spinning="fileDataMap[activeTab]?.loading" tip="正在解析文件...">
          <template v-for="config in fileConfigs" :key="config.key">
            <FileTablePreview
              v-if="
                activeTab === config.key &&
                fileDataMap[config.key]?.tablePreview
              "
              :preview="fileDataMap[config.key]!.tablePreview!"
              :file-name="fileDataMap[config.key]?.fileName || ''"
            />
            <div
              v-else-if="
                activeTab === config.key &&
                fileDataMap[config.key]?.fileType === 'binary'
              "
              class="binary-file-card"
            >
              <Icon icon="lucide:file-text" class="file-card-icon" />
              <div class="file-card-info">
                <div class="file-card-name">
                  {{ fileDataMap[config.key]?.fileName }}
                </div>
                <div class="file-card-hint">
                  {{
                    fileDataMap[config.key]?.previewError ||
                    '文件将原样提交分析；列名参数可手动填写'
                  }}
                </div>
              </div>
              <Button
                v-if="fileDataMap[config.key]?.fileUrl"
                type="primary"
                @click="downloadBinaryFile(config.key)"
              >
                下载文件
              </Button>
            </div>
            <SpreadsheetPreview
              v-else-if="activeTab === config.key"
              :data="fileDataMap[config.key]?.data ?? []"
              :show-toolbar="true"
              @change="(data: string[][]) => handleDataChange(config.key, data)"
            />
          </template>
        </Spin>
      </div>

      <RdsPreviewCard :loading="rdsPreviewLoading" :preview="rdsPreview" />
    </template>

    <div class="footer">
      <div v-if="!allBinaryMode" class="hint">
        <Icon icon="lucide:info" class="hint-icon" />
        <span>
          只读预览最多展示1000行，分析使用完整原文件；可编辑表格会提交编辑后的数据。
        </span>
      </div>
      <div v-else></div>
      <Button type="primary" class="btn-next" @click="goNext">下一步</Button>
    </div>

    <PlatformFileSelector
      v-model:open="platformSelectorOpen"
      :accept="currentSelectorAccept"
      @select="handlePlatformFileSelect"
    />
  </div>
</template>

<style scoped>
.data-file-selector {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
}

.toolbar {
  margin-bottom: 8px;
}

.binary-files-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 16px;
}

.file-input-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.input-label {
  display: flex;
  gap: 4px;
  align-items: center;
  justify-content: flex-end;
  min-width: 112px;
  font-size: 14px;
  color: var(--workbench-text);
}

.label-text {
  display: flex;
  gap: 2px;
  align-items: center;
}

.has-desc {
  cursor: help;
  border-bottom: 1px dashed var(--workbench-text-muted);
}

.desc-icon {
  font-size: 14px;
  color: var(--workbench-text-muted);
}

.required {
  color: hsl(var(--destructive));
}

.filename-input {
  flex: 1;
  min-width: 120px;
  max-width: 240px;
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

.btn-import,
.btn-clear {
  min-width: 60px;
}

.table-tabs :deep(.ant-tabs-nav) {
  margin-bottom: 0;
}

.table-tabs :deep(.ant-tabs-tab) {
  padding: 4px 16px;
}

.spreadsheet-area {
  flex: 1;
  min-height: 200px;
}

.binary-file-card {
  display: flex;
  gap: 16px;
  align-items: center;
  min-height: 200px;
  padding: 20px 24px;
  background-color: var(--workbench-surface-subtle);
  border: 1.5px dashed var(--workbench-border);
  border-radius: var(--radius-card);
}

.file-card-icon {
  flex-shrink: 0;
  font-size: 48px;
  color: var(--workbench-text-muted);
}

.file-card-info {
  flex: 1;
}

.file-card-name {
  margin-bottom: 4px;
  font-size: 16px;
  font-weight: 600;
  color: var(--workbench-text);
}

.file-card-hint {
  font-size: 13px;
  color: var(--workbench-text-muted);
}

.footer {
  display: flex;
  gap: 16px;
  align-items: flex-start;
  justify-content: space-between;
  padding-top: 16px;
  border-top: 1px dashed var(--workbench-border);
}

.hint {
  display: flex;
  flex: 1;
  gap: 8px;
  align-items: flex-start;
  font-size: 12px;
  line-height: 1.5;
  color: hsl(var(--warning));
}

.hint-icon {
  flex-shrink: 0;
  margin-top: 2px;
  font-size: 14px;
}

.btn-next {
  min-width: 100px;
  height: 40px;
  font-size: 14px;
  border-radius: var(--radius-control);
}

.binary-hint-text {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  font-size: 13px;
  color: var(--workbench-text-muted);
}

.hint-icon-inline {
  font-size: 14px;
  color: hsl(var(--primary));
}
</style>
