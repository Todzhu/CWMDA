<script lang="ts" setup>
import type {
  UserStatsOverview,
  UserStatsRankings,
  UserStatsTrendItem,
  UserStatsUserItem,
} from '#/api';
import type { MonitorMetricCard } from '#/views/monitor/components/MetricOverviewGrid.vue';

import { computed, onMounted, reactive, ref, watch } from 'vue';

import { Page } from '@vben/common-ui';
import { Select } from 'antdv-next';

import {
  getUserStatsOverviewApi,
  getUserStatsRankingsApi,
  getUserStatsTrendsApi,
  getUserStatsUsersApi,
} from '#/api';
import { MonitorToolbar } from '#/shared';
import MetricOverviewGrid from '#/views/monitor/components/MetricOverviewGrid.vue';

import UserStatsRankingCard from './components/UserStatsRankingCard.vue';
import UserStatsTableCard from './components/UserStatsTableCard.vue';
import UserStatsTrendCard from './components/UserStatsTrendCard.vue';

const rangeOptions = [
  { label: '近 7 天', value: 7 },
  { label: '近 30 天', value: 30 },
  { label: '近 90 天', value: 90 },
];

const loading = ref(false);
const tableLoading = ref(false);
const days = ref(7);
const keyword = ref('');
const lastUpdated = ref('');

const overview = ref<UserStatsOverview>();
const trends = ref<UserStatsTrendItem[]>([]);
const rankings = ref<UserStatsRankings>({
  analysis_task: [],
  login: [],
  report: [],
  sc_pipeline: [],
  storage: [],
});
const users = ref<UserStatsUserItem[]>([]);
const userTotal = ref(0);
const userQuery = reactive({
  page: 1,
  page_size: 20,
});

const periodSummary = computed(() =>
  trends.value.reduce(
    (acc, item) => {
      acc.logins += item.logins || 0;
      acc.analysis += item.analysis_tasks || 0;
      acc.reports += item.reports || 0;
      acc.scPipelines += item.sc_pipelines || 0;
      return acc;
    },
    { analysis: 0, logins: 0, reports: 0, scPipelines: 0 },
  ),
);

const overviewCards = computed<MonitorMetricCard[]>(() => [
  {
    icon: 'lucide:users',
    key: 'total_users',
    label: '总用户',
    sub: `启用账户 ${overview.value?.enabled_users ?? 0}`,
    tone: 'blue',
    value: overview.value?.total_users ?? 0,
  },
  {
    icon: 'lucide:user-check',
    key: 'today_active_users',
    label: '今日活跃',
    sub: `近 7 日活跃 ${overview.value?.week_active_users ?? 0}`,
    tone: 'green',
    value: overview.value?.today_active_users ?? 0,
  },
  {
    icon: 'lucide:log-in',
    key: 'today_logins',
    label: '今日登录',
    sub: `近 ${days.value} 天累计 ${periodSummary.value.logins} 次`,
    tone: 'cyan',
    value: overview.value?.today_logins ?? 0,
  },
  {
    icon: 'lucide:list-checks',
    key: 'today_jobs',
    label: '今日任务',
    sub: `今日失败 ${overview.value?.today_failed_jobs ?? 0} · 近 ${days.value} 天单细胞 ${periodSummary.value.scPipelines} 个`,
    tone: 'orange',
    value:
      (overview.value?.today_analysis_tasks ?? 0) +
      (overview.value?.today_reports ?? 0) +
      (overview.value?.today_sc_pipelines ?? 0),
  },
  {
    icon: 'lucide:database',
    key: 'storage',
    label: '平台存储',
    sub: '用户数据文件总占用',
    tone: 'purple',
    value: overview.value?.total_storage_text ?? '0 B',
  },
]);

const fetchUsers = async () => {
  tableLoading.value = true;
  try {
    const result = await getUserStatsUsersApi({
      days: days.value,
      keyword: keyword.value || undefined,
      page: userQuery.page,
      page_size: userQuery.page_size,
    });
    users.value = result.items;
    userTotal.value = result.total;
  } finally {
    tableLoading.value = false;
  }
};

const fetchDashboard = async () => {
  loading.value = true;
  try {
    const [overviewData, trendData, rankingData] = await Promise.all([
      getUserStatsOverviewApi(),
      getUserStatsTrendsApi({ days: days.value }),
      getUserStatsRankingsApi({ days: days.value, limit: 10 }),
    ]);
    overview.value = overviewData;
    trends.value = trendData;
    rankings.value = rankingData;
    lastUpdated.value = new Date().toLocaleTimeString('zh-CN', {
      hour12: false,
    });
  } finally {
    loading.value = false;
  }
};

const refreshAll = async () => {
  await Promise.all([fetchDashboard(), fetchUsers()]);
};

const handleSearch = (value: string) => {
  keyword.value = value.trim();
  userQuery.page = 1;
  void fetchUsers();
};

const handlePageChange = (page: number, pageSize: number) => {
  userQuery.page = page;
  userQuery.page_size = pageSize;
  void fetchUsers();
};

watch(days, () => {
  userQuery.page = 1;
  void refreshAll();
});

onMounted(() => {
  void refreshAll();
});
</script>

<template>
  <Page content-class="user-stats-page">
    <MonitorToolbar
      :last-updated="lastUpdated"
      :loading="loading || tableLoading"
      :show-refresh-select="false"
      description="汇总登录、云工具任务、报账报告、单细胞分析流程与用户存储占用情况。"
      title="平台用户使用统计"
      @refresh="refreshAll"
    >
      <template #extra>
        <Select
          v-model:value="days"
          :options="rangeOptions"
          class="range-select"
        />
      </template>
    </MonitorToolbar>

    <MetricOverviewGrid :cards="overviewCards" :loading="loading" />

    <div class="main-grid">
      <UserStatsTrendCard
        :days="days"
        :loading="loading"
        :period-summary="periodSummary"
        :trends="trends"
      />
      <UserStatsRankingCard :loading="loading" :rankings="rankings" />
    </div>

    <UserStatsTableCard
      v-model:keyword="keyword"
      :days="days"
      :loading="tableLoading"
      :page="userQuery.page"
      :page-size="userQuery.page_size"
      :total="userTotal"
      :users="users"
      @page-change="handlePageChange"
      @search="handleSearch"
    />
  </Page>
</template>

<style scoped>
:deep(.user-stats-page) {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 0;
}

.range-select {
  width: 120px;
}

.main-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(360px, 0.9fr);
  gap: 16px;
}

@media (max-width: 1280px) {
  .main-grid {
    grid-template-columns: 1fr;
  }
}
</style>
