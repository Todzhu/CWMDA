<script lang="ts" setup>
/**
 * 单细胞分析工作台（步骤导航 + 参数配置 + 结果展示）
 */
import type { SampleInfo, StepState, StepStatus } from '../types/pipeline';

import { computed, ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import {
  Button,
  Card,
  Empty,
  message,
  Modal,
  Progress,
  Space,
  Spin,
  Tag,
  Tooltip,
} from 'antdv-next';

import { getStepDefinition } from '../config/stepSchemas';
import { isStepBusy, STEP_LABELS } from '../types/pipeline';
import PipelineLogDrawer from './PipelineLogDrawer.vue';
import PipelineStepSidebar from './PipelineStepSidebar.vue';
import StepConfigPanel from './StepConfigPanel.vue';
import StepResultPanel from './StepResultPanel.vue';

const props = defineProps<{
  currentStep: number;
  hideHeader?: boolean;
  isMultiSample?: boolean;
  loading?: boolean;
  pipelineId?: string;
  samples?: SampleInfo[];
  steps: StepState[];
}>();

const emit = defineEmits<{
  (e: 'cancelStep', stepIndex: number): void;
  (e: 'runStep', stepIndex: number, params: Record<string, unknown>): void;
  (e: 'updateParams', stepIndex: number, params: Record<string, unknown>): void;
}>();

const activeStepIndex = ref(0);
const hasInitializedActiveStep = ref(false);
const logDrawerOpen = ref(false);
const sidebarCollapsed = ref(false);
const configCollapsed = ref(false);
const ACTIVE_STEP_STORAGE_PREFIX = 'sc-pipeline-active-step';

const STATUS_CONFIG: Record<
  StepStatus,
  { color: string; icon: string; text: string }
> = {
  pending: { color: 'default', icon: 'lucide:circle', text: '待执行' },
  queued: { color: 'processing', icon: 'lucide:clock-3', text: '排队中' },
  running: { color: 'processing', icon: 'lucide:loader-circle', text: '执行中' },
  completed: { color: 'success', icon: 'lucide:check-circle-2', text: '已完成' },
  error: { color: 'error', icon: 'lucide:alert-circle', text: '失败' },
  skipped: { color: 'warning', icon: 'lucide:skip-forward', text: '已跳过' },
};

const completedCount = computed(
  () =>
    props.steps.filter(
      (step) => step.status === 'completed' || step.status === 'skipped',
    ).length,
);

const progressPercent = computed(() =>
  props.steps.length === 0
    ? 0
    : Math.round((completedCount.value / props.steps.length) * 100),
);

const activeStep = computed(() => props.steps[activeStepIndex.value] || null);
const activeDefinition = computed(() =>
  activeStep.value ? getStepDefinition(activeStep.value.stepType) : null,
);
const usesInlineStepActions = computed(
  () => activeStep.value?.stepType === 'cell_annotation',
);

const activeStepLogs = computed(() => {
  const step = activeStep.value;
  if (!step) return [];
  const logs = step.result?.logs || [];
  if (logs.length > 0) return logs;
  if (step.status === 'queued') return ['步骤已提交，等待 worker 接手执行...'];
  if (step.errorMessage) return [`错误信息: ${step.errorMessage}`];
  if (step.result?.message) return [step.result.message];
  return ['暂无运行日志'];
});

const isStepAvailable = (index: number) => {
  if (index === 0) return true;
  const prevStep = props.steps[index - 1];
  return prevStep?.status === 'completed' || prevStep?.status === 'skipped';
};

const canRunActiveStep = computed(() => {
  const step = activeStep.value;
  if (!step) return false;
  return (
    isStepAvailable(activeStepIndex.value) &&
    !props.steps.some((item) => isStepBusy(item.status))
  );
});

const normalizeStepIndex = (index: number, stepCount = props.steps.length) =>
  stepCount <= 0 ? 0 : Math.min(Math.max(index, 0), stepCount - 1);

const getActiveStepStorageKey = () =>
  props.pipelineId ? `${ACTIVE_STEP_STORAGE_PREFIX}:${props.pipelineId}` : '';

const readStoredActiveStepIndex = (stepCount: number) => {
  const storageKey = getActiveStepStorageKey();
  if (!storageKey) return null;
  try {
    const rawValue = window.sessionStorage.getItem(storageKey);
    if (rawValue === null) return null;
    const index = Number.parseInt(rawValue, 10);
    return Number.isInteger(index)
      ? normalizeStepIndex(index, stepCount)
      : null;
  } catch {
    return null;
  }
};

const saveActiveStepIndex = () => {
  const storageKey = getActiveStepStorageKey();
  if (!storageKey || !hasInitializedActiveStep.value) return;
  try {
    window.sessionStorage.setItem(storageKey, String(activeStepIndex.value));
  } catch {
    // ignore storage errors
  }
};

const getFallbackActiveStepIndex = (stepCount: number, currentStep: number) => {
  const normalizedCurrentStep = normalizeStepIndex(currentStep, stepCount);
  const previousStep = props.steps[normalizedCurrentStep - 1];
  const currentStepState = props.steps[normalizedCurrentStep];
  if (
    normalizedCurrentStep > 0 &&
    currentStepState?.status === 'pending' &&
    (previousStep?.status === 'completed' || previousStep?.status === 'skipped')
  ) {
    return normalizedCurrentStep - 1;
  }
  return normalizedCurrentStep;
};

const selectStep = (index: number) => {
  if (!props.steps[index]) return;
  activeStepIndex.value = index;
  saveActiveStepIndex();
};

const isEmptyParamValue = (value: unknown) =>
  value === undefined ||
  value === null ||
  (typeof value === 'string' && value.trim() === '');

const validateRequiredParams = (
  step: StepState,
  overrideParams?: Record<string, unknown>,
) => {
  const schema = getStepDefinition(step.stepType)?.paramSchema;
  if (!schema?.properties) return true;
  const params = overrideParams || step.params;
  const requiredKeys = new Set<string>(schema.required || []);
  for (const [key, prop] of Object.entries(schema.properties)) {
    if ((prop as any).required) requiredKeys.add(key);
  }
  const missingLabels = [...requiredKeys]
    .filter((key) => isEmptyParamValue(params[key]))
    .map((key) => schema.properties[key]?.title || key);
  if (missingLabels.length === 0) return true;
  message.warning(`请填写必填参数：${missingLabels.join('、')}`);
  return false;
};

const confirmBeforeRerun = (
  nextParams: Record<string, unknown>,
  onProceed: () => void,
) => {
  const isAuxPlot =
    activeStep.value?.stepType === 'cell_annotation' &&
    nextParams.annotation_action === 'plot_marker_expression';
  const hasCompletedDownstream =
    !isAuxPlot &&
    props.steps
      .slice(activeStepIndex.value + 1)
      .some((item) => item.status !== 'pending');
  if (!hasCompletedDownstream) {
    onProceed();
    return;
  }
  Modal.confirm({
    title: '确认重新执行当前步骤？',
    content: '重新执行当前步骤将清空所有下游步骤的分析结果与状态，确认继续？',
    okText: '确认重新执行',
    cancelText: '取消',
    onOk: onProceed,
  });
};

const handleRunStep = () => {
  const step = activeStep.value;
  if (!step) return;
  const nextParams = { ...step.params };
  if (!validateRequiredParams(step, nextParams)) return;
  confirmBeforeRerun(nextParams, () =>
    emit('runStep', activeStepIndex.value, nextParams),
  );
};

const handleRunStepWithParams = (params?: Record<string, unknown>) => {
  const step = activeStep.value;
  if (!step) return;
  const nextParams = { ...step.params, ...params };
  if (!validateRequiredParams(step, nextParams)) return;
  confirmBeforeRerun(nextParams, () =>
    emit('runStep', activeStepIndex.value, nextParams),
  );
};

const nextStepInfo = computed(() => {
  const nextIdx = activeStepIndex.value + 1;
  const nextStep = props.steps[nextIdx];
  if (!nextStep) return null;
  return {
    index: nextIdx,
    label: STEP_LABELS[nextStep.stepType] || nextStep.stepType,
    status: nextStep.status,
  };
});

const handleUpdateParams = (params: Record<string, unknown>) => {
  emit('updateParams', activeStepIndex.value, params);
};

const activeSamples = computed(() => {
  const paramSamples = activeStep.value?.params?.samples;
  return Array.isArray(paramSamples)
    ? (paramSamples as SampleInfo[])
    : props.samples || [];
});

const dataLoadQcGeneSets = computed<
  Array<{ genes: string[]; key: string; name: string }>
>(() => {
  const dataLoadStep = props.steps.find(
    (step) => step.stepType === 'data_load',
  );
  const geneSets = dataLoadStep?.params?.qc_gene_sets;
  if (!Array.isArray(geneSets)) return [];
  return geneSets.filter(
    (item): item is { genes: string[]; key: string; name: string } =>
      Boolean(
        item &&
          typeof item === 'object' &&
          typeof (item as any).key === 'string' &&
          typeof (item as any).name === 'string' &&
          Array.isArray((item as any).genes),
      ),
  );
});

const handleUpdateSamples = (samples: SampleInfo[]) => {
  const enabledSamples = samples
    .filter((sample) => sample.enabled)
    .map((sample) => ({
      folderName: sample.folderName,
      sampleName: sample.sampleName || sample.folderName,
      group: sample.group || sample.sampleName || sample.folderName,
    }));
  emit('updateParams', activeStepIndex.value, {
    ...activeStep.value?.params,
    samples,
    sample_groups: enabledSamples,
  });
};

watch(
  () => [props.steps.length, props.currentStep] as const,
  ([stepCount, step]) => {
    if (hasInitializedActiveStep.value || stepCount === 0) return;
    activeStepIndex.value =
      readStoredActiveStepIndex(stepCount) ??
      getFallbackActiveStepIndex(stepCount, step);
    hasInitializedActiveStep.value = true;
    saveActiveStepIndex();
  },
  { immediate: true },
);

watch(activeStepIndex, saveActiveStepIndex);
</script>

<template>
  <div class="pipeline-workspace">
    <Spin :spinning="loading" wrapper-class-name="workspace-spin">
      <template v-if="steps.length > 0">
        <div v-if="!hideHeader" class="workflow-header">
          <div class="workflow-title">
            <Icon icon="lucide:git-commit-horizontal" />
            <div>
              <div class="workflow-title-text">单细胞分析流程</div>
              <div class="workflow-subtitle">
                逐步完成数据导入、质控、过滤、聚类、注释和报告生成
              </div>
            </div>
          </div>
          <div class="workflow-progress">
            <Progress
              :percent="progressPercent"
              :stroke-width="8"
              :stroke-color="{ '0%': '#1677ff', '100%': '#52c41a' }"
              style="width: 220px"
            />
            <Tag color="success">
              {{ completedCount }}/{{ steps.length }} 已完成
            </Tag>
          </div>
        </div>

        <div
          class="workbench-layout"
          :class="{
            'sidebar-collapsed': sidebarCollapsed,
            'config-collapsed': configCollapsed,
          }"
        >
          <PipelineStepSidebar
            :active-step-index="activeStepIndex"
            :collapsed="sidebarCollapsed"
            :completed-count="completedCount"
            :samples="samples"
            :steps="steps"
            @select="selectStep"
            @toggle-collapse="sidebarCollapsed = !sidebarCollapsed"
          />

          <main
            v-if="activeStep && activeDefinition"
            class="step-main"
            :class="{ 'config-collapsed': configCollapsed }"
          >
            <Card
              v-show="!configCollapsed"
              class="config-card"
              :bordered="false"
            >
              <template #title>
                <div class="panel-title">
                  <Icon :icon="activeDefinition.icon" />
                  <span>{{ activeDefinition.displayName }}</span>
                  <Tag
                    :color="
                      STATUS_CONFIG[activeStep.status]?.color || 'default'
                    "
                    class="title-status"
                  >
                    <Icon
                      :icon="
                        STATUS_CONFIG[activeStep.status]?.icon ||
                        'lucide:circle'
                      "
                      :class="{ spinning: activeStep.status === 'running' }"
                    />
                    <span class="title-status-text">
                      {{
                        STATUS_CONFIG[activeStep.status]?.text ||
                        activeStep.status
                      }}
                    </span>
                  </Tag>
                </div>
              </template>
              <template #extra>
                <Space :size="6">
                  <Button
                    v-if="isStepBusy(activeStep.status)"
                    size="small"
                    danger
                    @click="emit('cancelStep', activeStepIndex)"
                  >
                    <Icon icon="lucide:stop-circle" />
                    停止
                  </Button>
                  <template v-if="!usesInlineStepActions">
                    <Tooltip v-if="!canRunActiveStep" title="请先完成前置步骤">
                      <Button size="small" disabled>
                        <Icon icon="lucide:play" />
                        执行
                      </Button>
                    </Tooltip>
                    <Button
                      v-else
                      type="primary"
                      size="small"
                      :loading="isStepBusy(activeStep.status)"
                      @click="handleRunStep"
                    >
                      <Icon icon="lucide:play" />
                      {{
                        activeStep.status === 'completed'
                          ? '重新执行'
                          : '执行当前步骤'
                      }}
                    </Button>
                  </template>
                  <Tooltip title="收起参数面板，全宽查看分析结果">
                    <Button
                      size="small"
                      type="text"
                      class="panel-collapse-btn"
                      @click="configCollapsed = true"
                    >
                      <Icon icon="lucide:panel-left-close" />
                    </Button>
                  </Tooltip>
                </Space>
              </template>
              <StepConfigPanel
                :step-type="activeStep.stepType"
                :params="activeStep.params"
                :status="activeStep.status"
                :result="activeStep.result"
                :disabled="!canRunActiveStep"
                :samples="activeSamples"
                :qc-gene-sets="dataLoadQcGeneSets"
                @update:params="handleUpdateParams"
                @update:samples="handleUpdateSamples"
                @run="handleRunStepWithParams"
              />
            </Card>

            <Card class="result-card" :bordered="false">
              <template #title>
                <div class="panel-title">
                  <Tooltip v-if="configCollapsed" title="展开参数配置面板">
                    <Button
                      size="small"
                      class="expand-config-btn"
                      @click="configCollapsed = false"
                    >
                      <Icon icon="lucide:sliders-horizontal" />
                      展开参数
                    </Button>
                  </Tooltip>
                  <Icon icon="lucide:bar-chart-3" />
                  <span>分析结果</span>
                  <span class="result-step-subtitle">
                    · {{ activeDefinition.displayName }}
                  </span>
                </div>
              </template>
              <template #extra>
                <Space :size="8">
                  <Button
                    v-if="activeStep.status === 'completed' && nextStepInfo"
                    size="small"
                    type="primary"
                    ghost
                    class="next-step-btn"
                    @click="selectStep(nextStepInfo.index)"
                  >
                    <span>下一步：{{ nextStepInfo.label }}</span>
                    <Icon icon="lucide:arrow-right" />
                  </Button>
                  <Button size="small" @click="logDrawerOpen = true">
                    <Icon icon="lucide:file-search" />
                    日志
                  </Button>
                </Space>
              </template>
              <StepResultPanel
                :result="activeStep.result"
                :result-version="activeStep.resultVersion"
                :step-type="activeStep.stepType"
                :params="activeStep.params"
                :pipeline-id="pipelineId"
                :steps="steps"
                :step-index="activeStepIndex"
                :can-run="canRunActiveStep"
                :loading="isStepBusy(activeStep.status)"
                :logs="
                  isStepBusy(activeStep.status) ||
                  activeStep.status === 'error' ||
                  activeStep.result?.logs?.length
                    ? activeStepLogs
                    : []
                "
                @run-step="handleRunStep"
                @select-step="selectStep"
              />
            </Card>
          </main>
        </div>

        <PipelineLogDrawer
          v-model:open="logDrawerOpen"
          :logs="activeStepLogs"
          :status-color="
            activeStep
              ? STATUS_CONFIG[activeStep.status]?.color || 'default'
              : 'default'
          "
          :status-text="
            activeStep
              ? STATUS_CONFIG[activeStep.status]?.text || activeStep.status
              : ''
          "
          :step="activeStep"
        />
      </template>

      <Empty v-else description="暂无步骤数据" />
    </Spin>
  </div>
