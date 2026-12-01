<script lang="ts" setup>
/**
 * 单细胞分析流程详情页
 */
import type { SourceProjectSample } from '#/api/sc-pipeline';

import type { ProjectInfoItem } from '../projectInfo/types';
import type {
  PipelineState,
  PipelineStatusPayload,
  StepState,
  StepType,
} from './types/pipeline';

import {
  computed,
  onActivated,
  onDeactivated,
  onMounted,
  onUnmounted,
  ref,
  watch,
} from 'vue';
import { useRoute, useRouter } from 'vue-router';

import { Page } from '@vben/common-ui';
import { useTabs } from '@vben/hooks';

import { Icon } from '@iconify/vue';
import { message, Spin } from 'antdv-next';

import { resolveProjectInfoApi } from '#/api/project-info';
import {
  cancelStepApi,
  getPipelineApi,
  getPipelineStatusApi,
  getStepApi,
  listPipelinesApi,
  runStepApi,
  savePipelineToMyDataApi,
  streamPipelineEventsApi,
} from '#/api/sc-pipeline';
import { getScPipelinePath } from '#/utils/route-helpers';

import PipelineDetailHeader from './components/PipelineDetailHeader.vue';
import PipelineWorkspace from './components/PipelineWorkspace.vue';
import { mergePipelineStatus } from './composables/mergePipelineStatus';
import { getStepSchema } from './config/stepSchemas';
import { isStepBusy } from './types/pipeline';

const route = useRoute();
const router = useRouter();
const { closeTabByKey, setTabTitle } = useTabs();

const loading = ref(true);
const pipeline = ref<null | PipelineState>(null);
const pipelineOptions = ref<Array<{ label: string; value: string }>>([]);
const switchOptions = computed(() => {
  const current = pipeline.value;
  if (
    current &&
    !pipelineOptions.value.some((item) => item.value === current.id)
  ) {
    return [
      { label: current.name, value: current.id },
      ...pipelineOptions.value,
    ];
  }
  return pipelineOptions.value;
});
const projectInfoCache = new Map<string, null | ProjectInfoItem>();
let statusPollTimer: null | number = null;
let statusStreamController: AbortController | null = null;
const STATUS_POLL_INTERVAL = 3000;

const pipelineId = computed(() => route.params.id as string);
const excludedSamples = computed(
  () =>
    (pipeline.value?.metadata?.excluded_samples || []) as SourceProjectSample[],
);

const openPipelineWorkspace = (id: number | string) => {
  const nextId = String(id);
  router.push({
    name: 'ScPipelineDetail',
    params: { id: nextId },
    query: { pageKey: `sc-pipeline-${nextId}` },
  });
};

const hasRunningStep = (state: null | PipelineState) => {
  if (!state) return false;
  return (
    isStepBusy(state.status) ||
    state.steps.some((step) => isStepBusy(step.status))
  );
};

const stopStatusPolling = () => {
  if (statusPollTimer) {
    window.clearInterval(statusPollTimer);
    statusPollTimer = null;
  }
};

const stopStatusStream = () => {
  if (statusStreamController) {
    statusStreamController.abort();
    statusStreamController = null;
  }
};

let reportDefaultsAppliedForId: null | string = null;

const applyPipelinePayload = async (data: any) => {
  if (String(data.id) !== pipelineId.value) return;
  pipeline.value = transformPipelineData(data);
  if (!pipeline.value) return;
  if (reportDefaultsAppliedForId !== pipeline.value.id) {
    reportDefaultsAppliedForId = pipeline.value.id;
    await applyReportParamDefaults(pipeline.value);
  }
  setTabTitle(`${pipeline.value.name} - 分析流程`);
};

const applyStatusPayload = async (data: PipelineStatusPayload) => {
  const state = pipeline.value;
  if (!state || String(data.id) !== pipelineId.value) return;
  await mergePipelineStatus(state, data, (index) =>
    getStepApi(state.id, index),
  );
};

let polling = false;

