<script lang="ts" setup>
/**
 * 单细胞分析流程列表页
 * 新建分析 / 历史分析列表
 */
import type { PipelineStatusView } from './components/PipelineDetailModal.vue';
import type { PipelineState } from './types/pipeline';

import { computed, onActivated, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { useRouter } from 'vue-router';

import { Page } from '@vben/common-ui';
import { useTabs } from '@vben/hooks';

import { Icon } from '@iconify/vue';
import {
  Button,
  message,
  Modal,
  Progress,
  Spin,
  Table,
  Tag,
  Typography,
} from 'antdv-next';

import { deletePipelineApi, listPipelinePageApi } from '#/api/sc-pipeline';
import { formatDateTime } from '#/shared';

import CreatePipelineModal from './components/CreatePipelineModal.vue';
import EditPipelineModal from './components/EditPipelineModal.vue';
import PipelineDetailModal from './components/PipelineDetailModal.vue';
import PipelineFiltersBar from './components/PipelineFiltersBar.vue';
import { useFilePreview } from './composables/useFilePreview';
import { useReportDownload } from './composables/useReportDownload';
import { STEP_DEFINITIONS } from './config/stepSchemas';
import { STEP_LABELS, STEP_ORDER } from './types/pipeline';

const router = useRouter();
const { setTabTitle } = useTabs();
const LIST_TAB_TITLE = '单细胞分析';

const loading = ref(false);
const pipelines = ref<PipelineState[]>([]);
let pipelinesLoaded = false;

const { downloadReportResults, reportDownloadLoading } = useReportDownload();
const {
  filePreviewLoading: reportPreviewLoading,
  filePreviewOpen: reportPreviewOpen,
  filePreviewSrc: reportPreviewSrc,
  showFilePreview,
} = useFilePreview('报告预览');

const syncListTabTitle = () => {
  void setTabTitle(LIST_TAB_TITLE);
};

const workflowSteps = computed(() =>
  STEP_ORDER.map((stepType, index) => ({
    index: index + 1,
    label: STEP_LABELS[stepType],
    icon: STEP_DEFINITIONS[stepType]?.icon || 'lucide:settings',
    description: STEP_DEFINITIONS[stepType]?.description || '',
  })),
);

const statusMap: Record<string, PipelineStatusView> = {
  created: { color: 'default', icon: 'lucide:clock-3', text: '待开始' },
  queued: { color: 'processing', icon: 'lucide:clock-3', text: '排队中' },
  running: { color: 'processing', icon: 'lucide:loader-circle', text: '进行中' },
  in_progress: { color: 'processing', icon: 'lucide:loader-circle', text: '进行中' },
  completed: { color: 'success', icon: 'lucide:check-circle-2', text: '已完成' },
  paused: { color: 'warning', icon: 'lucide:pause-circle', text: '已暂停' },
  error: { color: 'error', icon: 'lucide:alert-circle', text: '失败' },
  failed: { color: 'error', icon: 'lucide:alert-circle', text: '失败' },
};
const defaultPipelineStatus = statusMap.created as PipelineStatusView;

const getPipelineStatusKey = (pipeline: any) => {
  const steps = Array.isArray(pipeline.steps) ? pipeline.steps : [];
  if (
    pipeline.status === 'queued' ||
    steps.some((step: any) => step.status === 'queued')
  ) {
    return 'queued';
  }
  if (
    steps.some((step: any) => step.status === 'error' || step.status === 'failed')
  ) {
    return 'error';
  }
  if (
    steps.length > 0 &&
    steps.every(
      (step: any) => step.status === 'completed' || step.status === 'skipped',
    )
  ) {
    return 'completed';
  }
  if (
    pipeline.status === 'running' ||
    pipeline.status === 'in_progress' ||
    steps.some(
      (step: any) => step.status === 'running' || step.status === 'completed',
    )
  ) {
    return 'running';
  }
  if (pipeline.status === 'error' || pipeline.status === 'failed') {
    return 'error';
  }
  return pipeline.status || 'created';
};

const getPipelineStatus = (pipeline: any): PipelineStatusView => {
  return statusMap[getPipelineStatusKey(pipeline)] || defaultPipelineStatus;
};

const getCompletedCount = (pipeline: any) =>
  pipeline.steps.filter(
    (step: any) => step.status === 'completed' || step.status === 'skipped',
  ).length;

const getProgressPercent = (pipeline: any) => {
  if (pipeline.steps.length === 0) return 0;
  return Math.round((getCompletedCount(pipeline) / pipeline.steps.length) * 100);
};

const getProgress = (pipeline: any) => {
  if (pipeline.steps.length === 0) return '0/0';
  return `${getCompletedCount(pipeline)}/${pipeline.steps.length}`;
};

const getCurrentStepLabel = (pipeline: any) => {
  const idx = Math.min(pipeline.currentStep, pipeline.steps.length - 1);
  const step = pipeline.steps[idx];
  return step
    ? STEP_LABELS[step.stepType as keyof typeof STEP_LABELS] || step.stepType
    : '未知';
};

const getReportFile = (pipeline: any, type: 'html' | 'zip') => {
  const reportStep = pipeline.steps.find(
    (step: any) => step.stepType === 'report',
  );
  return reportStep?.result?.files?.find((file: any) => file.type === type);
};

const hasReport = (pipeline: any) =>
  Boolean(getReportFile(pipeline, 'html') || getReportFile(pipeline, 'zip'));

const viewReport = async (pipeline: PipelineState) => {
  const report = getReportFile(pipeline, 'html');
  if (!report) return;
  await showFilePreview(report.path, '报告预览');
};

const filterForm = reactive({
  keyword: '',
  status: undefined as string | undefined,
  stepType: undefined as string | undefined,
  species: undefined as string | undefined,
  report: undefined as string | undefined,
});

const hasActiveFilters = computed(() =>
  Boolean(
    filterForm.keyword.trim() ||
      filterForm.status ||
      filterForm.stepType ||
      filterForm.species ||
      filterForm.report,
  ),
);

const resetFilters = () => {
  Object.assign(filterForm, {
    keyword: '',
    status: undefined,
    stepType: undefined,
    species: undefined,
    report: undefined,
  });
};

const pipelineTableColumns = [
  { title: '项目名称', dataIndex: 'name', key: 'name', width: 240, fixed: 'left' },
  { title: '状态', key: 'status', width: 120 },
  { title: '当前步骤', key: 'currentStep', width: 140 },
  { title: '分析进度', key: 'progress', width: 180 },
  { title: '样本物种', dataIndex: 'species', key: 'species', width: 120 },
  { title: '最近更新时间', key: 'updatedAt', width: 180 },
  { title: '报告状态', key: 'report', width: 120 },
  { title: '操作', key: 'action', width: 230, fixed: 'right' },
] as any[];

const tablePagination = reactive({
  current: 1,
  pageSize: 20,
  total: 0,
  showSizeChanger: true,
  showTotal: (total: number) => `共 ${total} 个项目`,
  onChange: (page: number, pageSize: number) => {
    tablePagination.current = page;
    tablePagination.pageSize = pageSize;
    void fetchPipelines();
  },
});

const pipelineStats = computed(() => {
  const completed = pipelines.value.filter(
    (pipeline) => getPipelineStatusKey(pipeline) === 'completed',
  ).length;
  const running = pipelines.value.filter(
    (pipeline) => getPipelineStatusKey(pipeline) === 'running',
  ).length;
  return {
    total: tablePagination.total,
    running,
    completed,
  };
});

let filterTimer: ReturnType<typeof setTimeout> | undefined;
watch(filterForm, () => {
  clearTimeout(filterTimer);
  filterTimer = setTimeout(() => {
    tablePagination.current = 1;
    void fetchPipelines();
  }, 300);
});
onBeforeUnmount(() => clearTimeout(filterTimer));

const tableScroll = { x: 1330 };
const getPipelineRowKey = (record: any) => String(record.id);

// 弹窗状态
const detailModalVisible = ref(false);
const detailPipeline = ref<null | PipelineState>(null);
const createModalVisible = ref(false);
const editModalVisible = ref(false);
const editingPipeline = ref<null | PipelineState>(null);

const showDetailModal = (pipeline: PipelineState) => {
  detailPipeline.value = pipeline;
  detailModalVisible.value = true;
};

const closeDetailModal = () => {
  detailModalVisible.value = false;
  detailPipeline.value = null;
};

const showEditModal = (pipeline: PipelineState) => {
  editingPipeline.value = pipeline;
  editModalVisible.value = true;
};

const openPipelineWorkspace = (id: number | string) => {
  const pipelineId = String(id);
  void router.push({
    name: 'ScPipelineDetail',
    params: { id: pipelineId },
    query: { pageKey: `sc-pipeline-${pipelineId}` },
  });
};

const handleOpen = (id: string) => {
  closeDetailModal();
  openPipelineWorkspace(id);
};

const handleCreated = async (pipelineId: string) => {
  await fetchPipelines();
  openPipelineWorkspace(pipelineId);
};

const handleUpdated = async (pipelineId: string) => {
  await fetchPipelines();
  if (detailPipeline.value?.id === pipelineId) {
    detailPipeline.value =
      pipelines.value.find((pipeline) => pipeline.id === pipelineId) || null;
  }
};

let listRequest = 0;
const fetchPipelines = async (forceOrEvent: boolean | Event = true) => {
  const force = typeof forceOrEvent === 'boolean' ? forceOrEvent : true;
  if (!force && pipelinesLoaded) {
    return;
  }
  const request = ++listRequest;
  loading.value = true;
  try {
    const response: any = await listPipelinePageApi({
      page: tablePagination.current,
      page_size: tablePagination.pageSize,
      keyword: filterForm.keyword.trim() || undefined,
      status: filterForm.status,
      step_type: filterForm.stepType,
      species: filterForm.species,
      report: filterForm.report,
    });
    if (request !== listRequest) return;
    const list = Array.isArray(response) ? response : response?.items || [];
    tablePagination.total = Array.isArray(response)
      ? list.length
      : (response?.total ?? list.length);
    pipelines.value = list.map((p: any) => ({
      id: String(p.id),
      name: p.name,
      description: p.description,
      dataPath: p.data_path,
      species: p.species,
      metadata: p.metadata_json || {},
      currentStep: p.current_step,
      status: p.status,
      isMultiSample: p.is_multi_sample,
      steps: (p.steps || []).map((s: any) => ({
        stepType: s.step_type,
        status: s.status,
        params: s.params || {},
        result: s.result_data,
      })),
      createdAt: new Date(p.created_at),
      updatedAt: new Date(p.updated_at),
    }));
    pipelinesLoaded = true;
  } catch {
    if (request === listRequest) message.error('加载失败');
  } finally {
    if (request === listRequest) loading.value = false;
  }
};

const handleDelete = (pipeline: PipelineState) => {
  Modal.confirm({
    title: '确认删除',
    content: `确定要删除「${pipeline.name}」吗？此操作不可恢复。`,
    okType: 'danger',
    async onOk() {
      await deletePipelineApi(pipeline.id);
      message.success('已删除');
      if (detailPipeline.value?.id === pipeline.id) {
        closeDetailModal();
      }
      void fetchPipelines();
    },
  });
};

const formatDate = (date: Date) => formatDateTime(date);

onMounted(() => {
  syncListTabTitle();
  void fetchPipelines(true);
});

onActivated(() => {
  syncListTabTitle();
  void fetchPipelines(false);
});
</script>

<template>
  <Page
    auto-content-height
    class="sc-pipeline-list"
    content-class="sc-pipeline-page-content"
  >
    <div class="page-shell">
      <div class="page-header">
        <div class="header-left">
          <h1 class="page-title">
            <Icon icon="lucide:dna" class="title-icon" />
            单细胞分析
          </h1>
          <Typography.Text type="secondary">
            基于 10x CellRanger 数据的交互式 scRNA-seq 分析流程
          </Typography.Text>
        </div>
        <div class="summary-strip">
          <div class="summary-item">
            <span class="summary-value">{{ pipelineStats.total }}</span>
            <span class="summary-label">分析项目</span>
          </div>
          <div class="summary-item">
            <span class="summary-value">{{ pipelineStats.running }}</span>
            <span class="summary-label">本页进行中</span>
          </div>
          <div class="summary-item">
            <span class="summary-value">{{ pipelineStats.completed }}</span>
            <span class="summary-label">本页已完成</span>
          </div>
        </div>
        <Button type="primary" size="large" @click="createModalVisible = true">
          <Icon icon="lucide:plus" />
          新建分析
        </Button>
      </div>

      <div class="workbench-frame">
        <Spin :spinning="loading" wrapper-class-name="workbench-spin">
          <div
            v-if="!loading && tablePagination.total === 0 && !hasActiveFilters"
            class="first-run-panel"
          >
            <div class="first-run-main">
              <div class="onboarding-icon">
                <Icon icon="lucide:dna" />
              </div>
              <div>
                <div class="first-run-title">创建第一个单细胞分析项目</div>
                <div class="first-run-desc">
                  点击右上角“新建分析”，从服务器项目编号选择 CellRanger
                  输出目录，补充物种和平台类型后进入交互式分析流程。
                </div>
              </div>
            </div>

            <div class="starter-grid">
              <div class="starter-card">
                <Icon icon="lucide:folder-kanban" />
                <span>数据来源</span>
                <strong>10x CellRanger 项目目录</strong>
              </div>
              <div class="starter-card">
                <Icon icon="lucide:sliders-horizontal" />
                <span>交互流程</span>
                <strong>逐步配置参数并运行</strong>
              </div>
              <div class="starter-card">
                <Icon icon="lucide:file-bar-chart-2" />
                <span>结果输出</span>
                <strong>进度、日志和报告下载</strong>
              </div>
            </div>

            <div class="empty-workflow">
              <div
                v-for="step in workflowSteps"
                :key="step.label"
                class="empty-workflow-step"
              >
                <span>{{ step.index }}</span>
                {{ step.label }}
              </div>
            </div>
          </div>

          <section v-else class="project-table-panel">
            <PipelineFiltersBar
              v-model:keyword="filterForm.keyword"
              v-model:report="filterForm.report"
              v-model:species="filterForm.species"
              v-model:status="filterForm.status"
              v-model:step-type="filterForm.stepType"
              :has-active-filters="hasActiveFilters"
              @refresh="fetchPipelines(true)"
              @reset="resetFilters"
            />

            <Table
              class="project-table"
              :columns="pipelineTableColumns"
              :data-source="pipelines"
              :pagination="tablePagination"
              :row-key="getPipelineRowKey"
              :scroll="tableScroll"
              size="middle"
            >
              <template #bodyCell="{ column, record }">
                <template v-if="column.key === 'name'">
                  <button
                    class="project-name-button"
                    type="button"
                    @click="showDetailModal(record as PipelineState)"
                  >
                    <span>{{ record.name }}</span>
                    <small>{{ record.description || '暂无项目描述' }}</small>
                  </button>
                </template>

                <template v-else-if="column.key === 'status'">
                  <Tag :color="getPipelineStatus(record).color">
                    <Icon :icon="getPipelineStatus(record).icon" />
                    {{ getPipelineStatus(record).text }}
                  </Tag>
                </template>

                <template v-else-if="column.key === 'currentStep'">
                  <span class="table-strong">{{
                    getCurrentStepLabel(record)
                  }}</span>
                </template>

                <template v-else-if="column.key === 'progress'">
                  <div class="table-progress">
                    <Progress
                      :percent="getProgressPercent(record)"
                      :show-info="false"
                      :stroke-width="6"
                    />
                    <span>{{ getProgress(record) }}</span>
                  </div>
                </template>

                <template v-else-if="column.key === 'species'">
                  <span>{{ record.species || '-' }}</span>
                </template>

                <template v-else-if="column.key === 'updatedAt'">
                  <span class="table-muted">{{
                    formatDate(record.updatedAt)
                  }}</span>
                </template>

                <template v-else-if="column.key === 'report'">
                  <Tag :color="hasReport(record) ? 'success' : 'default'">
                    {{ hasReport(record) ? '可下载' : '未生成' }}
                  </Tag>
                </template>

                <template v-else-if="column.key === 'action'">
                  <div class="table-actions">
                    <Button
                      size="small"
                      type="link"
                      @click="showDetailModal(record as PipelineState)"
                    >
                      详情
                    </Button>
                    <Button
                      size="small"
                      type="link"
                      @click="handleOpen(record.id)"
                    >
                      <Icon icon="lucide:external-link" />
                      <span>进入流程</span>
                    </Button>
                    <Button
                      size="small"
                      type="link"
                      danger
                      @click="handleDelete(record as PipelineState)"
                    >
                      <Icon icon="lucide:trash-2" />
                      <span>删除</span>
                    </Button>
                  </div>
                </template>
              </template>
            </Table>
          </section>
        </Spin>
      </div>
    </div>

    <PipelineDetailModal
      v-model:open="detailModalVisible"
      :current-step-label="
        detailPipeline ? getCurrentStepLabel(detailPipeline) : ''
      "
      :has-any-report="detailPipeline ? hasReport(detailPipeline) : false"
      :has-html-report="
        detailPipeline ? Boolean(getReportFile(detailPipeline, 'html')) : false
      "
      :pipeline="detailPipeline"
      :progress-percent="
        detailPipeline ? getProgressPercent(detailPipeline) : 0
      "
      :progress-text="detailPipeline ? getProgress(detailPipeline) : '0/0'"
      :report-download-loading="reportDownloadLoading"
      :status="
        detailPipeline
          ? getPipelineStatus(detailPipeline)
          : defaultPipelineStatus
      "
      :updated-at-text="
        detailPipeline ? formatDate(detailPipeline.updatedAt) : '-'
      "
      @close="closeDetailModal"
      @download-report="downloadReportResults"
      @edit="showEditModal"
      @open-workspace="handleOpen"
      @view-report="viewReport"
    />

    <Modal
      v-model:open="reportPreviewOpen"
      title="报告预览"
      :footer="null"
      width="90vw"
      destroy-on-close
    >
      <Spin v-if="reportPreviewLoading" />
      <iframe
        v-else-if="reportPreviewSrc"
        :src="reportPreviewSrc"
        title="报告预览"
        sandbox="allow-scripts allow-downloads"
        style="width: 100%; height: 75vh; border: 0"
      ></iframe>
    </Modal>

    <CreatePipelineModal
      v-model:open="createModalVisible"
      :workflow-steps="workflowSteps"
      @created="handleCreated"
    />

    <EditPipelineModal
      v-model:open="editModalVisible"
      :pipeline="editingPipeline"
      @updated="handleUpdated"
    />
  </Page>
</template>

<style scoped>
.sc-pipeline-list {
  min-height: 100%;
  background-color: var(--workbench-bg-layout);
}

:deep(.sc-pipeline-page-content) {
  display: flex;
  flex-direction: column;
  padding: 10px 12px 12px;
  overflow: hidden;
}

.page-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  width: 100%;
  min-height: 0;
  margin: 0;
}