</template>

<style scoped>
.pipeline-workspace {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  padding: 0;
}

:deep(.workspace-spin),
:deep(.workspace-spin > .ant-spin-container) {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}

.workflow-header {
  display: flex;
  flex: none;
  gap: 16px;
  align-items: center;
  justify-content: space-between;
  padding: 12px 18px;
  margin-bottom: 12px;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.workflow-title {
  display: flex;
  gap: 12px;
  align-items: center;
}

.workflow-title > svg,
.workflow-title :deep(svg) {
  font-size: 24px;
  color: hsl(var(--primary));
}

.workflow-title-text {
  font-size: 16px;
  font-weight: 600;
  color: var(--workbench-text);
}

.workflow-subtitle {
  margin-top: 2px;
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.workflow-progress {
  display: flex;
  gap: 12px;
  align-items: center;
}

.workbench-layout {
  display: grid;
  flex: 1;
  grid-template-columns: 268px minmax(0, 1fr);
  gap: 12px;
  height: 100%;
  min-height: 0;
  transition: grid-template-columns 200ms var(--ease-workbench);
}

.workbench-layout.sidebar-collapsed {
  grid-template-columns: 60px minmax(0, 1fr);
}

.title-status {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  margin-inline-end: 0;
}

.title-status-text {
  font-size: 12px;
  font-weight: 500;
}

.step-main {
  display: grid;
  grid-template-columns: minmax(360px, 410px) minmax(0, 1fr);
  gap: 12px;
  min-width: 0;
  height: 100%;
  min-height: 0;
}

.step-main.config-collapsed {
  grid-template-columns: minmax(0, 1fr);
}

.config-card,
.result-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.config-card :deep(.ant-card-head),
.result-card :deep(.ant-card-head) {
  flex: none;
  min-height: 50px;
  padding: 0 14px;
  background-color: var(--workbench-surface-subtle);
  border-bottom: 1px solid var(--workbench-border);
}

.config-card :deep(.ant-card-body) {
  flex: 1;
  min-height: 0;
  padding: 12px;
  overflow-y: auto;
  background-color: var(--workbench-surface);
}

.result-card :deep(.ant-card-body) {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  padding: 12px 0 0;
  overflow: hidden;
  background-color: var(--workbench-surface);
}

.panel-title {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 14.5px;
  font-weight: 600;
  color: var(--workbench-text);
}

.panel-title :deep(svg) {
  color: hsl(var(--primary));
}

.result-step-subtitle {
  font-size: 12.5px;
  font-weight: 400;
  color: var(--workbench-text-muted);
}

.panel-collapse-btn {
  color: var(--workbench-text-muted);
}

.panel-collapse-btn:hover {
  color: hsl(var(--primary));
}

.expand-config-btn,
.next-step-btn {
  display: inline-flex;
  gap: 4px;
  align-items: center;
}

.spinning {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 1280px) {
  .workbench-layout {
    grid-template-columns: 236px minmax(0, 1fr);
  }

  .step-main {
    grid-template-columns: minmax(320px, 360px) minmax(0, 1fr);
  }
}

@media (max-width: 960px) {
  .workflow-header {
    flex-direction: column;
    align-items: flex-start;
  }

  .workbench-layout,
  .workbench-layout.sidebar-collapsed,
  .step-main,
  .step-main.config-collapsed {
    grid-template-columns: 1fr;
    height: auto;
  }
}
</style>
