<script lang="ts" setup>
import type { SampleInfo, StepState, StepStatus } from '../types/pipeline';

import { Icon } from '@iconify/vue';
import { Tag, Tooltip } from 'antdv-next';

import { STEP_DEFINITIONS } from '../config/stepSchemas';
import { STEP_LABELS } from '../types/pipeline';

const props = defineProps<{
  activeStepIndex: number;
  collapsed: boolean;
  completedCount: number;
  samples?: SampleInfo[];
  steps: StepState[];
}>();

const emit = defineEmits<{
  (e: 'select', index: number): void;
  (e: 'toggleCollapse'): void;
}>();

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

const isStepAvailable = (index: number) => {
  if (index === 0) return true;
  const prevStep = props.steps[index - 1];
  return prevStep?.status === 'completed' || prevStep?.status === 'skipped';
};

/** 检测上游步骤是否处于执行中或完成时间晚于当前步骤（移除无效的数字 resultVersion 比较） */
const isStepStale = (index: number): boolean => {
  const step = props.steps[index];
  if (!step || step.status !== 'completed' || index === 0) return false;
  const curCompleted = step.completedAt
    ? Date.parse(step.completedAt)
    : Number.NaN;
  for (let i = 0; i < index; i++) {
    const upstream = props.steps[i];
    if (!upstream) continue;
    if (
      upstream.status === 'running' ||
      upstream.status === 'queued' ||
      upstream.status === 'pending' ||
      upstream.status === 'error'
    ) {
      return true;
    }
    const upCompleted = upstream.completedAt
      ? Date.parse(upstream.completedAt)
      : Number.NaN;
    if (
      Number.isFinite(upCompleted) &&
      Number.isFinite(curCompleted) &&
      upCompleted > curCompleted
    ) {
      return true;
    }
  }
  return false;
};

const formatCompactNum = (val: unknown): null | string => {
  const num = Number(val);
  if (!Number.isFinite(num) || num <= 0) return null;
  return num.toLocaleString('zh-CN');
};

const getStepSummaryText = (step: StepState): string => {
  const stats = (step.result?.stats || {}) as Record<string, unknown>;
  const tables = step.result?.tables || {};
  const files = step.result?.files || [];

  if (step.status === 'completed') {
    if (step.stepType === 'data_load') {
      const cells = formatCompactNum(
        stats.n_cells ?? stats.total_cells ?? stats.cell_count,
      );
      const sampleCount =
        stats.n_samples ??
        stats.sample_count ??
        (Array.isArray(step.params?.sample_groups)
          ? step.params.sample_groups.length
          : undefined) ??
        (props.samples?.filter((s) => s.enabled).length || undefined);
      const parts = [
        sampleCount ? `${sampleCount} 样本` : '',
        cells ? `${cells} 细胞` : '',
      ].filter(Boolean);
      if (parts.length > 0) return parts.join(' · ');
    }

    if (step.stepType === 'cell_filter') {
      const after = formatCompactNum(
        stats.cells_after ??
          stats.n_cells_after ??
          stats.filtered_cells ??
          stats.n_cells ??
          stats.cell_count,
      );
      if (after) return `保留 ${after} 细胞`;
    }

    if (step.stepType === 'cluster') {
      const clusters = stats.n_clusters ?? stats.cluster_count;
      const res = step.params?.resolution;
      const parts = [
        clusters !== undefined ? `${clusters} Clusters` : '',
        res !== undefined ? `res=${res}` : '',
      ].filter(Boolean);
      if (parts.length > 0) return parts.join(' · ');
    }

    if (step.stepType === 'marker_gene') {
      const topMarkersCount = tables.top_markers?.data?.length;
      const markerCount = formatCompactNum(
        stats.n_markers ?? stats.marker_count ?? topMarkersCount,
      );
      const method = step.params?.method ?? step.params?.rank_genes_groups_method;
      const parts = [
        markerCount ? `${markerCount} 条显著基因` : '',
        method ? String(method) : '',
      ].filter(Boolean);
      if (parts.length > 0) return parts.join(' · ');
    }

    if (step.stepType === 'cell_annotation') {
      const mappingRows = tables.annotation_mapping?.data;
      const cellTypes = Array.isArray(mappingRows)
        ? new Set(
            mappingRows
              .map((r: any) => r.cell_type || r.annotation)
              .filter(Boolean),
          ).size
        : (stats.n_cell_types ?? stats.cell_type_count);
      if (cellTypes) return `已注释 ${cellTypes} 类细胞群`;
    }

    if (step.stepType === 'report' && files.length > 0) {
      return '已生成 HTML 报告与结果包';
    }
  }

  return STEP_DEFINITIONS[step.stepType]?.description || '等待配置分析参数';
};
</script>

