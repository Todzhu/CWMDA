<script lang="ts" setup>
import type { StepResult, StepType } from '../../types/pipeline';

import { computed } from 'vue';

const props = defineProps<{
  result?: StepResult;
  stepType?: StepType;
}>();

const STAT_LABEL_MAP: Record<string, { label: string; unit?: string }> = {
  n_cells: { label: '细胞总数' },
  total_cells: { label: '细胞总数' },
  cell_count: { label: '细胞总数' },
  n_genes: { label: '基因总数' },
  total_genes: { label: '基因总数' },
  gene_count: { label: '基因总数' },
  n_samples: { label: '样本数量' },
  sample_count: { label: '样本数量' },
  n_cells_before: { label: '过滤前细胞数' },
  cells_before: { label: '过滤前细胞数' },
  initial_cells: { label: '过滤前细胞数' },
  n_cells_after: { label: '过滤后细胞数' },
  cells_after: { label: '过滤后细胞数' },
  filtered_cells: { label: '过滤后细胞数' },
  genes_before: { label: '过滤前基因数' },
  genes_after: { label: '过滤后基因数' },
  retention_rate: { label: '细胞保留率', unit: '%' },
  cell_retention_rate: { label: '细胞保留率', unit: '%' },
  n_hvg: { label: '高变基因 (HVG)' },
  hvg_count: { label: '高变基因 (HVG)' },
  pca_components: { label: 'PCA 主成分数' },
  n_clusters: { label: '聚类簇数 (Clusters)' },
  cluster_count: { label: '聚类簇数 (Clusters)' },
  n_markers: { label: '显著 Marker 数' },
  marker_count: { label: '显著 Marker 数' },
  n_cell_types: { label: '注释细胞类型数' },
  cell_type_count: { label: '注释细胞类型数' },
  marker_cell_type_count: { label: '绘制细胞类型数' },
  marker_gene_count: { label: '展示 Marker 基因数' },
  median_genes: { label: '中位基因数/细胞' },
  median_umis: { label: '中位 UMI/细胞' },
  median_counts: { label: '中位 UMI/细胞' },
};

const statSummaryItems = computed(() => {
  const rawStats = (props.result?.stats || {}) as Record<string, unknown>;
  const seenLabels = new Set<string>();
  const items: Array<{ key: string; label: string; value: string }> = [];

  for (const [key, val] of Object.entries(rawStats)) {
    const meta = STAT_LABEL_MAP[key];
    if (!meta || seenLabels.has(meta.label)) continue;
    if (
      val === null ||
      val === undefined ||
      val === '' ||
      typeof val === 'object'
    ) {
      continue;
    }
    seenLabels.add(meta.label);
    const num = Number(val);
    let formatted = String(val);
    if (Number.isFinite(num)) {
      if (meta.unit === '%') {
        const pct = num <= 1 && num > 0 ? num * 100 : num;
        formatted = `${Number(pct.toFixed(1))}%`;
      } else if (Number.isInteger(num)) {
        formatted = num.toLocaleString('zh-CN');
      } else {
        formatted = String(Number(num.toFixed(2)));
      }
    }
    items.push({ key, label: meta.label, value: formatted });
  }

  if (props.stepType === 'marker_gene' && items.length === 0) {
    const topMarkers = props.result?.tables?.top_markers?.data || [];
    if (topMarkers.length > 0) {
      const clusters = new Set(
        topMarkers
          .map((r: any) => r.Cluster ?? r.cluster)
          .filter((v) => v !== undefined),
      ).size;
      if (clusters > 0) {
        items.push({
          key: 'marker_clusters',
          label: '覆盖 Cluster 数',
          value: String(clusters),
        });
      }
      items.push({
        key: 'top_markers_rows',
        label: '表格基因条目',
        value: topMarkers.length.toLocaleString('zh-CN'),
      });
    }
  }

  return items.slice(0, 6);
});
</script>

<template>
  <div v-if="statSummaryItems.length > 0" class="stats-summary-strip">
    <div
      v-for="stat in statSummaryItems"
      :key="stat.key"
      class="stat-summary-card"
    >
      <span class="stat-summary-label">{{ stat.label }}</span>
      <strong class="stat-summary-value">{{ stat.value }}</strong>
    </div>
  </div>
</template>

<style scoped>
.stats-summary-strip {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(136px, 1fr));
  gap: 8px;
}

.stat-summary-card {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 8px 12px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.stat-summary-label {
  font-size: 11.5px;
  color: var(--workbench-text-muted);
}

.stat-summary-value {
  font-size: 15px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: hsl(var(--primary));
}
</style>
