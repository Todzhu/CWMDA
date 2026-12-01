<script lang="ts" setup>
import type { RedisCommandStatItem } from '#/api';
import type { MonitorMetricCard } from '#/views/monitor/components/MetricOverviewGrid.vue';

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
import { Card, Tag } from 'antdv-next';

import { getRedisMonitorApi } from '#/api';
import { MonitorToolbar } from '#/shared';
import MetricOverviewGrid from '#/views/monitor/components/MetricOverviewGrid.vue';
import ActiveSeries from '#/views/monitor/redis/components/active-series.vue';
import CommandsSeries from '#/views/monitor/redis/components/commands-series.vue';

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

const redisInfo = ref<Record<string, any>>({});
const redisStats = ref<RedisCommandStatItem[]>([]);

const parseMemoryToMB = (memStr?: string): number => {
  if (!memStr) return 0;
  const match = String(memStr).trim().match(/^([\d.]+)\s*([BKMGT])(?:I?B)?$/i);
  if (!match || !match[1]) return 0;
  const value = Number.parseFloat(match[1]);
  if (!Number.isFinite(value)) return 0;
  switch ((match[2] || 'B').toUpperCase()) {
    case 'G': {
      return value * 1024;
    }
    case 'K': {
      return value / 1024;
    }
    case 'M': {
      return value;
    }
    case 'T': {
      return value * 1024 * 1024;
    }
    default: {
      return value / 1024 / 1024;
    }
  }
};

const usedMemoryMb = computed(() =>
  Number(parseMemoryToMB(redisInfo.value?.used_memory_human).toFixed(2)),
);
const rssMemoryMb = computed(() =>
  Number(parseMemoryToMB(redisInfo.value?.used_memory_rss_human).toFixed(2)),
);
const maxMemoryMb = computed(() =>
  Number(parseMemoryToMB(redisInfo.value?.maxmemory_human).toFixed(2)),
);
const redisUsedMemory = computed(() => [
  {
    name: $t('page.monitor.redis.info.used_memory_human'),
    value: usedMemoryMb.value,
  },
]);

const formatNumber = (val?: number | string) => {
  const num = Number(val);
  return Number.isFinite(num) ? num.toLocaleString() : val || '0';
};

const overviewCards = computed<MonitorMetricCard[]>(() => {
  const info = redisInfo.value || {};
  const maxMemText =
    !info.maxmemory_human || info.maxmemory_human === '0B'
      ? '无限制'
      : info.maxmemory_human;
  return [
    {
      icon: 'lucide:key-round',
      key: 'keys_num',
      label: $t('page.monitor.redis.info.keys_num'),
      sub: `版本 v${info.redis_version || '-'}`,
      tone: 'blue',
      value: formatNumber(info.keys_num),
    },
    {
      icon: 'lucide:zap',
      key: 'ops',
      label: $t('page.monitor.redis.info.instantaneous_ops_per_sec'),
      sub: `累计 ${formatNumber(info.total_commands_processed)} 次`,
      tone: 'green',
      value: `${formatNumber(info.instantaneous_ops_per_sec)} /s`,
    },
    {
      icon: 'lucide:memory-stick',
      key: 'memory',
      label: $t('page.monitor.redis.info.used_memory_human'),
      sub: `RSS 物理占用 ${info.used_memory_rss_human || '0B'}`,
      tone: 'purple',
      value: info.used_memory_human || '0B',
    },
    {
      icon: 'lucide:network',
      key: 'clients',
      label: $t('page.monitor.redis.info.connected_clients'),
      sub: `阻塞 ${info.blocked_clients || 0} / 拒绝 ${info.rejected_connections || 0}`,
      tone: 'cyan',
      value: formatNumber(info.connected_clients),
    },
    {
      icon: 'lucide:pie-chart',
      key: 'frag',
      label: $t('page.monitor.redis.info.mem_fragmentation_ratio'),
      sub: `最大内存限制: ${maxMemText}`,
      tone: 'orange',
      value: info.mem_fragmentation_ratio || '0',
    },
  ];
});

