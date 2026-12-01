<script lang="ts" setup>
import type { MarkerDictItem } from '#/api/sc-pipeline';

import type { StepResult } from '../../types/pipeline';

import { ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import { Button, Input, message } from 'antdv-next';

import { getMarkerDictApi } from '#/api/sc-pipeline';

const props = defineProps<{
  disabled?: boolean;
  organism: string;
  params: Record<string, unknown>;
  result?: StepResult;
}>();

const emit = defineEmits<{
  (e: 'run', params: Record<string, unknown>): void;
  (e: 'update:params', params: Record<string, unknown>): void;
}>();

const annotationRows = ref<
  Array<{ annotation: string; cell_type: string; Cluster: string }>
>([]);
const markerDict = ref<MarkerDictItem[]>([]);
const markerDictCache = new Map<string, MarkerDictItem[]>();
const markerLoading = ref(false);
const markerRows = ref<Array<{ cell_type: string; markers: string }>>([]);

watch(
  () => props.result?.tables?.annotation_mapping?.data,
  (rows) => {
    annotationRows.value = Array.isArray(rows)
      ? rows.map((row: any) => ({
          Cluster: String(row.Cluster ?? ''),
          annotation: String(row.annotation ?? ''),
          cell_type: String(row.cell_type ?? row.annotation ?? ''),
        }))
      : [];
  },
  { immediate: true, deep: true },
);

watch(
  () => [
    props.result?.tables?.marker_gene_selection?.data,
    props.params?.marker_cell_type_genes,
  ],
  ([tableRows, paramRows]) => {
    const sourceRows =
      Array.isArray(tableRows) && tableRows.length > 0
        ? tableRows
        : Array.isArray(paramRows)
          ? paramRows
          : [];
    if (sourceRows.length === 0) return;
    markerRows.value = sourceRows
      .map((row: any) => ({
        cell_type: String(row.cell_type ?? ''),
        markers: Array.isArray(row.markers)
          ? row.markers.join(', ')
          : String(row.markers ?? row.available_markers ?? ''),
      }))
      .filter((row) => row.cell_type && row.markers);
  },
  { immediate: true, deep: true },
);

const fillAllMarkerRows = () => {
  if (markerRows.value.length > 0) return;
  markerRows.value = markerDict.value.map((item) => ({
    cell_type: item.cell_type,
    markers: item.markers.join(', '),
  }));
};

const fetchMarkerDict = async () => {
  const organism = String(props.organism || 'human');
  const cached = markerDictCache.get(organism);
  if (cached) {
    markerDict.value = cached;
    fillAllMarkerRows();
    return;
  }
  markerLoading.value = true;
  try {
    const loaded = await getMarkerDictApi(organism);
    markerDictCache.set(organism, loaded);
    markerDict.value = loaded;
    fillAllMarkerRows();
  } catch {
    markerDict.value = [];
    message.error('常见细胞类型 Marker 加载失败');
  } finally {
    markerLoading.value = false;
  }
};

watch(() => props.organism, fetchMarkerDict, { immediate: true });

const handleAddMarkerRow = () => {
  markerRows.value.push({
    cell_type: `Custom ${markerRows.value.length + 1}`,
    markers: '',
  });
};

const handleRemoveMarkerRow = (index: number) => {
  markerRows.value.splice(index, 1);
};

const handleRunGeneExpression = () => {
  const editableMarkerRows = markerRows.value
    .map((row) => ({
      cell_type: row.cell_type.trim(),
      markers: row.markers
        .replaceAll('，', ',')
        .split(',')
        .map((gene) => gene.trim())
        .filter(Boolean),
    }))
    .filter((row) => row.cell_type && row.markers.length > 0);
  if (editableMarkerRows.length === 0) {
    message.warning('请至少配置一组细胞类型 Marker');
    return;
  }
  const nextParams: Record<string, unknown> = {
    ...props.params,
    annotation_action: 'plot_marker_expression',
    gene_expression_genes: [],
    marker_cell_types: editableMarkerRows.map((row) => row.cell_type),
    marker_cell_type_genes: editableMarkerRows,
  };
  delete nextParams.annotations;
  emit('update:params', nextParams);
  emit('run', nextParams);
};

const handleRunRename = () => {
  const annotations: Record<string, string> = {};
  for (const row of annotationRows.value) {
    if (row.Cluster) {
      annotations[row.Cluster] = row.cell_type || row.annotation || row.Cluster;
    }
  }
  const nextParams: Record<string, unknown> = {
    ...props.params,
    annotation_action: 'manual_revision',
    annotations,
    gene_expression_genes: [],
    marker_cell_type_genes: [],
    marker_cell_types: [],
  };
  emit('update:params', nextParams);
  emit('run', nextParams);
};
</script>

<template>
  <div>
    <section v-if="result?.annotation_provenance" class="config-section">
      <div class="section-title">本次注释来源</div>
      <div class="section-desc">
        {{ result.annotation_provenance.database }} ·
        {{ result.annotation_provenance.method }}
      </div>
      <div
        v-if="result.annotation_provenance.fallback_reason"
        class="section-desc"
      >
        参考资源不可用，已使用本地 Marker：{{
          result.annotation_provenance.fallback_reason
        }}
      </div>
      <div
        v-if="result.annotation_provenance.score_metric"
        class="section-desc"
      >
        候选得分用于比较注释证据，不代表置信概率；无表达证据或得分并列的细胞群标为
        Unknown。
      </div>
    </section>

    <section class="config-section">
      <div class="section-header">
        <div>
          <div class="section-title">
            <Icon icon="lucide:dna" />
            基因表达展示
          </div>
          <div class="section-desc">
            编辑常见细胞类型 Marker，生成基因表达 Dotplot
          </div>
        </div>
        <Button
          type="primary"
          size="small"
          :disabled="disabled || markerLoading"
          @click="handleRunGeneExpression"
        >
          <Icon icon="lucide:scatter-chart" />
          Plot
        </Button>
      </div>
      <div v-if="markerLoading" class="marker-loading">
        正在加载预定义 Marker...
      </div>
      <div class="marker-edit-table">
        <div class="marker-edit-row marker-edit-head">
          <span>cell_type</span>
          <span>markers</span>
          <span></span>
        </div>
        <div
          v-for="(row, index) in markerRows"
          :key="index"
          class="marker-edit-row"
        >
          <Input
            v-model:value="row.cell_type"
            :disabled="disabled"
            size="small"
            placeholder="细胞类型"
          />
          <Input
            v-model:value="row.markers"
            :disabled="disabled"
            size="small"
            placeholder="多个基因用逗号分隔"
          />
          <Button
            :disabled="disabled"
            size="small"
            class="marker-row-remove"
            @click="handleRemoveMarkerRow(index)"
          >
            <Icon icon="lucide:x" />
          </Button>
        </div>
        <Button
          :disabled="disabled"
          size="small"
          class="marker-add-row"
          @click="handleAddMarkerRow"
        >
          <Icon icon="lucide:plus" />
          添加 Marker
        </Button>
      </div>
    </section>

    <section v-if="annotationRows.length > 0" class="config-section">
      <div class="section-header">
        <div>
          <div class="section-title">
            <Icon icon="lucide:table" />
            人工注释修订
          </div>
          <div class="section-desc">
            按 cluster 修改细胞类型名称，重新执行后写入结果
          </div>
        </div>
        <Button
          type="primary"
          size="small"
          :disabled="disabled"
          @click="handleRunRename"
        >
          <Icon icon="lucide:save" />
          更新
        </Button>
      </div>
      <div class="annotation-table">
        <div class="annotation-row annotation-head">
          <span>Cluster</span>
          <span>annotation</span>
          <span>cell_type</span>
        </div>
        <div
          v-for="row in annotationRows"
          :key="row.Cluster"
          class="annotation-row"
        >
          <span class="readonly-cell">{{ row.Cluster }}</span>
          <span class="readonly-cell">{{ row.annotation }}</span>
          <Input
            v-model:value="row.cell_type"
            :disabled="disabled"
            size="small"
          />
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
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

.annotation-table,
.marker-edit-table {
  display: flex;
  flex-direction: column;
  max-height: 260px;
  overflow: auto;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.annotation-row {
  display: grid;
  grid-template-columns: 64px minmax(86px, 1fr) minmax(106px, 1.15fr);
  gap: 10px;
  align-items: center;
  min-height: 34px;
  padding: 5px 10px;
  font-size: 12px;
  border-bottom: 1px solid var(--workbench-border);
}

.annotation-row:last-child {
  border-bottom: 0;
}

.annotation-head,
.marker-edit-head {
  position: sticky;
  top: 0;
  z-index: 1;
  min-height: 32px;
  font-size: 12px;
  font-weight: 600;
  color: var(--workbench-text-muted);
  background-color: var(--workbench-surface-subtle);
  border-bottom: 1px solid var(--workbench-border);
}

.readonly-cell {
  min-width: 0;
  overflow: hidden;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.marker-loading {
  padding: 8px 10px;
  margin-bottom: 10px;
  font-size: 12px;
  color: var(--workbench-text-muted);
  background-color: var(--workbench-surface);
  border: 1px dashed var(--workbench-border);
  border-radius: var(--radius-control);
}

.marker-edit-row {
  display: grid;
  grid-template-columns: minmax(96px, 0.75fr) minmax(160px, 1.4fr) 34px;
  gap: 8px;
  align-items: center;
  min-height: 38px;
  padding: 6px 8px;
  border-bottom: 1px solid var(--workbench-border);
}

.marker-edit-row:last-of-type {
  border-bottom: 0;
}

.marker-row-remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  padding: 0;
  color: var(--workbench-text-muted);
  border-radius: 6px;
}

.marker-add-row {
  justify-content: center;
  margin: 8px;
  border-style: dashed;
  border-radius: var(--radius-control);
}
</style>
