<script lang="ts" setup>
/**
 * StepResultPanel - 步骤结果展示面板（调度日志、统计、图像、表格与结果文件抽屉）
 */
import type { StepResult, StepState, StepType } from '../types/pipeline';

import { computed, ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import { Button, Drawer, Empty, Input, message, Spin } from 'antdv-next';

import { triggerBlobDownload } from '#/shared';

import { downloadPipelineFile } from '../composables/downloadPipelineFile';
import { useFilePreview } from '../composables/useFilePreview';
import { useReportDownload } from '../composables/useReportDownload';
import { STEP_LABELS } from '../types/pipeline';
import ResultFilesDrawer from './result/ResultFilesDrawer.vue';
import ResultImageViewer from './result/ResultImageViewer.vue';
import ResultLogConsole from './result/ResultLogConsole.vue';
import ResultStatsStrip from './result/ResultStatsStrip.vue';
import ResultTableViewer from './result/ResultTableViewer.vue';

const props = defineProps<{
  canRun?: boolean;
  loading?: boolean;
  logs?: string[];
  params?: Record<string, unknown>;
  pipelineId?: number | string;
  result?: StepResult;
  resultVersion?: null | string;
  stepIndex?: number;
  steps?: StepState[];
  stepType?: StepType;
}>();

const emit = defineEmits<{
  (e: 'runStep'): void;
  (e: 'selectStep', index: number): void;
}>();

type ResultItemKind = 'file' | 'image' | 'report' | 'table';
interface ResultItem {
  icon: string;
  id: string;
  key: string;
  kind: ResultItemKind;
  label: string;
  section: string;
}

const imageViewerRef = ref<InstanceType<typeof ResultImageViewer> | null>(null);
const fileBrowserOpen = ref(false);
const activeResultId = ref('');
const tableSearchKeyword = ref('');
const tableDownloadLoading = ref(false);
const reportPreviewDrawerWidth = 'min(1100px, 96vw)';

const {
  filePreviewLoading,
  filePreviewOpen: reportPreviewOpen,
  filePreviewSrc,
  filePreviewTitle,
  showFilePreview,
} = useFilePreview('报告预览');
const {
  downloadReportResults: downloadReportResultsByPipeline,
  reportDownloadLoading,
} = useReportDownload();

const formatResultLabel = (key: string) => key.replace(/_/g, ' ');

const PREFERRED_IMAGE_ORDERS: Partial<Record<StepType, string[]>> = {
  cell_filter: ['filtered violin', 'filtered scatter', 'scrublet plot'],
  cluster: [
    'umap',
    'umap sample',
    'umap group cluster',
    'tsne',
    't-sne',
    'pca',
    'gene counts',
    'cluster correlation',
  ],
};

const imageKeys = computed(() => {
  const keys = Object.keys(props.result?.images || {});
  const preferredOrder = props.stepType
    ? PREFERRED_IMAGE_ORDERS[props.stepType]
    : undefined;
  if (!preferredOrder) return keys;
  return [...keys].sort((left, right) => {
    const leftIndex = preferredOrder.indexOf(left.toLowerCase());
    const rightIndex = preferredOrder.indexOf(right.toLowerCase());
    if (leftIndex === -1 && rightIndex === -1) return 0;
    if (leftIndex === -1) return 1;
    if (rightIndex === -1) return -1;
    return leftIndex - rightIndex;
  });
});

const tableKeys = computed(() =>
  Object.keys(props.result?.tables || {}).filter(
    (key) =>
      !(props.stepType === 'cell_annotation' && key === 'annotation_mapping'),
  ),
);

const getTable = (tableKey: string) =>
  props.result?.tables?.[tableKey] || { columns: [], data: [] };
const fileList = computed(() => props.result?.files || []);
const isReportStep = computed(() => props.stepType === 'report');
const hiddenFileSteps: StepType[] = [
  'cell_annotation',
  'cell_filter',
  'cluster',
  'data_load',
  'marker_gene',
];
const visibleFiles = computed(() =>
  hiddenFileSteps.includes(props.stepType as StepType) ? [] : fileList.value,
);
const reportHtmlFile = computed(() =>
  visibleFiles.value.find(
    (file) => file.type === 'html' || file.name.endsWith('.html'),
  ),
);
const visibleDownloadFiles = computed(() =>
  isReportStep.value
    ? []
    : visibleFiles.value.filter((file) => file !== reportHtmlFile.value),
);
const resultLogs = computed(() =>
  props.logs?.length ? props.logs : props.result?.logs || [],
);
const hasVisualResult = computed(
  () =>
    imageKeys.value.length > 0 ||
    tableKeys.value.length > 0 ||
    visibleFiles.value.length > 0,
);

const resultItems = computed<ResultItem[]>(() => {
  const items: ResultItem[] = [];
  if (reportHtmlFile.value) {
    items.push({
      id: 'report-preview',
      icon: 'lucide:file-text',
      key: reportHtmlFile.value.path,
      kind: 'report',
      label: '报告预览',
      section: '报告',
    });
  }
  for (const imageKey of imageKeys.value) {
    items.push({
      id: `image-${imageKey}`,
      icon: 'lucide:image',
      key: imageKey,
      kind: 'image',
      label: formatResultLabel(imageKey),
      section: '图像',
    });
  }
  for (const tableKey of tableKeys.value) {
    items.push({
      id: `table-${tableKey}`,
      icon: 'lucide:table',
      key: tableKey,
      kind: 'table',
      label: formatResultLabel(tableKey),
      section: '表格',
    });
  }
  for (const file of visibleDownloadFiles.value) {
    items.push({
      id: `file-${file.path}`,
      icon: 'lucide:file',
      key: file.path,
      kind: 'file',
      label: file.name,
      section: '文件',
    });
  }
  return items;
});

const resultSections = computed(() => {
  const sections: Array<{ items: ResultItem[]; name: string }> = [];
  for (const item of resultItems.value) {
    const section = sections.find((entry) => entry.name === item.section);
    if (section) {
      section.items.push(item);
    } else {
      sections.push({ name: item.section, items: [item] });
    }
  }
  return sections;
});

const activeResult = computed(
  () =>
    resultItems.value.find((item) => item.id === activeResultId.value) ||
    resultItems.value[0],
);
const activeFile = computed(() =>
  visibleDownloadFiles.value.find(
    (file) => file.path === activeResult.value?.key,
  ),
);
const showResultNav = computed(
  () => !isReportStep.value && resultItems.value.length > 1,
);

const prerequisiteSteps = computed(() => {
  if (!props.steps || props.steps.length === 0) return [];
  const currentIdx =
    typeof props.stepIndex === 'number'
      ? props.stepIndex
      : props.steps.findIndex((s) => s.stepType === props.stepType);
  const limit = currentIdx > 0 ? currentIdx : props.steps.length;
  return props.steps.slice(0, limit).map((step, idx) => ({
    index: idx,
    label: STEP_LABELS[step.stepType] || step.stepType,
    status: step.status,
    done: step.status === 'completed' || step.status === 'skipped',
  }));
});

watch(
  resultItems,
  (items) => {
    if (!items.length) {
      activeResultId.value = '';
      return;
    }
    if (!items.some((item) => item.id === activeResultId.value)) {
      activeResultId.value = items[0]?.id || '';
    }
  },
  { immediate: true },
);

watch(activeResultId, () => {
  tableSearchKeyword.value = '';
});

const exportTableDataAsFile = (tableKey: string) => {
  const table = getTable(tableKey);
  const cols = table.columns || [];
  const rows = table.data || [];
  if (!cols.length && !rows.length) {
    message.warning('当前表格暂无可导出数据');
    return;
  }
  const escapeCell = (val: unknown) =>
    val === null || val === undefined
      ? ''
      : String(val).replace(/\r?\n|\t/g, ' ');
  const content = [
    cols.map(escapeCell).join('\t'),
    ...rows.map((row) => cols.map((col) => escapeCell(row[col])).join('\t')),
  ].join('\n');
  const blob = new Blob([`\uFEFF${content}`], {
    type: 'text/tab-separated-values;charset=utf-8;',
  });
  triggerBlobDownload(
    blob,
    `${tableKey === 'top_markers' ? 'all_cluster_marker' : tableKey}.xls`,
  );
};

const downloadResultTable = async (tableKey: string) => {
  tableDownloadLoading.value = true;
  try {
    if (tableKey === 'top_markers' || props.stepType === 'marker_gene') {
      const markerFile = fileList.value.find(
        (file) =>
          file.name === 'all_cluster_marker.xls' ||
          file.path?.endsWith('all_cluster_marker.xls'),
      );
      if (markerFile?.path) {
        await downloadPipelineFile(
          markerFile.path,
          markerFile.name || 'all_cluster_marker.xls',
        );
        return;
      }
    }
    exportTableDataAsFile(tableKey);
  } catch {
    exportTableDataAsFile(tableKey);
  } finally {
    tableDownloadLoading.value = false;
  }
};

const saveFile = async (url: string, name: string) => {
  try {
    await downloadPipelineFile(url, name);
  } catch (error: any) {
    message.error(error?.message || error?.msg || '文件下载失败');
  }
};

const openReportPreview = () => {
  if (!reportHtmlFile.value) return;
  void showFilePreview(reportHtmlFile.value.path, '报告预览');
};

const downloadReportResults = async () => {
  await downloadReportResultsByPipeline(props.pipelineId, props.params);
};
</script>

<template>
  <div class="step-result-panel">
    <ResultLogConsole
      v-if="loading || (!hasVisualResult && resultLogs.length > 0)"
      :loading="Boolean(loading)"
      :logs="resultLogs"
    />

    <Empty
      v-else-if="!result"
      description="执行步骤后查看结果"
      class="empty-state"
    >
      <template #image>
        <Icon icon="lucide:line-chart" class="empty-icon" />
      </template>
      <div v-if="prerequisiteSteps.length > 0" class="pre-run-guide">
        <div class="pre-run-guide-header">
          <Icon icon="lucide:clipboard-check" />
          <span>前置步骤就绪检查</span>
        </div>
        <div class="pre-run-checklist">
          <button
            v-for="item in prerequisiteSteps"
            :key="item.index"
            type="button"
            class="pre-run-check-item"
            :class="{ done: item.done }"
            @click="emit('selectStep', item.index)"
          >
            <Icon
              :icon="item.done ? 'lucide:check-circle-2' : 'lucide:clock-3'"
            />
            <span>{{ item.index + 1 }}. {{ item.label }}</span>
          </button>
        </div>
        <div v-if="canRun" class="pre-run-cta">
          <Button type="primary" @click="emit('runStep')">
            <Icon icon="lucide:play" />
            立即执行当前步骤
          </Button>
        </div>
      </div>
    </Empty>

    <div v-else class="result-content">
      <ResultStatsStrip :result="result" :step-type="stepType" />

      <div v-if="hasVisualResult" class="result-browser">
        <section class="result-viewer">
          <div v-if="activeResult" class="result-viewer-header">
            <div class="result-viewer-title">
              <Icon :icon="activeResult.icon" class="result-viewer-icon" />
              <template v-if="showResultNav">
                <select
                  v-model="activeResultId"
                  aria-label="切换分析结果"
                  class="result-select"
                >
                  <optgroup
                    v-for="section in resultSections"
                    :key="section.name"
                    :label="`${section.name} (${section.items.length})`"
                  >
                    <option
                      v-for="item in section.items"
                      :key="item.id"
                      :value="item.id"
                    >
                      {{ item.label }}
                    </option>
                  </optgroup>
                </select>
                <span class="result-count-tag font-mono-code">
                  共 {{ resultItems.length }} 项
                </span>
              </template>
              <span v-else>{{ activeResult.label }}</span>
            </div>
            <div class="result-viewer-actions">
              <template v-if="activeResult.kind === 'table'">
                <Input
                  v-model:value="tableSearchKeyword"
                  allow-clear
                  size="small"
                  placeholder="搜索基因 / Cluster..."
                  class="table-search-input"
                >
                  <template #prefix>
                    <Icon icon="lucide:search" />
                  </template>
                </Input>
                <Button
                  size="small"
                  :loading="tableDownloadLoading"
                  @click="downloadResultTable(activeResult.key)"
                >
                  <Icon icon="lucide:download" />
                  下载表格
                </Button>
              </template>

              <template v-else-if="activeResult.kind === 'image'">
                <Button
                  size="small"
                  :disabled="!imageViewerRef?.hasImage"
                  @click="imageViewerRef?.openPreview()"
                >
                  <Icon icon="lucide:zoom-in" />
                  放大
                </Button>
                <Button
                  size="small"
                  :disabled="!imageViewerRef?.hasImage"
                  @click="imageViewerRef?.downloadCurrent()"
                >
                  <Icon icon="lucide:download" />
                  下载图片
                </Button>
              </template>

              <Button
                v-if="pipelineId && !isReportStep"
                size="small"
                @click="fileBrowserOpen = true"
              >
                <Icon icon="lucide:folder-search" />
                全部文件
              </Button>
            </div>
          </div>

          <div
            v-if="activeResult?.kind === 'report' && reportHtmlFile"
            class="report-preview-launcher"
          >
            <Icon icon="lucide:file-text" />
            <div class="report-preview-copy">
              <div class="report-preview-title">HTML 报告已生成</div>
              <div class="report-preview-desc">
                点击按钮在右侧抽屉中预览完整报告，或打包下载分析结果。
              </div>
            </div>
            <div class="report-preview-actions">
              <Button type="primary" @click="openReportPreview">
                <Icon icon="lucide:external-link" />
                预览报告
              </Button>
              <Button
                :loading="reportDownloadLoading"
                @click="downloadReportResults"
              >
                <Icon icon="lucide:download" />
                下载报告
              </Button>
              <Button @click="fileBrowserOpen = true">
                <Icon icon="lucide:folder-search" />
                查看全部文件
              </Button>
            </div>
          </div>

          <ResultImageViewer
            v-else-if="activeResult?.kind === 'image'"
            ref="imageViewerRef"
            :active-key="activeResult.key"
            :active-label="activeResult.label"
            compare-key=""
            :compare-mode="false"
            :images="result?.images || {}"
            :version-tag="resultVersion"
          />

          <ResultTableViewer
            v-else-if="activeResult?.kind === 'table'"
            :columns="getTable(activeResult.key).columns"
            :data="getTable(activeResult.key).data"
            :search-keyword="tableSearchKeyword"
            :table-key="activeResult.key"
          />

          <div
            v-else-if="activeResult?.kind === 'file' && activeFile"
            class="file-list"
          >
            <div class="file-item">
              <div class="file-info">
                <Icon icon="lucide:file" />
                <div>
                  <div class="file-name">{{ activeFile.name }}</div>
                  <div class="file-path">{{ activeFile.path }}</div>
                </div>
              </div>
              <Button
                size="small"
                type="link"
                @click="
                  activeFile.type === 'html' || activeFile.name.endsWith('.html')
                    ? showFilePreview(activeFile.path, activeFile.name)
                    : saveFile(activeFile.path, activeFile.name)
                "
              >
                <Icon icon="lucide:download" />
                {{
                  activeFile.type === 'html' || activeFile.name.endsWith('.html')
                    ? '打开'
                    : '下载'
                }}
              </Button>
            </div>
          </div>
        </section>
      </div>
    </div>

    <Drawer
      v-model:open="reportPreviewOpen"
      :title="filePreviewTitle"
      placement="right"
      :width="reportPreviewDrawerWidth"
      destroy-on-close
      class="report-preview-drawer"
    >
      <Spin v-if="filePreviewLoading" />
      <iframe
        v-else-if="filePreviewSrc"
        class="report-preview-frame"
        :src="filePreviewSrc"
        :title="filePreviewTitle"
        sandbox="allow-scripts allow-downloads"
      />
    </Drawer>

    <ResultFilesDrawer
      v-model:open="fileBrowserOpen"
      :pipeline-id="pipelineId"
      @preview="(url, name) => void showFilePreview(url, name)"
    />
  </div>
</template>

<style scoped>
.step-result-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 0 16px 16px;
  overflow-y: auto;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  padding: 24px 16px;
}