const redisDetailItems = computed(() => [
  { key: 'redis_version', label: $t('page.monitor.redis.info.redis_version'), value: redisInfo.value?.redis_version || '-' },
  { key: 'redis_mode', label: $t('page.monitor.redis.info.redis_mode'), tag: true, value: redisInfo.value?.redis_mode || '-' },
  { key: 'role', label: $t('page.monitor.redis.info.role'), tag: true, value: redisInfo.value?.role || '-' },
  { key: 'tcp_port', label: $t('page.monitor.redis.info.tcp_port'), value: redisInfo.value?.tcp_port || '-' },
  { key: 'uptime', label: $t('page.monitor.redis.info.uptime'), value: redisInfo.value?.uptime || '-' },
  { key: 'total_commands_processed', label: $t('page.monitor.redis.info.total_commands_processed'), value: formatNumber(redisInfo.value?.total_commands_processed) },
  { key: 'connected_clients', label: $t('page.monitor.redis.info.connected_clients'), value: formatNumber(redisInfo.value?.connected_clients) },
  { key: 'blocked_clients', label: $t('page.monitor.redis.info.blocked_clients'), value: formatNumber(redisInfo.value?.blocked_clients) },
]);

const fetchRedisData = async () => {
  loading.value = true;
  try {
    const res = await getRedisMonitorApi();
    redisInfo.value = res.info || {};
    redisStats.value = res.stats || [];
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
        void fetchRedisData();
      }
    }, refreshInterval.value);
  }
};

watch(refreshInterval, setupRefreshTimer);

onMounted(() => {
  void fetchRedisData();
  setupRefreshTimer();
});
onActivated(() => {
  void fetchRedisData();
  setupRefreshTimer();
});
onDeactivated(stopRefreshTimer);
onUnmounted(stopRefreshTimer);
</script>

<template>
  <Page content-class="redis-monitor-page">
    <MonitorToolbar
      v-model:refresh-interval="refreshInterval"
      :last-updated="lastUpdated"
      :loading="loading"
      :refresh-options="refreshOptions"
      description="实时监控平台缓存、在线会话与 Celery 消息队列内存水位与命令吞吐。"
      title="Redis 缓存与队列监控"
      @refresh="fetchRedisData"
    />

    <MetricOverviewGrid :cards="overviewCards" :loading="loading" />

    <div class="charts-grid">
      <Card
        :loading="loading"
        :title="$t('page.monitor.redis.cards.commands.title')"
        class="chart-card"
      >
        <template #extra>
          <span class="chart-hint">按调用频次聚合并展示 Top 8 命令</span>
        </template>
        <CommandsSeries :stats="redisStats" />
      </Card>

      <Card
        :loading="loading"
        :title="$t('page.monitor.redis.cards.memory.title')"
        class="chart-card"
      >
        <ActiveSeries
          :max-memory-mb="maxMemoryMb"
          :memory="redisUsedMemory"
          :rss-memory-mb="rssMemoryMb"
        />
        <div class="memory-footer">
          <div class="memory-pill">
            <span>已分配内存</span>
            <strong>{{ redisInfo.used_memory_human || '0B' }}</strong>
          </div>
          <div class="memory-pill">
            <span>RSS 物理内存</span>
            <strong>{{ redisInfo.used_memory_rss_human || '0B' }}</strong>
          </div>
          <div class="memory-pill">
            <span>内存碎片率</span>
            <strong>{{ redisInfo.mem_fragmentation_ratio || '0' }}</strong>
          </div>
        </div>
      </Card>
    </div>

    <Card
      :loading="loading"
      :title="$t('page.monitor.redis.info.title')"
      class="info-card"
    >
      <div class="info-grid">
        <div
          v-for="item in redisDetailItems"
          :key="item.key"
          class="info-cell"
        >
          <span class="info-label">{{ item.label }}</span>
          <div class="info-value">
            <Tag v-if="item.tag" color="processing">{{ item.value }}</Tag>
            <span v-else>{{ item.value }}</span>
          </div>
        </div>
      </div>
    </Card>
  </Page>
</template>

<style scoped>
:deep(.redis-monitor-page) {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.charts-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.chart-hint {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.memory-footer {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-top: 8px;
}

.memory-pill {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 12px;
  text-align: center;
  background-color: var(--workbench-surface-subtle);
  border-radius: var(--radius-control);
}

.memory-pill span {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.memory-pill strong {
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text);
}

.info-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.info-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  background-color: var(--workbench-surface-subtle);
  border-radius: var(--radius-control);
}

.info-label {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.info-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--workbench-text);
}

@media (max-width: 1024px) {
  .charts-grid {
    grid-template-columns: 1fr;
  }

  .info-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .memory-footer,
  .info-grid {
    grid-template-columns: 1fr;
  }
}
</style>
