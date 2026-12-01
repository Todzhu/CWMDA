<script lang="ts" setup>
/**
 * ResultChart - 单个 ECharts 结果图
 *
 * useEcharts 必须在 setup 中同步调用，才能在组件卸载时释放图表实例和监听器。
 */
import type { EchartsUIType } from '@vben/plugins/echarts';

import { nextTick, onMounted, ref, watch } from 'vue';

import { EchartsUI, useEcharts } from '@vben/plugins/echarts';

const props = defineProps<{
  option?: null | Record<string, any>;
}>();

const chartRef = ref<EchartsUIType>();
const { renderEcharts } = useEcharts(chartRef);

const render = async () => {
  if (!props.option) return;
  await nextTick();
  if (!chartRef.value) return;
  renderEcharts(props.option as any);
};

watch(
  () => props.option,
  () => {
    void render();
  },
);

onMounted(() => {
  void render();
});
</script>

<template>
  <EchartsUI ref="chartRef" />
</template>