.empty-icon {
  font-size: 56px;
  color: var(--workbench-text-muted);
}

.pre-run-guide {
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: center;
  width: 100%;
  max-width: 560px;
  padding: 16px 18px;
  margin-top: 14px;
  text-align: left;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: 10px;
}

.pre-run-guide-header {
  display: flex;
  gap: 6px;
  align-items: center;
  width: 100%;
  font-size: 13px;
  font-weight: 600;
  color: var(--workbench-text);
}

.pre-run-guide-header :deep(svg) {
  font-size: 16px;
  color: hsl(var(--primary));
}

.pre-run-checklist {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  width: 100%;
}

.pre-run-check-item {
  display: inline-flex;
  gap: 5px;
  align-items: center;
  padding: 5px 10px;
  font-size: 12px;
  color: var(--workbench-text-muted);
  cursor: pointer;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: 6px;
}

.pre-run-check-item:hover {
  color: hsl(var(--primary));
  border-color: hsl(var(--primary));
}

.pre-run-check-item.done {
  color: hsl(var(--success));
  background-color: var(--workbench-success-soft);
  border-color: var(--workbench-success-border);
}

.pre-run-cta {
  display: flex;
  justify-content: flex-end;
  width: 100%;
  padding-top: 4px;
}

.result-content {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-width: 100%;
  min-height: 0;
}

