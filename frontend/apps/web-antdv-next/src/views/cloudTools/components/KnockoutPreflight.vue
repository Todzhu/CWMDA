<script setup lang="ts">
import type { KnockoutPreflightResult } from '#/api/analysis-tools';

import { Button, Spin } from 'antdv-next';

defineProps<{
  error: string;
  hint: string;
  result: KnockoutPreflightResult | null;
  status: string;
}>();
defineEmits<{ retry: [] }>();
</script>

<template>
  <section
    class="knockout-check"
    :class="`check-${status}`"
    aria-label="目标基因表达预检查"
    aria-live="polite"
  >
    <div class="check-heading">
      <strong> 目标基因表达预检查 </strong>
      <Spin v-if="status === 'checking' || status === 'waiting'" size="small" />
      <span v-else-if="status === 'passed'"> 检查通过 </span>
      <span v-else-if="status === 'blocked'"> 输入检查未通过 </span>
    </div>
    <p v-if="status === 'idle'">
      {{ hint }}
    </p>
    <p v-else-if="status === 'waiting' || status === 'checking'">
      正在检查所选细胞中的原始 counts，任务尚未提交…
    </p>
    <template v-else-if="result">
      <p class="check-message">
        {{ result.message }}
      </p>
      <dl
        v-if="result.n_cells != null && result.gene_present"
        class="check-metrics"
      >
        <div>
          <dt>检出细胞</dt>
          <dd>{{ result.expressing_cells }} / {{ result.n_cells }}</dd>
        </div>
        <div>
          <dt>检出比例</dt>
          <dd>{{ result.expression_percent }}%</dd>
        </div>
        <div>
          <dt>最低要求</dt>
          <dd>{{ result.min_cells }} 个细胞</dd>
        </div>
      </dl>
      <p v-if="result.sampled">
        筛选后 {{ result.n_cells_selected }} 个细胞，按当前上限抽样
        {{ result.n_cells }} 个进行检查。
      </p>
      <ul v-if="result.suggestions?.length">
        <li v-for="item in result.suggestions" :key="item">
          {{ item }}
        </li>
      </ul>
      <p
        v-for="warning in result.warnings"
        :key="warning"
        class="check-warning"
      >
        {{ warning }}
      </p>
      <details v-if="result.by_celltype?.length" class="check-breakdown">
        <summary>按细胞类型查看检出数</summary>
        <dl>
          <div v-for="group in result.by_celltype" :key="group.name">
            <dt>
              {{ group.name }}
            </dt>
            <dd>{{ group.expressing_cells }} / {{ group.n_cells }}</dd>
          </div>
        </dl>
      </details>
    </template>
    <template v-else-if="status === 'error'">
      <p>
        {{ error }}
      </p>
      <Button size="small" @click="$emit('retry')"> 重新检查 </Button>
    </template>
  </section>
</template>

<style scoped>
.knockout-check {
  padding: 14px 16px;
  margin: 0 24px 18px;
  font-size: 13px;
  line-height: 1.65;
  color: #374151;
  background: #f8fafc;
  border: 1px solid #dce3eb;
  border-radius: 8px;
}

.check-heading {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
}

.check-heading strong {
  font-size: 14px;
}

.knockout-check p {
  margin: 8px 0 0;
  overflow-wrap: anywhere;
}

.check-blocked,
.check-error {
  background: #fff7f4;
  border-color: #edc3b8;
}

.check-blocked .check-heading,
.check-error .check-heading {
  color: #9c3926;
}

.check-passed .check-heading {
  color: #277248;
}

.check-metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin: 12px 0 0;
}

.check-metrics dt {
  font-size: 12px;
  color: #616b78;
}

.check-metrics dd {
  margin: 2px 0 0;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.knockout-check ul {
  padding-left: 18px;
  margin: 10px 0 0;
}

.check-warning {
  color: #795b28;
}

.check-breakdown {
  margin-top: 10px;
}

.check-breakdown summary {
  cursor: pointer;
}

.check-breakdown dl {
  margin: 8px 0 0;
}

.check-breakdown dl > div {
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

.check-breakdown dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
}

.dark .knockout-check {
  color: #ddd;
  background: #242424;
  border-color: #444;
}

.dark .check-heading,
.dark .check-warning,
.dark .check-metrics dt {
  color: #d4c5ae;
}

.dark .check-passed .check-heading {
  color: #8bceaa;
}
/* stylelint-disable order/order -- Keep the mobile override after the base rule. */
@media (max-width: 640px) {
  .knockout-check {
    margin-inline: 16px;
  }
}
</style>
