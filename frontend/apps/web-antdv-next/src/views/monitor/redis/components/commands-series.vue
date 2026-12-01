<script lang="ts" setup>
import type { PropType } from 'vue';

import type { EchartsUIType } from '@vben/plugins/echarts';

import type { RedisCommandStatItem } from '#/api';

import { computed, onMounted, ref, watch } from 'vue';

import { EchartsUI, useEcharts } from '@vben/plugins/echarts';
import { usePreferences } from '@vben/preferences';

const props = defineProps({
  stats: {
    type: Array as PropType<RedisCommandStatItem[]>,
    default: () => [] as RedisCommandStatItem[],
  },
});

const { isDark } = usePreferences();
const chartRef = ref<EchartsUIType>();
const { renderEcharts } = useEcharts(chartRef);

const labelColor = computed(() =>
  isDark.value ? 'rgba(255, 255, 255, 0.82)' : '#1F2329',
);

const normalizedData = computed(() => {
  const parsed = (props.stats || [])
    .map((item) => ({
      name: String(item.name || '-').toUpperCase(),
      value: Number(item.value) || 0,
    }))
    .filter((item) => item.value > 0)
    .sort((a, b) => b.value - a.value);

  if (parsed.length <= 8) {
    return parsed;
  }

  const topItems = parsed.slice(0, 8);
  const othersValue = parsed
    .slice(8)
    .reduce((sum, item) => sum + item.value, 0);

  if (othersValue > 0) {
    topItems.push({
      name: '其他 (OTHERS)',
      value: othersValue,
    });
  }
  return topItems;
});

const renderChart = () => {
  renderEcharts({
    color: [
      '#1677ff',
      '#13c2c2',
      '#52c41a',
      '#faad14',
      '#722ed1',
      '#eb2f96',
      '#2f54eb',
      '#fa8c16',
      '#8c8c8c',
    ],
    legend: {
      orient: 'vertical',
      right: 12,
      top: 'middle',
      textStyle: {
        color: labelColor.value,
        fontSize: 12,
      },
      type: 'scroll',
    },
    series: [
      {
        name: '命令调用分布',
        type: 'pie',
        center: ['38%', '50%'],
        radius: ['42%', '70%'],
        avoidLabelOverlap: true,
        itemStyle: {
          borderColor: isDark.value ? '#141414' : '#ffffff',
          borderRadius: 6,
          borderWidth: 2,
        },
        label: {
          formatter: '{b}: {d}%',
          fontSize: 12,
          color: labelColor.value,
        },
        data: normalizedData.value,
        emphasis: {
          itemStyle: {
            shadowBlur: 10,
            shadowOffsetX: 0,
            shadowColor: 'rgba(0, 0, 0, 0.25)',
          },
        },
      },
    ],
    tooltip: {
      trigger: 'item',
      formatter: '{a} <br/>{b}: {c} 次 ({d}%)',
    },
  });
};

onMounted(() => {
  renderChart();
});

watch(
  [isDark, normalizedData],
  () => {
    renderChart();
  },
  { deep: true },
);
</script>

<template>
  <EchartsUI ref="chartRef" height="340px" />
</template>