.page-header {
  display: flex;
  gap: 18px;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  margin-bottom: 12px;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border-strong);
  border-radius: var(--radius-card);
}

.header-left {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.page-title {
  display: flex;
  gap: 10px;
  align-items: center;
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: var(--workbench-text);
  letter-spacing: -0.02em;
}

.title-icon {
  font-size: 22px;
  color: var(--swiss-signal);
}

.summary-strip {
  display: flex;
  flex: 1;
  justify-content: flex-end;
  margin-left: 24px;
}

.summary-item {
  min-width: 108px;
  padding: 8px 14px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-right: 0;
}

.summary-item:first-child {
  border-radius: var(--radius-control) 0 0 var(--radius-control);
}

.summary-item:last-child {
  border-right: 1px solid var(--workbench-border);
  border-radius: 0 var(--radius-control) var(--radius-control) 0;
}

.summary-value {
  display: block;
  font-family: var(--font-mono);
  font-size: 20px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1;
  color: var(--workbench-text);
}

.summary-label {
  display: block;
  margin-top: 6px;
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.workbench-frame {
  flex: 1;
  min-height: 0;
}

:deep(.workbench-spin),
:deep(.workbench-spin .ant-spin-container) {
  height: 100%;
  min-height: 0;
}

.first-run-panel {
  padding: 24px;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.first-run-main {
  display: grid;
  grid-template-columns: 48px minmax(0, 760px);
  gap: 16px;
  align-items: center;
}

.first-run-title {
  font-size: 20px;
  font-weight: 700;
  color: var(--workbench-text);
}

.first-run-desc {
  max-width: 760px;
  margin-top: 7px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--workbench-text-muted);
}

.onboarding-icon {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 48px;
  height: 48px;
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
  border: 1px solid var(--workbench-primary-border);
  border-radius: var(--radius-control);
}

.onboarding-icon :deep(svg) {
  margin: 0;
  font-size: 28px;
  color: currentcolor;
}

.starter-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 24px;
}

.starter-card {
  min-width: 0;
  padding: 14px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.starter-card :deep(svg) {
  margin: 0 0 10px;
  font-size: 22px;
  color: hsl(var(--primary));
}

.starter-card span,
.starter-card strong {
  display: block;
}

.starter-card span {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.starter-card strong {
  margin-top: 6px;
  overflow: hidden;
  font-size: 14px;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.empty-workflow {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 8px;
  padding-top: 20px;
  margin-top: 24px;
  border-top: 1px solid var(--workbench-border);
}

.empty-workflow-step {
  display: flex;
  gap: 6px;
  align-items: center;
  min-width: 0;
  padding: 8px 9px;
  overflow: hidden;
  font-size: 12px;
  color: var(--workbench-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.empty-workflow-step span {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--swiss-signal);
  background-color: var(--workbench-primary-soft);
  border: 1px solid var(--workbench-primary-border);
  border-radius: var(--radius-control);
}

.project-table-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.project-table {
  flex: 1;
  min-height: 0;
}

.project-table :deep(.ant-table-wrapper),
.project-table :deep(.ant-spin-nested-loading),
.project-table :deep(.ant-spin-container) {
  height: 100%;
}

.project-table :deep(.ant-table) {
  color: var(--workbench-text);
}

.project-table :deep(.ant-table-thead > tr > th) {
  font-size: 12px;
  font-weight: 600;
  color: var(--workbench-text-muted);
  background-color: var(--workbench-surface-subtle);
}

.project-table :deep(.ant-table-tbody > tr > td) {
  vertical-align: middle;
}

.project-name-button {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-width: 100%;
  padding: 0;
  text-align: left;
  cursor: pointer;
  background: transparent;
  border: 0;
}

.project-name-button span {
  overflow: hidden;
  font-size: 14px;
  font-weight: 600;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-name-button small {
  overflow: hidden;
  font-size: 12px;
  color: var(--workbench-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-name-button:hover span {
  color: hsl(var(--primary));
}

.table-progress {
  display: grid;
  grid-template-columns: minmax(72px, 1fr) auto;
  gap: 8px;
  align-items: center;
}

.table-progress span,
.table-muted {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
}

.table-strong {
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text);
}

.table-actions {
  display: flex;
  gap: 10px;
  align-items: center;
}

.table-actions :deep(.ant-btn) {
  display: inline-flex;
  gap: 3px;
  align-items: center;
  height: 24px;
  padding: 0;
  line-height: 24px;
}

.table-actions :deep(.ant-btn > span) {
  display: inline-flex;
  align-items: center;
}

.table-actions :deep(svg) {
  flex: none;
  margin: 0;
  font-size: 13px;
}

@media (max-width: 1280px) {
  .empty-workflow {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

@media (max-width: 900px) {
  .page-header,
  .summary-strip {
    align-items: flex-start;
    flex-direction: column;
  }

  .first-run-main,
  .starter-grid,
  .empty-workflow {
    grid-template-columns: 1fr;
  }

  .summary-strip {
    width: 100%;
    margin-left: 0;
  }
}
</style>