.result-browser {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 520px;
}

.result-viewer {
  flex: 1;
  min-width: 0;
  max-width: 100%;
  padding: 12px;
  overflow: auto;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.result-viewer-header {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 12px;
  margin-bottom: 12px;
  border-bottom: 1px solid var(--workbench-border);
}

.result-viewer-title {
  display: flex;
  gap: 8px;
  align-items: center;
  min-width: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--workbench-text);
}

.result-viewer-icon {
  flex: none;
  font-size: 16px;
  color: var(--swiss-signal);
}

.result-select {
  height: 30px;
  min-width: 210px;
  max-width: 320px;
  padding: 0 28px 0 10px;
  font-size: 13px;
  font-weight: 600;
  color: var(--workbench-text);
  cursor: pointer;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border-strong);
  border-radius: var(--radius-control);
  outline: none;
  transition:
    border-color 150ms var(--ease-workbench),
    background-color 150ms var(--ease-workbench);
}

.result-select:hover,
.result-select:focus {
  background-color: var(--workbench-surface);
  border-color: var(--swiss-signal);
}

.result-count-tag {
  flex: none;
  padding: 2px 7px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--workbench-text-muted);
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.result-viewer-actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.result-viewer-actions :deep(.ant-btn) {
  display: inline-flex;
  gap: 6px;
  align-items: center;
}

.table-search-input {
  width: 180px;
}

.compare-image-select {
  height: 24px;
  padding: 0 8px;
  font-size: 12px;
  color: var(--workbench-text);
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: 4px;
}

.report-preview-frame {
  width: 100%;
  height: min(780px, calc(100vh - 112px));
  background-color: #fff;
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.report-preview-launcher {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  align-items: center;
  min-height: 220px;
  padding: 24px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.report-preview-launcher > :deep(svg) {
  font-size: 32px;
  color: hsl(var(--primary));
}

.report-preview-copy {
  flex: 1 1 220px;
  min-width: 220px;
}

.report-preview-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--workbench-text);
}

.report-preview-desc {
  margin-top: 4px;
  font-size: 13px;
  color: var(--workbench-text-muted);
}

.report-preview-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-left: auto;
}

.file-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.file-item {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.file-info {
  display: flex;
  gap: 8px;
  align-items: center;
  min-width: 0;
}

.file-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--workbench-text);
}

.file-path {
  max-width: 420px;
  overflow: hidden;
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--workbench-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
