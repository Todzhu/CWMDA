<script lang="ts" setup>
import type { EchartsUIType } from '@vben/plugins/echarts';

import type { UserStatsTrendItem } from '#/api';

import { computed, nextTick, onMounted, ref, watch } from 'vue';

import { EchartsUI, useEcharts } from '@vben/plugins/echarts';
import { usePreferences } from '@vben/preferences';

import { Card } from 'antdv-next';

const props = defineProps<{
  days: number;
  loading: boolean;
  periodSummary: {
    analysis: number;
    logins: number;
    reports: number;
    scPipelines: number;
  };
  trends: UserStatsTrendItem[];
}>();

const { isDark } = usePreferences();
const trendChartRef = ref<EchartsUIType>();
const { renderEcharts } = useEcharts(trendChartRef);

const axisTextColor = computed(() =>
  isDark.value ? 'rgba(255, 255, 255, 0.72)' : '#4b5563',
);
const splitLineColor = computed(() =>
  isDark.value ? 'rgba(255, 255, 255, 0.08)' : '#e5e7eb',
);

const renderTrendChart = () => {
  renderEcharts({
    color: ['#1677ff', '#52c41a', '#faad14', '#722ed1', '#13c2c2'],
    grid: {
      bottom: 28,
      left: 44,
      right: 44,
      top: 38,
    },
    legend: {
      data: ['活跃用户', '登录次数', '分析任务', '报告生成', '单细胞分析'],
      textStyle: { color: axisTextColor.value },
      top: 0,
    },
    series: [
      {
        data: props.trends.map((item) => item.logins),
        name: '登录次数',
        smooth: true,
        type: 'line',
        yAxisIndex: 0,
      },
      {
        data: props.trends.map((item) => item.analysis_tasks),
        name: '分析任务',
        smooth: true,
        type: 'line',
        yAxisIndex: 0,
      },
      {
        data: props.trends.map((item) => item.reports),
        name: '报告生成',
        smooth: true,
        type: 'line',
        yAxisIndex: 0,
      },
      {
        data: props.trends.map((item) => item.active_users),
        name: '活跃用户',
        smooth: true,
        type: 'line',
        yAxisIndex: 1,
      },
      {
        data: props.trends.map((item) => item.sc_pipelines),
        name: '单细胞分析',
        smooth: true,
        type: 'line',
        yAxisIndex: 1,
      },
    ],
    tooltip: {
      trigger: 'axis',
    },
    xAxis: {
      axisLabel: {
        color: axisTextColor.value,
        hideOverlap: true,
      },
      axisLine: { lineStyle: { color: splitLineColor.value } },
      data: props.trends.map((item) => item.date.slice(5)),
      type: 'category',
    },
    yAxis: [
      {
        axisLabel: { color: axisTextColor.value },
        minInterval: 1,
        name: '频次',
        nameTextStyle: { color: axisTextColor.value },
        splitLine: { lineStyle: { color: splitLineColor.value } },
        type: 'value',
      },
      {
        axisLabel: { color: axisTextColor.value },
        minInterval: 1,
        name: '人数 / 流程',
        nameTextStyle: { color: axisTextColor.value },
        splitLine: { show: false },
        type: 'value',
      },
    ],
  });
};

watch(
  [() => props.trends, isDark],
  async () => {
    await nextTick();
    renderTrendChart();
  },
  { deep: true },
);

onMounted(() => {
  if (props.trends.length > 0) {
    renderTrendChart();
  }
});
</script>

<template>
  <Card
    :loading="loading"
    :title="`使用趋势（近 ${days} 天）`"
    class="trend-card"
  >
    <template #extra>
      <span class="period-summary-text tabular-nums">
        单细胞 {{ periodSummary.scPipelines }} · 分析任务
        {{ periodSummary.analysis }} · 报告 {{ periodSummary.reports }}
      </span>
    </template>
    <EchartsUI ref="trendChartRef" height="360px" />
  </Card>
</template>

<style scoped>
.trend-card {
  min-width: 0;
}

.period-summary-text {
  font-size: 12px;
  color: var(--workbench-text-muted);
}
</style>
