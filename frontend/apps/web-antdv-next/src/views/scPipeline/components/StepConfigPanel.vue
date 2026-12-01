<script lang="ts" setup>
import type { StepSchemasResponse } from '#/api/sc-pipeline';

import type {
  ParamSchema,
  SampleInfo,
  StepResult,
  StepStatus,
  StepType,
} from '../types/pipeline';

import { computed, onMounted, ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import { Button, message, Spin } from 'antdv-next';

import DynamicForm from '../../cloudTools/components/DynamicForm.vue';
import { loadRemoteStepSchemas } from '../composables/useStepSchemas';
import {
  getCellTypistModelsForOrganism,
  mergeStepSchemaWithRemote,
  STEP_DEFINITIONS,
} from '../config/stepSchemas';
import { isStepBusy } from '../types/pipeline';
import CellAnnotationTools from './steps/CellAnnotationTools.vue';
import CellFilterStepForm from './steps/CellFilterStepForm.vue';
import DataLoadStepForm from './steps/DataLoadStepForm.vue';

const props = defineProps<{
  disabled?: boolean;
  params: Record<string, unknown>;
  qcGeneSets?: Array<{ genes: string[]; key: string; name: string }>;
  result?: StepResult;
  samples?: SampleInfo[];
  status: StepStatus;
  stepType: StepType;
}>();

const emit = defineEmits<{
  (e: 'run', params?: Record<string, unknown>): void;
  (e: 'update:params', params: Record<string, unknown>): void;
  (e: 'update:samples', samples: SampleInfo[]): void;
}>();

const remoteSchemas = ref<null | StepSchemasResponse>(null);

onMounted(async () => {
  remoteSchemas.value = await loadRemoteStepSchemas();
});

const isDataLoadStep = computed(() => props.stepType === 'data_load');
const isCellFilterStep = computed(() => props.stepType === 'cell_filter');
const isCellAnnotationStep = computed(
  () => props.stepType === 'cell_annotation',
);

const stepDef = computed(() => STEP_DEFINITIONS[props.stepType]);

const localParams = ref<Record<string, unknown>>({});
const localSamples = ref<SampleInfo[]>([]);
let lastEmittedParamsSnapshot = '';

// 避免自身 emit('update:params') 触发父组件回传造成深度 watch 回声循环
watch(
  () => props.params,
  (newParams) => {
    const serialized = JSON.stringify(newParams || {});
    if (serialized === lastEmittedParamsSnapshot) return;
    localParams.value = { ...(newParams || {}) };
  },
  { immediate: true, deep: true },
);

watch(
  () => props.samples,
  (newSamples) => {
    localSamples.value = newSamples ? [...newSamples] : [];
  },
  { immediate: true, deep: true },
);

const emitParams = (next: Record<string, unknown>) => {
  lastEmittedParamsSnapshot = JSON.stringify(next);
  localParams.value = next;
  emit('update:params', next);
};

const paramSchema = computed<null | ParamSchema>(() => {
  const schema = mergeStepSchemaWithRemote(props.stepType, remoteSchemas.value);
  if (!schema) return null;
  if (
    props.stepType === 'cell_annotation' &&
    schema.properties &&
    !Array.isArray(schema.properties)
  ) {
    const { organism: _organism, ...properties } = schema.properties;
    const isCellTypist = localParams.value.database === 'CellTypist';
    const organism = String(localParams.value.organism || 'human');
    const modelOptions = getCellTypistModelsForOrganism(
      organism,
      remoteSchemas.value,
    );
    const nextProperties = isCellTypist
      ? {
          ...properties,
          celltypist_model: {
            type: 'string' as const,
            title: 'CellTypist Model',
            description: '根据物种选择的 CellTypist 预训练注释模型',
            enum: modelOptions,
            default: modelOptions[0],
            group: '注释设置',
          },
        }
      : properties;
    const baseOrder =
      schema.order?.filter((key) => key !== 'organism') ||
      Object.keys(nextProperties);
    return {
      ...schema,
      order:
        isCellTypist && !baseOrder.includes('celltypist_model')
          ? [...baseOrder, 'celltypist_model']
          : baseOrder,
      properties: nextProperties,
      required: schema.required?.filter((key) => key !== 'organism'),
    };
  }
  return schema;
});

const paramGroupCount = computed(() => {
  const schema = paramSchema.value;
  if (!schema?.properties) return 0;
  const rawProperties = Array.isArray(schema.properties)
    ? schema.properties
    : Object.values(schema.properties);
  const groups = new Set<string>();
  for (const prop of rawProperties as Array<Record<string, unknown>>) {
    groups.add(String(prop.group || '默认参数'));
  }
  return groups.size;
});

const handleParamsChange = (params: Record<string, unknown>) => {
  const next = { ...params };
  if (props.stepType === 'cell_annotation') {
    if (next.database === 'CellTypist') {
      const models = getCellTypistModelsForOrganism(
        String(next.organism || 'human'),
        remoteSchemas.value,
      );
      if (
        !next.celltypist_model ||
        !models.includes(String(next.celltypist_model))
      ) {
        next.celltypist_model = models[0];
      }
    } else {
      delete next.celltypist_model;
    }
  }
  emitParams(next);
};

const handleSamplesChange = (samples: SampleInfo[]) => {
  localSamples.value = samples;
  emit('update:samples', samples);
};

const handleRunAutoAnnotation = () => {
  const nextParams: Record<string, unknown> = {
    ...localParams.value,
    annotation_action: 'auto_annotation',
    gene_expression_genes: [],
    marker_cell_type_genes: [],
    marker_cell_types: [],
  };
  delete nextParams.annotations;
  emitParams(nextParams);
  emit('run', nextParams);
};

const handleReset = () => {
  if (!paramSchema.value?.properties) return;
  const defaults: Record<string, unknown> = {};
  for (const [key, prop] of Object.entries(paramSchema.value.properties)) {
    if (prop.default !== undefined) defaults[key] = prop.default;
  }
  emitParams(defaults);
  message.success('参数已重置');
};
</script>

<template>
  <div class="step-config-panel">
    <Spin v-if="isStepBusy(status)" class="running-spin">
      <template #tip>{{
        status === 'queued' ? '已提交，等待执行...' : '正在执行分析...'
      }}</template>
    </Spin>

    <div v-else class="form-container">
      <DataLoadStepForm
        v-if="isDataLoadStep"
        :disabled="disabled"
        :params="localParams"
        :samples="localSamples"
        @update:params="handleParamsChange"
        @update:samples="handleSamplesChange"
      />

      <CellFilterStepForm
        v-else-if="isCellFilterStep"
        :disabled="disabled"
        :params="localParams"
        :qc-gene-sets="qcGeneSets"
        :schema="paramSchema"
        @update:params="handleParamsChange"
      />

      <template v-else>
        <section class="config-section">
          <div class="section-header">
            <div>
              <div class="section-title">
                <Icon v-if="isCellAnnotationStep" icon="lucide:wand-sparkles" />
                <span>{{
                  isCellAnnotationStep ? '自动注释' : '参数设置'
                }}</span>
              </div>
              <div class="section-desc">{{ stepDef?.description }}</div>
            </div>
            <Button
              v-if="isCellAnnotationStep"
              type="primary"
              size="small"
              :disabled="disabled"
              @click="handleRunAutoAnnotation"
            >
              <Icon icon="lucide:wand-sparkles" />
              自动注释
            </Button>
          </div>
          <DynamicForm
            v-if="paramSchema"
            :model-value="localParams"
            :schema="paramSchema as any"
            :show-actions="false"
            class="step-dynamic-form"
            :class="{ 'single-param-group': paramGroupCount <= 1 }"
            @update:model-value="handleParamsChange"
            @reset="handleReset"
          />
        </section>

        <CellAnnotationTools
          v-if="isCellAnnotationStep"
          :disabled="disabled"
          :organism="String(localParams.organism || 'human')"
          :params="localParams"
          :result="result"
          @run="(next) => emit('run', next)"
          @update:params="emitParams"
        />
      </template>
    </div>
  </div>