<template>
  <aside class="step-sidebar" :class="{ collapsed }">
    <div class="sidebar-toolbar">
      <span v-if="!collapsed" class="sidebar-toolbar-title">
        <Icon icon="lucide:list-ordered" />
        流程步骤 ({{ completedCount }}/{{ steps.length }})
      </span>
      <Tooltip
        :title="collapsed ? '展开步骤导航' : '折叠步骤导航'"
        placement="right"
      >
        <button
          type="button"
          class="sidebar-collapse-btn"
          @click="emit('toggleCollapse')"
        >
          <Icon
            :icon="collapsed ? 'lucide:chevrons-right' : 'lucide:chevrons-left'"
          />
        </button>
      </Tooltip>
    </div>

    <div class="step-list-scroll">
      <Tooltip
        v-for="(step, index) in steps"
        :key="`${step.stepType}-${index}`"
        :title="
          collapsed
            ? `${index + 1}. ${STEP_LABELS[step.stepType] || step.stepType}（${STATUS_CONFIG[step.status]?.text || step.status}）`
            : ''
        "
        placement="right"
      >
        <div
          class="step-row"
          :class="{
            active: index === activeStepIndex,
            disabled: !isStepAvailable(index),
            completed: step.status === 'completed',
            running: step.status === 'running' || step.status === 'queued',
            error: step.status === 'error',
            stale: isStepStale(index),
          }"
          @click="emit('select', index)"
        >
          <div class="step-index">
            <Icon
              v-if="step.status === 'running'"
              icon="lucide:loader-circle"
              class="spinning"
            />
            <span v-else>{{ index + 1 }}</span>
          </div>
          <template v-if="!collapsed">
            <div class="step-body">
              <div class="step-name">
                <Icon
                  :icon="
                    STEP_DEFINITIONS[step.stepType]?.icon || 'lucide:settings'
                  "
                />
                <span>{{ STEP_LABELS[step.stepType] || step.stepType }}</span>
              </div>
              <div
                class="step-desc"
                :class="{ 'is-summary': step.status === 'completed' }"
                :title="getStepSummaryText(step)"
              >
                {{ getStepSummaryText(step) }}
              </div>
            </div>
            <div class="step-status-col">
              <Tooltip
                v-if="isStepStale(index)"
                title="前置步骤已更新，建议重新执行此步骤"
              >
                <Tag color="warning" class="step-status stale-tag">
                  <Icon icon="lucide:refresh-cw" />
                  <span>需更新</span>
                </Tag>
              </Tooltip>
              <Tag
                v-else
                :color="STATUS_CONFIG[step.status]?.color || 'default'"
                class="step-status"
              >
                <Icon
                  :icon="STATUS_CONFIG[step.status]?.icon || 'lucide:circle'"
                  :class="{ spinning: step.status === 'running' }"
                />
                <span class="step-status-text">
                  {{ STATUS_CONFIG[step.status]?.text || step.status }}
                </span>
              </Tag>
            </div>
          </template>
        </div>
      </Tooltip>
    </div>
  </aside>
</template>

<style scoped>
.step-sidebar {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  padding: 10px;
  overflow: hidden;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.step-sidebar.collapsed {
  align-items: center;
  padding: 10px 6px;
}

.sidebar-toolbar {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 2px 4px 8px;
  margin-bottom: 6px;
  border-bottom: 1px solid var(--workbench-border);
}

.step-sidebar.collapsed .sidebar-toolbar {
  justify-content: center;
  padding-bottom: 6px;
}

.sidebar-toolbar-title {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--workbench-text-muted);
}

.sidebar-toolbar-title :deep(svg) {
  font-size: 15px;
  color: hsl(var(--primary));
}

.sidebar-collapse-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  color: var(--workbench-text-muted);
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 6px;
}

.sidebar-collapse-btn:hover {
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
  border-color: var(--workbench-primary-border);
}

.step-list-scroll {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 8px;
  width: 100%;
  min-height: 0;
  overflow-y: auto;
}

.step-row {
  display: grid;
  grid-template-columns: 26px minmax(0, 1fr) auto;
  gap: 9px;
  align-items: center;
  padding: 10px 11px;
  cursor: pointer;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
  transition:
    border-color 160ms var(--ease-workbench),
    background-color 160ms var(--ease-workbench),
    box-shadow 160ms var(--ease-workbench);
}

.step-sidebar.collapsed .step-row {
  grid-template-columns: 1fr;
  justify-items: center;
  padding: 8px 4px;
}

.step-row:hover {
  background-color: var(--workbench-surface);
  border-color: var(--workbench-border-strong);
}

.step-row.active {
  background-color: var(--workbench-primary-soft);
  border-color: var(--workbench-border-strong);
  box-shadow: inset 3px 0 0 var(--swiss-signal);
}

.step-row.disabled {
  opacity: 0.62;
}

.step-index {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text);
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.step-row.completed .step-index {
  color: hsl(var(--success-foreground));
  background-color: hsl(var(--success));
}

.step-row.running .step-index {
  color: hsl(var(--primary-foreground));
  background-color: hsl(var(--primary));
}

.step-row.error .step-index {
  color: hsl(var(--destructive-foreground));
  background-color: hsl(var(--destructive));
}

.step-body {
  min-width: 0;
}

.step-name {
  display: flex;
  gap: 5px;
  align-items: center;
  font-size: 13px;
  font-weight: 600;
  color: var(--workbench-text);
}

.step-name :deep(svg) {
  flex: none;
  color: hsl(var(--primary));
}

.step-desc {
  margin-top: 2px;
  overflow: hidden;
  font-size: 11.5px;
  color: var(--workbench-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.step-desc.is-summary {
  font-weight: 500;
  color: hsl(var(--success));
}

.step-status-col {
  display: flex;
  align-items: center;
}

.step-status {
  display: inline-flex;
  gap: 3px;
  align-items: center;
  padding-inline: 6px;
  margin-inline-end: 0;
  font-size: 11.5px;
}

.step-status-text {
  font-size: 11px;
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
</style>