const pollOnce = async () => {
  if (!hasRunningStep(pipeline.value)) {
    stopStatusPolling();
    return;
  }
  if (polling) return;
  polling = true;
  try {
    await applyStatusPayload(await getPipelineStatusApi(pipelineId.value));
  } catch (error) {
    console.error('单细胞流程状态更新失败', error);
  } finally {
    polling = false;
  }
};

const startStatusPolling = (immediate = false) => {
  if (immediate) void pollOnce();
  if (statusPollTimer) return;
  statusPollTimer = window.setInterval(() => {
    void pollOnce();
  }, STATUS_POLL_INTERVAL);
};

const startStatusStream = () => {
  if (statusStreamController) return;
  const controller = new AbortController();
  statusStreamController = controller;
  stopStatusPolling();

  streamPipelineEventsApi(
    pipelineId.value,
    {
      onPipeline: async (data) => {
        if (controller.signal.aborted) return;
        await applyStatusPayload(data);
        if (
          statusStreamController === controller &&
          !hasRunningStep(pipeline.value)
        ) {
          stopStatusStream();
        }
      },
      onEnd: () => {
        if (statusStreamController !== controller) return;
        statusStreamController = null;
        if (hasRunningStep(pipeline.value)) {
          startStatusPolling(true);
        }
      },
      onError: () => {
        if (statusStreamController !== controller) return;
        stopStatusStream();
        if (hasRunningStep(pipeline.value)) {
          startStatusPolling(true);
        }
      },
    },
    controller.signal,
  ).catch((error) => {
    if (
      controller.signal.aborted ||
      statusStreamController !== controller ||
      error?.name === 'AbortError'
    ) {
      return;
    }
    statusStreamController = null;
    if (hasRunningStep(pipeline.value)) {
      startStatusPolling(true);
    }
  });
};

const syncStatusPolling = () => {
  if (hasRunningStep(pipeline.value)) {
    startStatusStream();
  } else {
    stopStatusStream();
    stopStatusPolling();
  }
};

const fetchPipeline = async (silent = false) => {
  if (!silent) loading.value = true;
  try {
    const res = await getPipelineApi(pipelineId.value);
    await applyPipelinePayload(res);
    if (pipeline.value) {
      syncStatusPolling();
    } else {
      message.error('流程不存在');
      router.push(getScPipelinePath(router));
    }
  } catch (error) {
    if (!silent) message.error('加载失败');
    console.error(error);
  } finally {
    if (!silent) loading.value = false;
  }
};

let optionRequest = 0;
let optionSearchTimer: ReturnType<typeof setTimeout> | undefined;
const fetchPipelineOptions = async (keyword?: string) => {
  const request = ++optionRequest;
  try {
    const list = await listPipelinesApi(keyword);
    if (request !== optionRequest) return;
    pipelineOptions.value = list.map((item) => ({
      label: item.name,
      value: String(item.id),
    }));
  } catch (error) {
    console.error(error);
  }
};
const searchPipelineOptions = (keyword: string) => {
  clearTimeout(optionSearchTimer);
  optionSearchTimer = setTimeout(() => {
    void fetchPipelineOptions(keyword);
  }, 300);
};

const getDefaultParams = (stepType: StepType) => {
  const schema = getStepSchema(stepType);
  const defaults: Record<string, unknown> = {};
  for (const [key, prop] of Object.entries(schema.properties || {})) {
    if (prop.default !== undefined) defaults[key] = prop.default;
  }
  return defaults;
};

const normalizeStepParams = (
  stepType: StepType,
  params: Record<string, unknown>,
  data: any,
  metadata: Record<string, unknown>,
) => {
  if (stepType === 'cell_annotation') {
    return {
      ...params,
      organism: data.species || metadata.species || params.organism || 'human',
    };
  }
  if (stepType !== 'report') return params;
  const nextParams = { ...params };
  if (!nextParams.project_id) {
    nextParams.project_id = metadata.project_id || data.project_id || '';
  }
  return nextParams;
};

