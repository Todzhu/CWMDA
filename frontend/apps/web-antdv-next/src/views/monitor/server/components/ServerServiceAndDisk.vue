<script lang="ts" setup>
import type { ServerDiskInfo, ServerServiceInfo } from '#/api';

import { computed } from 'vue';

import { $t } from '@vben/locales';
import { Icon } from '@iconify/vue';
import { Button, Card, message, Progress, Table, Tag } from 'antdv-next';

const props = defineProps<{
  diskData: ServerDiskInfo[];
  loading: boolean;
  serviceData: Partial<ServerServiceInfo>;
}>();

const getUsageColor = (usage: number) => {
  if (usage >= 85) return '#ef4444';
  if (usage >= 65) return '#f59e0b';
  return '#10b981';
};

const parsePercent = (val?: number | string): number => {
  if (typeof val === 'number') return Number(val.toFixed(2));
  if (!val) return 0;
  const num = Number.parseFloat(String(val).replace('%', ''));
  return Number.isFinite(num) ? Number(num.toFixed(2)) : 0;
};

const isDataMount = (dir: string) => {
  if (!dir) return false;
  return (
    dir.startsWith('/mnt') ||
    dir.startsWith('/data') ||
    dir.toLowerCase().includes('nexdata')
  );
};

const serviceItems = computed(() => {
  const s = props.serviceData;
  return [
    {
      key: 'name',
      label: $t('page.monitor.server.service.name'),
      value: s.name ? `${s.name} (${s.version || '-'})` : '-',
    },
    {
      key: 'cpu_usage',
      label: $t('page.monitor.server.service.cpu_usage'),
      value: s.cpu_usage || '0.00%',
    },
    {
      key: 'mem_rss',
      label: $t('page.monitor.server.service.mem_rss'),
      value: s.mem_rss || '-',
    },
    {
      key: 'mem_vms',
      label: $t('page.monitor.server.service.mem_vms'),
      value: s.mem_vms || '-',
    },
    {
      key: 'mem_free',
      label: $t('page.monitor.server.service.mem_free'),
      value: s.mem_free || '-',
    },
    {
      key: 'startup',
      label: $t('page.monitor.server.service.startup'),
      value: s.startup || '-',
    },
    {
      key: 'elapsed',
      label: $t('page.monitor.server.service.elapsed'),
      value: s.elapsed || '-',
    },
    {
      copyable: true,
      fullRow: true,
      key: 'home',
      label: $t('page.monitor.server.service.home'),
      value: s.home || '-',
    },
  ];
});

const diskColumns = [
  { dataIndex: 'dir', key: 'dir', title: $t('page.monitor.server.disk.dir'), width: 220 },
  { dataIndex: 'device', key: 'device', title: $t('page.monitor.server.disk.device'), width: 240 },
  { dataIndex: 'type', key: 'type', title: $t('page.monitor.server.disk.type'), width: 120 },
  { dataIndex: 'total', key: 'total', title: $t('page.monitor.server.disk.total'), width: 130 },
  { dataIndex: 'used', key: 'used', title: $t('page.monitor.server.disk.used'), width: 130 },
  { dataIndex: 'free', key: 'free', title: $t('page.monitor.server.disk.free'), width: 130 },
  { dataIndex: 'usage', key: 'usage', title: $t('page.monitor.server.disk.usage'), width: 220 },
];

const copyText = async (text: string) => {
  if (!text || text === '-') return;
  try {
    await navigator.clipboard.writeText(text);
    message.success('已复制路径');
  } catch {
    message.warning('复制失败，请手动选择复制');
  }
};
</script>

<template>
  <Card :loading="loading" class="section-card">
    <template #title>
      <div class="card-title-row">
        <span class="card-title-icon tone-green">
          <Icon icon="lucide:settings-2" />
        </span>
        <span>{{ $t('page.monitor.server.service.title') }}</span>
      </div>
    </template>
    <div class="service-grid">
      <div
        v-for="item in serviceItems"
        :key="item.key"
        :class="{ 'service-cell-full': item.fullRow }"
        class="service-cell"
      >
        <span class="service-label">{{ item.label }}</span>
        <div class="service-value-wrap">
          <span class="service-value" :title="item.value">
            {{ item.value }}
          </span>
          <Button
            v-if="item.copyable && item.value && item.value !== '-'"
            size="small"
            type="text"
            @click="copyText(item.value)"
          >
            <Icon icon="lucide:copy" />
          </Button>
        </div>
      </div>
    </div>
  </Card>

  <Card :loading="loading" class="section-card">
    <template #title>
      <div class="card-title-row">
        <span class="card-title-icon tone-orange">
          <Icon icon="lucide:hard-drive" />
        </span>
        <span>{{ $t('page.monitor.server.disk.title') }}</span>
      </div>
    </template>
    <Table
      :columns="diskColumns"
      :data-source="diskData"
      :pagination="false"
      :scroll="{ x: 960 }"
      row-key="dir"
      size="middle"
    >
      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'dir'">
          <div class="mount-cell">
            <span class="mount-dir">{{ record.dir }}</span>
            <Tag v-if="isDataMount(record.dir)" color="processing">数据盘</Tag>
            <Tag v-else-if="record.dir === '/'" color="default">系统盘</Tag>
          </div>
        </template>
        <template v-else-if="column.key === 'type'">
          <Tag>{{ record.type }}</Tag>
        </template>
        <template v-else-if="column.key === 'usage'">
          <div class="disk-usage-cell">
            <Progress
              :percent="parsePercent(record.usage)"
              :show-info="false"
              :stroke-color="getUsageColor(parsePercent(record.usage))"
              size="small"
            />
            <span
              :style="{ color: getUsageColor(parsePercent(record.usage)) }"
              class="disk-usage-text tabular-nums"
            >
              {{ record.usage }}
            </span>
          </div>
        </template>
      </template>
    </Table>
  </Card>
</template>

<style scoped>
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

.tone-green {
  color: hsl(var(--success));
  background-color: var(--workbench-success-soft);
}

.tone-orange {
  color: hsl(var(--warning));
  background-color: var(--workbench-warning-soft);
}

.service-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.service-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  padding: 10px 12px;
  background-color: var(--workbench-surface-subtle);
  border-radius: var(--radius-control);
}

.service-cell-full {
  grid-column: 1 / -1;
}

.service-label {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.service-value-wrap {
  display: flex;
  gap: 6px;
  align-items: center;
  min-width: 0;
}

.service-value {
  overflow: hidden;
  font-size: 13px;
  font-weight: 500;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mount-cell {
  display: flex;
  gap: 8px;
  align-items: center;
}

.mount-dir {
  font-family: var(--font-mono);
  font-size: 13px;
}

.disk-usage-cell {
  display: flex;
  gap: 10px;
  align-items: center;
}

.disk-usage-text {
  min-width: 52px;
  font-size: 13px;
  font-weight: 600;
  text-align: right;
}

@media (max-width: 1024px) {
  .service-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .service-grid {
    grid-template-columns: 1fr;
  }
}
</style>
