<script lang="ts" setup>
import type {
  ServerCpuInfo,
  ServerDiskInfo,
  ServerMemInfo,
  ServerServiceInfo,
  ServerSysInfo,
} from '#/api';

import {
  computed,
  onActivated,
  onDeactivated,
  onMounted,
  onUnmounted,
  ref,
  watch,
} from 'vue';

import { Page } from '@vben/common-ui';
import { $t } from '@vben/locales';
import { Icon } from '@iconify/vue';

import { getServerMonitorApi } from '#/api';
import { MonitorToolbar } from '#/shared';

import ServerResourceCards from './components/ServerResourceCards.vue';
import ServerServiceAndDisk from './components/ServerServiceAndDisk.vue';

const loading = ref(false);
const refreshInterval = ref(0);
const lastUpdated = ref('');
let refreshTimer: null | ReturnType<typeof setInterval> = null;

const refreshOptions = [
  { label: '手动刷新', value: 0 },
  { label: '10 秒自动刷新', value: 10_000 },
  { label: '30 秒自动刷新', value: 30_000 },
  { label: '60 秒自动刷新', value: 60_000 },
];

const cpuData = ref<ServerCpuInfo>({
  current_freq: 0,
  logical_num: 0,
  max_freq: 0,
  min_freq: 0,
  physical_num: 0,
  usage: 0,
});
const memData = ref<ServerMemInfo>({ free: 0, total: 0, usage: 0, used: 0 });
const sysData = ref<ServerSysInfo>({ arch: '-', ip: '-', name: '-', os: '-' });
const serviceData = ref<Partial<ServerServiceInfo>>({});
const diskData = ref<ServerDiskInfo[]>([]);

const systemItems = computed(() => [
  { icon: 'lucide:server', key: 'name', label: $t('page.monitor.server.system.name'), value: sysData.value.name || '-' },
  { icon: 'lucide:globe', key: 'ip', label: $t('page.monitor.server.system.ip'), value: sysData.value.ip || '-' },
  { icon: 'lucide:terminal', key: 'os', label: $t('page.monitor.server.system.os'), value: sysData.value.os || '-' },
  { icon: 'lucide:cpu', key: 'arch', label: $t('page.monitor.server.system.arch'), value: sysData.value.arch || '-' },
]);

const fetchServerData = async () => {
  loading.value = true;
  try {
    const res = await getServerMonitorApi();
    cpuData.value = res.cpu || cpuData.value;
    memData.value = res.mem || memData.value;
    sysData.value = res.sys || sysData.value;
    serviceData.value = res.service || {};
    diskData.value = res.disk || [];
    lastUpdated.value = new Date().toLocaleTimeString('zh-CN', {
      hour12: false,
    });
  } catch (error) {
    console.error(error);
  } finally {
    loading.value = false;
  }
};

const stopRefreshTimer = () => {
  if (refreshTimer) {
    clearInterval(refreshTimer);
    refreshTimer = null;
  }
};

const setupRefreshTimer = () => {
  stopRefreshTimer();
  if (refreshInterval.value > 0) {
    refreshTimer = setInterval(() => {
      if (!loading.value) {
        void fetchServerData();
      }
    }, refreshInterval.value);
  }
};

watch(refreshInterval, setupRefreshTimer);

onMounted(() => {
  void fetchServerData();
  setupRefreshTimer();
});
onActivated(() => {
  void fetchServerData();
  setupRefreshTimer();
});
onDeactivated(stopRefreshTimer);
onUnmounted(stopRefreshTimer);
</script>

<template>
  <Page content-class="server-monitor-page">
    <MonitorToolbar
      v-model:refresh-interval="refreshInterval"
      :last-updated="lastUpdated"
      :loading="loading"
      :refresh-options="refreshOptions"
      description="实时查看计算节点 CPU、内存、后端服务进程与存储挂载水位。"
      title="服务器状态监控"
      @refresh="fetchServerData"
    />

    <div class="system-strip">
      <div
        v-for="item in systemItems"
        :key="item.key"
        class="system-strip-item"
      >
        <div class="strip-icon">
          <Icon :icon="item.icon" />
        </div>
        <div class="strip-meta">
          <span class="strip-label">{{ item.label }}</span>
          <span class="strip-value" :title="item.value">{{ item.value }}</span>
        </div>
      </div>
    </div>

    <ServerResourceCards
      :cpu-data="cpuData"
      :loading="loading"
      :mem-data="memData"
    />

    <ServerServiceAndDisk
      :disk-data="diskData"
      :loading="loading"
      :service-data="serviceData"
    />
  </Page>
</template>

<style scoped>
:deep(.server-monitor-page) {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.system-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.system-strip-item {
  display: flex;
  gap: 12px;
  align-items: center;
  min-width: 0;
  padding: 14px 16px;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.strip-icon {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  font-size: 18px;
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
  border-radius: var(--radius-control);
}

.strip-meta {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.strip-label {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.strip-value {
  overflow: hidden;
  font-size: 14px;
  font-weight: 600;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 1024px) {
  .system-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .system-strip {
    grid-template-columns: 1fr;
  }
}
</style>