const transformPipelineData = (data: any): PipelineState => {
  const metadata = data.metadata_json || data.metadata || {};
  const samples = (metadata.samples || []).map((sample: any) => {
    const sampleName =
      sample.sample || sample.sampleName || sample.name || sample.folderName;
    return {
      folderName: sample.folderName || sample.sample || sampleName,
      sampleName,
      group: sample.group || sampleName,
      enabled: sample.enabled !== false && sample.valid !== false,
    };
  });

  return {
    id: String(data.id),
    name: data.name,
    description: data.description,
    dataPath: data.data_path,
    species: data.species,
    metadata,
    samples,
    currentStep: data.current_step,
    status: data.status,
    isMultiSample: data.is_multi_sample,
    steps: (data.steps || []).map((step: any) => ({
      stepType: step.step_type as StepType,
      status: step.status,
      params: normalizeStepParams(
        step.step_type as StepType,
        {
          ...getDefaultParams(step.step_type as StepType),
          ...(step.params || {}),
        },
        data,
        metadata,
      ),
      result: step.result_data,
      errorMessage: step.error_message,
      taskId: step.task_id,
      resultVersion: step.result_version,
      completedAt: step.completed_at,
    })),
    createdAt: new Date(data.created_at),
    updatedAt: new Date(data.updated_at),
  };
};

const isEmptyParamValue = (value: unknown) =>
  value === undefined || value === null || String(value).trim() === '';

const firstText = (...values: unknown[]) => {
  for (const value of values) {
    if (!isEmptyParamValue(value)) return String(value).trim();
  }
  return '';
};

const parseDescriptionField = (
  description: string | undefined,
  label: string,
) => {
  if (!description) return '';
  const pattern = new RegExp(`${label}\\s*[：:]\\s*([^；;\\n]+)`);
  return pattern.exec(description)?.[1]?.trim() || '';
};

const resolveReportProjectInfo = async (
  state: PipelineState,
): Promise<null | ProjectInfoItem> => {
  const metadata = (state.metadata || {}) as Record<string, unknown>;
  const metadataProjectInfo = metadata.project_info as
    | ProjectInfoItem
    | undefined;
  if (
    metadataProjectInfo &&
    (metadataProjectInfo.project_no ||
      metadataProjectInfo.project_name ||
      metadataProjectInfo.customer_company)
  ) {
    return metadataProjectInfo;
  }

  const projectNo = firstText(
    parseDescriptionField(state.description, '项目信息编号'),
    metadata.project_id,
    state.id,
  );
  if (!projectNo) return null;
  if (projectInfoCache.has(projectNo)) {
    return projectInfoCache.get(projectNo) || null;
  }

  try {
    const result = await resolveProjectInfoApi(projectNo);
    const item =
      result.items.length === 1 && result.match_type !== 'multiple'
        ? result.items[0] || null
        : null;
    projectInfoCache.set(projectNo, item);
    return item;
  } catch {
    projectInfoCache.set(projectNo, null);
    return null;
  }
};

const applyReportParamDefaults = async (state: PipelineState) => {
  const reportStep = state.steps.find((step) => step.stepType === 'report') as
    | StepState
    | undefined;
  if (!reportStep) return;

  const metadata = (state.metadata || {}) as Record<string, unknown>;
  const projectInfo = await resolveReportProjectInfo(state);
  const projectTitle = firstText(
    projectInfo?.project_name,
    (metadata.project_info as any)?.project_name,
    state.name,
  );
  const customerUnit = firstText(
    projectInfo?.customer_company,
    (metadata.project_info as any)?.customer_company,
    parseDescriptionField(state.description, '客户单位'),
  );
  const customerName = firstText(
    projectInfo?.project_contact_name,
    (metadata.project_info as any)?.project_contact_name,
  );

  const nextParams = { ...reportStep.params };
  if (isEmptyParamValue(nextParams.project_id)) {
    nextParams.project_id = firstText(
      metadata.project_id,
      projectInfo?.project_no,
      state.id,
    );
  }
  if (isEmptyParamValue(nextParams.project_title) && projectTitle) {
    nextParams.project_title = projectTitle;
  }
  if (isEmptyParamValue(nextParams.customer_unit) && customerUnit) {
    nextParams.customer_unit = customerUnit;
  }
  if (isEmptyParamValue(nextParams.customer_name) && customerName) {
    nextParams.customer_name = customerName;
  }
  reportStep.params = nextParams;
};

