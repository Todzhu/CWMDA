<script lang="ts" setup>
import type { ParamSchema, ParamSchemaProperty } from '../../types/pipeline';

import { computed } from 'vue';

import { Icon } from '@iconify/vue';
import { InputNumber, Switch, Tooltip } from 'antdv-next';

type CellFilterField = ParamSchemaProperty & { key: string };

const props = defineProps<{
  disabled?: boolean;
  params: Record<string, unknown>;
  qcGeneSets?: Array<{ genes: string[]; key: string; name: string }>;
  schema: null | ParamSchema;
}>();

const emit = defineEmits<{
  (e: 'update:params', params: Record<string, unknown>): void;
}>();

const cellFilterFields = computed<CellFilterField[]>(() => {
  const schema = props.schema;
  if (!schema?.properties) return [];
  const order = schema.order || Object.keys(schema.properties);
  return order
    .map((key) => {
      const prop = schema.properties[key];
      return prop ? { key, ...prop } : null;
    })
    .filter((field): field is CellFilterField => field !== null);
});

const getParamNumberValue = (field: CellFilterField) => {
  const value = Number(props.params[field.key]);
  if (Number.isFinite(value)) return value;
  return typeof field.default === 'number' ? field.default : 0;
};

const getParamPrecision = (field: CellFilterField) => {
  if (field.type === 'integer') return 0;
  const stepText = String(field.step ?? 0.01);
  return stepText.includes('.') ? (stepText.split('.')[1]?.length ?? 0) : 0;
};

const updateCellFilterParam = (
  field: CellFilterField,
  value: null | number,
) => {
  emit('update:params', {
    ...props.params,
    [field.key]: value ?? getParamNumberValue(field),
  });
};

const getGeneSetFilter = (key: string) => {
  const filters = Array.isArray(props.params.gene_set_filters)
    ? (props.params.gene_set_filters as Array<Record<string, unknown>>)
    : [];
  return (
    filters.find((item) => item.key === key) || {
      key,
      enabled: false,
      max_pct: 100,
    }
  );
};

const updateGeneSetFilter = (
  key: string,
  patch: Partial<{ enabled: boolean; max_pct: number }>,
) => {
  const filters = Array.isArray(props.params.gene_set_filters)
    ? (props.params.gene_set_filters as Array<Record<string, unknown>>)
    : [];
  const existing = filters.find((item) => item.key === key) || {
    key,
    enabled: false,
    max_pct: 100,
  };
  const nextFilters = [
    ...filters.filter((item) => item.key !== key),
    { ...existing, ...patch, key },
  ];
  emit('update:params', { ...props.params, gene_set_filters: nextFilters });
};
</script>

<template>
  <section class="cell-filter-section">
    <div class="cell-filter-grid">
      <div
        v-for="field in cellFilterFields"
        :key="field.key"
        class="cell-filter-item"
      >
        <label class="cell-filter-label">
          <span>{{ field.title || field.key }}:</span>
          <Tooltip
            v-if="field.description"
            placement="topLeft"
            :overlay-style="{ maxWidth: '320px' }"
          >
            <template #title>
              <div class="cell-filter-tooltip">
                <div class="cell-filter-tooltip-title">
                  {{ field.title || field.key }}
                </div>
                <div>{{ field.description }}</div>
              </div>
            </template>
            <Icon icon="lucide:help-circle" class="cell-filter-help" />
          </Tooltip>
        </label>
        <div class="cell-filter-stepper">
          <InputNumber
            :value="getParamNumberValue(field)"
            :min="field.minimum"
            :max="field.maximum"
            :step="field.step ?? 1"
            :precision="getParamPrecision(field)"
            :disabled="disabled"
            class="cell-filter-input"
            @change="
              (val) => updateCellFilterParam(field, val as number | null)
            "
          />
        </div>
      </div>
    </div>

    <section
      v-if="qcGeneSets && qcGeneSets.length > 0"
      class="gene-set-filter-section"
    >
      <div class="section-header">
        <div>
          <div class="section-title">
            <Icon icon="lucide:filter" />
            自定义基因集过滤
          </div>
          <div class="section-desc">
            仅对数据导入时已计算的基因集设置过滤阈值；关闭的项目仅保留 QC 指标。
          </div>
        </div>
      </div>
      <div class="gene-set-filter-list">
        <div
          v-for="geneSet in qcGeneSets"
          :key="geneSet.key"
          class="gene-set-filter-row"
        >
          <div class="gene-set-filter-name">
            <strong>{{ geneSet.name }}</strong>
            <span>{{ geneSet.genes.length }} 个已配置基因</span>
          </div>
          <Switch
            :checked="Boolean(getGeneSetFilter(geneSet.key).enabled)"
            :disabled="disabled"
            @update:checked="
              (enabled) =>
                updateGeneSetFilter(geneSet.key, { enabled: Boolean(enabled) })
            "
          />
          <InputNumber
            :value="Number(getGeneSetFilter(geneSet.key).max_pct)"
            :disabled="disabled || !getGeneSetFilter(geneSet.key).enabled"
            :max="100"
            :min="0"
            :precision="1"
            :step="1"
            addon-after="%"
            aria-label="最大基因集占比"
            @change="
              (maxPct) =>
                updateGeneSetFilter(geneSet.key, {
                  max_pct: Number(maxPct ?? 100),
                })
            "
          />
        </div>
      </div>
    </section>
  </section>
</template>

<style scoped>
.cell-filter-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 18px;
}

.cell-filter-item {
  min-width: 0;
}

.cell-filter-label {
  display: flex;
  gap: 4px;
  align-items: center;
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.2;
  color: var(--workbench-text);
}

.cell-filter-help {
  width: 13px;
  height: 13px;
  color: var(--workbench-text-muted);
  cursor: help;
}

.cell-filter-help:hover {
  color: hsl(var(--primary));
}

.cell-filter-tooltip {
  font-size: 12px;
  line-height: 1.6;
}

.cell-filter-tooltip-title {
  margin-bottom: 4px;
  font-weight: 600;
}

.cell-filter-stepper {
  height: 38px;
  overflow: hidden;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.cell-filter-stepper:focus-within {
  background-color: var(--workbench-surface);
  border-color: hsl(var(--primary));
}

.cell-filter-input {
  width: 100%;
  background: transparent !important;
  border: 0 !important;
  box-shadow: none !important;
}

.cell-filter-input :deep(.ant-input-number-input) {
  height: 36px;
  padding: 0 8px;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text);
}

.cell-filter-input :deep(.ant-input-number-handler-wrap) {
  display: none;
}

.gene-set-filter-section {
  padding: 14px;
  margin-top: 16px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: 10px;
}

.section-header {
  margin-bottom: 10px;
}

.section-title {
  display: flex;
  gap: 6px;
  align-items: center;
  font-size: 14px;
  font-weight: 600;
  color: var(--workbench-text);
}

.section-title :deep(svg) {
  color: hsl(var(--primary));
}

.section-desc {
  margin-top: 4px;
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.gene-set-filter-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.gene-set-filter-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto 110px;
  gap: 12px;
  align-items: center;
  padding: 9px 10px;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.gene-set-filter-name {
  min-width: 0;
}

.gene-set-filter-name strong,
.gene-set-filter-name span {
  display: block;
}

.gene-set-filter-name strong {
  overflow: hidden;
  font-size: 13px;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gene-set-filter-name span {
  margin-top: 2px;
  font-size: 12px;
  color: var(--workbench-text-muted);
}

@media (max-width: 1280px) {
  .cell-filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
