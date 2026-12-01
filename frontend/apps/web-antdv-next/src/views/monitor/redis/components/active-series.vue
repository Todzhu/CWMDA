<script lang="ts" setup>
import type { PropType } from 'vue';

import type { EchartsUIType } from '@vben/plugins/echarts';

import { computed, onMounted, ref, watch } from 'vue';

import { EchartsUI, useEcharts } from '@vben/plugins/echarts';
import { usePreferences } from '@vben/preferences';

const props = defineProps({
  maxMemoryMb: {
    type: Number,
    default: 0,
  },
  memory: {
    type: Array as PropType<Record<string, any>[]>,
    default: () => [] as Record<string, any>[],
  },
  rssMemoryMb: {
    type: Number,
    default: 0,
  },
});

const { isDark } = usePreferences();
const chartRef = ref<EchartsUIType>();
const { renderEcharts } = useEcharts(chartRef);
const mutedTextColor = computed(() =>
  isDark.value ? 'rgba(255, 255, 255, 0.72)' : '#6b7280',
);

const currentVal = computed(() => {
  const first = props.memory?.[0];
  return Number(first?.value) || 0;
});

const gaugeMax = computed(() => {
  if (props.maxMemoryMb > 0) {
    return Math.ceil(props.maxMemoryMb);
  }
  const peak = Math.max(currentVal.value, props.rssMemoryMb, 1);
  if (peak <= 16) return 32;
  if (peak <= 32) return 64;
  if (peak <= 64) return 128;
  if (peak <= 128) return 256;
  if (peak <= 256) return 512;
  if (peak <= 512) return 1024;
  return Math.ceil((peak * 1.5) / 256) * 256;
});

const renderChart = () => {
  renderEcharts({
    series: [
      {
        name: '内存占用',
        type: 'gauge',
        min: 0,
        max: gaugeMax.value,
        splitNumber: 4,
        radius: '88%',
        center: ['50%', '55%'],
        data: props.memory,
        progress: {
          show: true,
          width: 20,
        },
        axisLine: {
          lineStyle: {
            width: 20,
            color: [
              [0.5, '#10b981'],
              [0.8, '#3b82f6'],
              [1, '#ef4444'],
            ],
          },
        },
        axisTick: {
          distance: -26,
          length: 5,
          lineStyle: {
            color: '#9ca3af',
            width: 1,
          },
        },
        splitLine: {
          distance: -30,
          length: 10,
          lineStyle: {
            color: '#6b7280',
            width: 2,
          },
        },
        axisLabel: {
          color: mutedTextColor.value,
          distance: 28,
          fontSize: 11,
          formatter: '{value}M',
        },
        pointer: {
          length: '60%',
          width: 5,
          itemStyle: {
            color: 'auto',
          },
        },
        title: {
          offsetCenter: [0, '72%'],
          fontSize: 13,
          color: mutedTextColor.value,
        },
        detail: {
          valueAnimation: true,
          offsetCenter: [0, '42%'],
          fontSize: 22,
          fontWeight: 700,
          formatter: '{value} MB',
          color: 'inherit',
        },
      },
    ],
    tooltip: {
      formatter: '{a} <br/>{b} : {c} MB',
    },
  });
};

onMounted(() => {
  renderChart();
});

watch(
  [isDark, () => props.memory, () => props.maxMemoryMb, () => props.rssMemoryMb],
  () => {
    renderChart();
  },
  { deep: true },
);
</script>

<template>
  <EchartsUI ref="chartRef" height="300px" />
</template>
