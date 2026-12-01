<script lang="ts" setup>
import { Icon } from '@iconify/vue';
import { Card } from 'antdv-next';

export interface MonitorMetricCard {
  icon: string;
  key: string;
  label: string;
  sub: string;
  tone: 'blue' | 'cyan' | 'green' | 'orange' | 'purple';
  value: number | string;
}

defineProps<{
  cards: MonitorMetricCard[];
  loading?: boolean;
}>();
</script>

<template>
  <div class="overview-grid">
    <Card
      v-for="card in cards"
      :key="card.key"
      :loading="loading"
      class="overview-card"
    >
      <div class="metric-content">
        <div class="metric-icon" :class="`tone-${card.tone}`">
          <Icon :icon="card.icon" />
        </div>
        <div class="metric-copy">
          <div class="metric-label">{{ card.label }}</div>
          <div class="metric-value tabular-nums">{{ card.value }}</div>
          <div class="metric-sub tabular-nums" :title="card.sub">
            {{ card.sub }}
          </div>
        </div>
      </div>
    </Card>
  </div>
</template>

<style scoped>
.overview-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.overview-card :deep(.ant-card-body) {
  padding: 16px;
}

.metric-content {
  display: flex;
  gap: 12px;
  align-items: center;
}

.metric-icon {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  font-size: 20px;
  border-radius: var(--radius-control);
}

.tone-blue {
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
}

.tone-green {
  color: hsl(var(--success));
  background-color: var(--workbench-success-soft);
}

.tone-cyan {
  color: #0891b2;
  background-color: rgb(6 182 212 / 14%);
}

.tone-orange {
  color: hsl(var(--warning));
  background-color: var(--workbench-warning-soft);
}

.tone-purple {
  color: #7c3aed;
  background-color: rgb(124 58 237 / 14%);
}

.metric-copy {
  min-width: 0;
}

.metric-label {
  font-size: 13px;
  color: var(--workbench-text-muted);
}

.metric-value {
  margin-top: 3px;
  font-size: 24px;
  font-weight: 700;
  line-height: 1.1;
  color: var(--workbench-text);
}

.metric-sub {
  margin-top: 4px;
  overflow: hidden;
  font-size: 12px;
  color: var(--workbench-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 1280px) {
  .overview-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .overview-grid {
    grid-template-columns: 1fr;
  }
}
</style>