const handleRunStep = async (
  stepIndex: number,
  params: Record<string, unknown>,
) => {
  if (!pipeline.value) return;
  const step = pipeline.value.steps[stepIndex];
  if (!step) return;

  const previousStatus = step.status;
  const previousResult = step.result ? { ...step.result } : undefined;
  const submittedAt = new Date().toLocaleString('zh-CN', { hour12: false });
  step.status = 'queued';
  step.result = {
    ...(step.result || {}),
    logs: [`[${submittedAt}] 步骤已提交，等待 worker 执行...`],
  };

  try {
    await runStepApi(pipelineId.value, stepIndex, params);
    message.success('步骤已提交执行');
    syncStatusPolling();
  } catch (error: any) {
    step.status = previousStatus;
    step.result = previousResult;
    stopStatusStream();
    stopStatusPolling();
    const detail =
      error?.response?.data?.detail ||
      error?.response?.data?.msg ||
      error?.message;
    message.error(
      typeof detail === 'string' && detail.trim() ? detail : '执行失败',
    );
  }
};

const handleUpdateParams = (
  stepIndex: number,
  params: Record<string, unknown>,
) => {
  if (!pipeline.value) return;
  const step = pipeline.value.steps[stepIndex];
  if (step) step.params = { ...step.params, ...params };
};

const handleCancelStep = async (stepIndex: number) => {
  if (!pipeline.value) return;
  try {
    await cancelStepApi(pipelineId.value, stepIndex);
    stopStatusStream();
    stopStatusPolling();
    message.success('已请求停止步骤执行');
    await applyStatusPayload(await getPipelineStatusApi(pipelineId.value));
    syncStatusPolling();
  } catch (error: any) {
    const detail =
      error?.response?.data?.detail ||
      error?.response?.data?.msg ||
      error?.message;
    message.error(
      typeof detail === 'string' && detail.trim() ? detail : '取消步骤失败',
    );
  }
};

const savingToMyData = ref(false);
const handleSaveToMyData = async () => {
  if (!pipeline.value) return;
  savingToMyData.value = true;
  try {
    const res = await savePipelineToMyDataApi(pipelineId.value);
    message.success(
      `已保存 ${res.saved_count} 个结果文件到我的数据「${res.folder_name}」`,
    );
  } catch (error: any) {
    const detail =
      error?.response?.data?.detail ||
      error?.response?.data?.msg ||
      error?.message;
    message.error(
      typeof detail === 'string' && detail.trim() ? detail : '保存结果失败',
    );
  } finally {
    savingToMyData.value = false;
  }
};

const goBack = async () => {
  const currentDetailTabKey = `sc-pipeline-${pipelineId.value}`;
  stopStatusStream();
  stopStatusPolling();
  await router.push(getScPipelinePath(router));
  await closeTabByKey(currentDetailTabKey);
};

const handleSwitchPipeline = (id?: string) => {
  if (!id || id === pipelineId.value) return;
  openPipelineWorkspace(id);
};

const STATUS_VIEW_MAP: Record<
  string,
  { color: string; icon: string; text: string }
> = {
  created: { color: 'default', icon: 'lucide:clock-3', text: '待开始' },
  queued: { color: 'processing', icon: 'lucide:clock-3', text: '排队中' },
  running: { color: 'processing', icon: 'lucide:loader-circle', text: '进行中' },
  in_progress: {
    color: 'processing',
    icon: 'lucide:loader-circle',
    text: '进行中',
  },
  completed: { color: 'success', icon: 'lucide:check-circle-2', text: '已完成' },
  paused: { color: 'warning', icon: 'lucide:pause-circle', text: '已暂停' },
  error: { color: 'error', icon: 'lucide:alert-circle', text: '失败' },
  failed: { color: 'error', icon: 'lucide:alert-circle', text: '失败' },
};