</template>

<style scoped>
.step-config-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 0;
  overflow: hidden;
}

.form-container {
  flex: 1;
  min-height: 0;
  padding: 0 4px 14px;
  overflow-y: auto;
}

.config-section {
  padding: 14px;
  margin-bottom: 12px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: 10px;
}

.config-section:last-child {
  margin-bottom: 0;
}

.section-header {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  justify-content: space-between;
  margin-bottom: 12px;
}

.section-title {
  display: flex;
  gap: 6px;
  align-items: center;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--workbench-text);
}

.section-title :deep(svg) {
  color: hsl(var(--primary));
}

.section-desc {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--workbench-text-muted);
}

.step-dynamic-form {
  padding-top: 2px;
}

.step-dynamic-form :deep(.param-groups) {
  gap: 12px;
}

.step-dynamic-form :deep(.param-group) {
  padding-bottom: 0;
  border-bottom: 0;
}

.step-dynamic-form.single-param-group :deep(.param-group-title) {
  display: none;
}

.step-dynamic-form :deep(.param-grid) {
  grid-template-columns: 1fr;
  gap: 12px;
}

.step-dynamic-form :deep(.param-item) {
  gap: 5px;
}

.step-dynamic-form :deep(.param-label) {
  margin-bottom: 0;
}

.step-dynamic-form :deep(.ant-select-selector),
.step-dynamic-form :deep(.ant-input),
.step-dynamic-form :deep(.ant-input-number) {
  min-height: 34px;
  background-color: var(--workbench-surface);
  border-radius: var(--radius-control);
}

.running-spin {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 200px;
}
</style>
