<script lang="ts" setup>
import type { ServerCpuInfo, ServerMemInfo } from '#/api';

import { computed } from 'vue';

import { $t } from '@vben/locales';
import { Icon } from '@iconify/vue';
import { Card, Progress, Tag } from 'antdv-next';

const props = defineProps<{
  cpuData: ServerCpuInfo;
  loading: boolean;
  memData: ServerMemInfo;
}>();

const getUsageColor = (usage: number) => {
  if (usage >= 85) return '#ef4444';
  if (usage >= 65) return '#f59e0b';
  return '#10b981';
};

const getUsageStatusTag = (usage: number) => {
  if (usage >= 85) return { color: 'error', text: '高负载' };
  if (usage >= 65) return { color: 'warning', text: '较高' };
  return { color: 'success', text: '正常' };
};

const cpuStatus = computed(() => getUsageStatusTag(props.cpuData.usage || 0));
const memStatus = computed(() => getUsageStatusTag(props.memData.usage || 0));
</script>

<template>
  <div class="resource-grid">
    <Card :loading="loading" class="resource-card">
      <template #title>
        <div class="card-title-row">
          <span class="card-title-icon tone-blue">
            <Icon icon="lucide:cpu" />
          </span>
          <span>{{ $t('page.monitor.server.cpu.title') }}</span>
        </div>
      </template>
      <template #extra>
        <Tag :color="cpuStatus.color">{{ cpuStatus.text }}</Tag>
      </template>

      <div class="usage-banner">
        <div class="usage-header">
          <span class="usage-label">
            {{ $t('page.monitor.server.cpu.usage') }}
          </span>
          <span
            :style="{ color: getUsageColor(cpuData.usage) }"
            class="usage-number tabular-nums"
          >
            {{ cpuData.usage ?? 0 }}%
          </span>
        </div>
        <Progress
          :percent="Number(cpuData.usage || 0)"
          :show-info="false"
          :stroke-color="getUsageColor(cpuData.usage)"
          :stroke-width="10"
        />
      </div>

      <div class="stat-subgrid">
        <div class="stat-box">
          <div class="stat-label">
            {{ $t('page.monitor.server.cpu.current_freq') }}
          </div>
          <div class="stat-value tabular-nums">
            {{ (cpuData.current_freq ?? 0).toLocaleString() }}
            <small>MHz</small>
          </div>
        </div>
        <div class="stat-box">
          <div class="stat-label">
            {{ $t('page.monitor.server.cpu.logical_num') }}
          </div>
          <div class="stat-value tabular-nums">
            {{ cpuData.logical_num ?? 0 }}
            <small>核</small>
          </div>
        </div>
        <div class="stat-box">
          <div class="stat-label">
            {{ $t('page.monitor.server.cpu.physical_num') }}
          </div>
          <div class="stat-value tabular-nums">
            {{ cpuData.physical_num ?? 0 }}
            <small>核</small>
          </div>
        </div>
        <div class="stat-box">
          <div class="stat-label">最大频率</div>
          <div class="stat-value tabular-nums">
            {{
              cpuData.max_freq
                ? cpuData.max_freq.toLocaleString()
                : (cpuData.current_freq ?? 0).toLocaleString()
            }}
            <small>MHz</small>
          </div>
        </div>
      </div>
    </Card>

    <Card :loading="loading" class="resource-card">
      <template #title>
        <div class="card-title-row">
          <span class="card-title-icon tone-purple">
            <Icon icon="lucide:memory-stick" />
          </span>
          <span>{{ $t('page.monitor.server.memory.title') }}</span>
        </div>
      </template>
      <template #extra>
        <Tag :color="memStatus.color">{{ memStatus.text }}</Tag>
      </template>

      <div class="usage-banner">
        <div class="usage-header">
          <span class="usage-label">
            {{ $t('page.monitor.server.memory.usage') }}（已用
            {{ memData.used ?? 0 }} GB / {{ memData.total ?? 0 }} GB）
          </span>
          <span
            :style="{ color: getUsageColor(memData.usage) }"
            class="usage-number tabular-nums"
          >
            {{ memData.usage ?? 0 }}%
          </span>
        </div>
        <Progress
          :percent="Number(memData.usage || 0)"
          :show-info="false"
          :stroke-color="getUsageColor(memData.usage)"
          :stroke-width="10"
        />
      </div>

      <div class="stat-subgrid">
        <div class="stat-box">
          <div class="stat-label">
            {{ $t('page.monitor.server.memory.total') }}
          </div>
          <div class="stat-value tabular-nums">
            {{ (memData.total ?? 0).toLocaleString() }}
            <small>GB</small>
          </div>
        </div>
        <div class="stat-box">
          <div class="stat-label">
            {{ $t('page.monitor.server.memory.used') }}
          </div>
          <div class="stat-value tabular-nums">
            {{ (memData.used ?? 0).toLocaleString() }}
            <small>GB</small>
          </div>
        </div>
        <div class="stat-box">
          <div class="stat-label">
            {{ $t('page.monitor.server.memory.free') }}
          </div>
          <div class="stat-value tabular-nums">
            {{ (memData.free ?? 0).toLocaleString() }}
            <small>GB</small>
          </div>
        </div>
        <div class="stat-box">
          <div class="stat-label">
            {{ $t('page.monitor.server.memory.usage') }}
          </div>
          <div
            :style="{ color: getUsageColor(memData.usage) }"
            class="stat-value tabular-nums"
          >
            {{ memData.usage ?? 0 }}
            <small>%</small>
          </div>
        </div>
      </div>
    </Card>
  </div>
</template>

<style scoped>
.resource-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.card-title-row {
  display: flex;
  gap: 10px;
  align-items: center;
  font-weight: 600;
}

.card-title-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  font-size: 16px;
  border-radius: 6px;
}

.tone-blue {
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
}

.tone-purple {
  color: #7c3aed;
  background-color: rgb(124 58 237 / 14%);
}

.usage-banner {
  padding: 14px 16px;
  margin-bottom: 14px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.usage-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 8px;
}

.usage-label {
  font-size: 13px;
  color: var(--workbench-text-muted);
}

.usage-number {
  font-size: 22px;
  font-weight: 700;
}

.stat-subgrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.stat-box {
  padding: 12px 14px;
  background-color: var(--workbench-surface-subtle);
  border-radius: var(--radius-control);
}

.stat-label {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.stat-value {
  margin-top: 4px;
  font-size: 18px;
  font-weight: 600;
  color: var(--workbench-text);
}

.stat-value small {
  margin-left: 2px;
  font-size: 12px;
  font-weight: 400;
  color: var(--workbench-text-muted);
}

@media (max-width: 1024px) {
  .resource-grid {
    grid-template-columns: 1fr;
  }
}
</style>