const pipelineStatusBadge = computed(() => {
  const state = pipeline.value;
  if (!state) return STATUS_VIEW_MAP.created!;
  const steps = state.steps || [];
  let key = state.status || 'created';
  if (state.status === 'queued' || steps.some((s) => s.status === 'queued')) {
    key = 'queued';
  } else if (steps.some((s) => s.status === 'running')) {
    key = 'running';
  } else if (steps.some((s) => s.status === 'error')) {
    key = 'error';
  } else if (
    steps.length > 0 &&
    steps.every((s) => s.status === 'completed' || s.status === 'skipped')
  ) {
    key = 'completed';
  } else if (steps.some((s) => s.status === 'completed')) {
    key = 'in_progress';
  }
  return (
    STATUS_VIEW_MAP[key] || { color: 'default', icon: 'lucide:clock-3', text: key }
  );
});

const completedStepCount = computed(
  () =>
    (pipeline.value?.steps || []).filter(
      (s) => s.status === 'completed' || s.status === 'skipped',
    ).length,
);
const totalStepCount = computed(() => pipeline.value?.steps?.length || 0);
const progressPercent = computed(() =>
  totalStepCount.value
    ? Math.round((completedStepCount.value / totalStepCount.value) * 100)
    : 0,
);

watch(
  () => route.params.id,
  () => {
    if (route.params.id) {
      stopStatusStream();
      stopStatusPolling();
      void fetchPipeline();
    }
  },
);

onMounted(() => {
  void fetchPipeline();
  void fetchPipelineOptions();
});

onActivated(() => {
  if (pipeline.value && hasRunningStep(pipeline.value)) {
    syncStatusPolling();
  }
});

onDeactivated(() => {
  stopStatusStream();
  stopStatusPolling();
});

onUnmounted(() => {
  clearTimeout(optionSearchTimer);
  stopStatusStream();
  stopStatusPolling();
});
</script>

<template>
  <Page
    auto-content-height
    class="sc-pipeline-detail"
    content-class="sc-pipeline-detail-content"
  >
    <Spin :spinning="loading" class="full-spin">
      <template v-if="pipeline">
        <PipelineDetailHeader
          :completed-step-count="completedStepCount"
          :has-running="hasRunningStep(pipeline)"
          :pipeline="pipeline"
          :pipeline-id="pipelineId"
          :progress-percent="progressPercent"
          :saving-to-my-data="savingToMyData"
          :status-badge="pipelineStatusBadge"
          :switch-options="switchOptions"
          :total-step-count="totalStepCount"
          @back="goBack"
          @refresh="fetchPipeline()"
          @save-to-my-data="handleSaveToMyData"
          @search-options="searchPipelineOptions"
          @switch-pipeline="handleSwitchPipeline"
        />

        <div v-if="excludedSamples.length" class="excluded-samples-banner">
          <Icon icon="lucide:alert-circle" />
          <span>
            未纳入的样本：{{
              excludedSamples
                .map(
                  (sample) =>
                    `${sample.sample}（${sample.error || '矩阵文件不完整'}）`,
                )
                .join('；')
            }}
          </span>
        </div>

        <div class="workspace-container">
          <PipelineWorkspace
            :key="pipeline.id"
            :pipeline-id="pipeline.id"
            :steps="pipeline.steps"
            :current-step="pipeline.currentStep"
            :is-multi-sample="(pipeline as any).isMultiSample"
            :samples="pipeline.samples || []"
            :loading="loading"
            hide-header
            @run-step="handleRunStep"
            @cancel-step="handleCancelStep"
            @update-params="handleUpdateParams"
          />
        </div>
      </template>
    </Spin>
  </Page>
</template>

<style scoped>
.sc-pipeline-detail {
  display: flex;
  flex-direction: column;
  height: 100%;
  background-color: var(--workbench-bg-layout);
}

:deep(.sc-pipeline-detail-content) {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 0 !important;
  overflow: hidden;
}

.full-spin {
  height: 100%;
  min-height: 0;
}

:deep(.ant-spin-nested-loading),
:deep(.ant-spin-container) {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}

.excluded-samples-banner {
  display: flex;
  flex: none;
  gap: 8px;
  align-items: center;
  padding: 8px 18px;
  font-size: 12.5px;
  color: hsl(var(--warning));
  background-color: hsl(var(--warning) / 10%);
  border-bottom: 1px solid hsl(var(--warning) / 28%);
}

.workspace-container {
  flex: 1;
  min-height: 0;
  padding: 12px;
  overflow: hidden;
}
</style>
