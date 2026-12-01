<script lang="ts" setup>
/**
 * PaletteSelect - 调色板可视化选择器
 *
 * 为 ROE 等热图与科研图表工具提供撑满列宽、带名称预览与暗色适配的调色板选择器
 */
import { computed, ref } from 'vue';

import { Icon } from '@iconify/vue';

const props = withDefaults(
  defineProps<{
    modelValue?: string;
    options?: string[];
  }>(),
  {
    modelValue: 'pal2',
    options: () => ['pal1', 'pal2', 'pal3', 'pal4', 'pal5'],
  },
);

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void;
}>();

const paletteConfigs: Record<string, { colors: string[]; label: string }> = {
  pal1: {
    label: '橙色渐变',
    colors: ['#ffffff', '#fde6ce', '#fcc08b', '#f5904a', '#e6540d'],
  },
  pal2: {
    label: '红色渐变',
    colors: ['#ffffff', '#fee5d9', '#fcbba1', '#fc9272', '#de2d26'],
  },
  pal3: {
    label: '黄橙渐变',
    colors: ['#ffffff', '#fff7bc', '#fee391', '#fec44f', '#d95f0e'],
  },
  pal4: {
    label: '亮红渐变',
    colors: ['#ffffff', '#ffddd8', '#ffb3a3', '#ff7f7f', '#e41a1c'],
  },
  pal5: {
    label: '粉色渐变',
    colors: ['#ffffff', '#fde0dd', '#fa9fb5', '#f768a1', '#c51b8a'],
  },
  npg: {
    label: 'NPG 自然',
    colors: ['#E64B35', '#4DBBD5', '#00A087', '#3C5488', '#F39B7F'],
  },
  lancet: {
    label: 'Lancet 柳叶刀',
    colors: ['#00468B', '#ED0000', '#42B540', '#0099B4', '#925E9F'],
  },
  aaas: {
    label: 'AAAS 科学',
    colors: ['#3B4992', '#EE0000', '#008B45', '#631879', '#008280'],
  },
  nejm: {
    label: 'NEJM 医学',
    colors: ['#BC3C29', '#0072B5', '#E18727', '#20854E', '#7876B1'],
  },
  jama: {
    label: 'JAMA 医学',
    colors: ['#374E55', '#DF8F44', '#00A1D5', '#B24745', '#79AF97'],
  },
  jco: {
    label: 'JCO 肿瘤',
    colors: ['#0073C2', '#EFC000', '#868686', '#CD534C', '#7AA6DC'],
  },
  ucscgb: {
    label: 'UCSC 基因组',
    colors: ['#FF0000', '#FF9900', '#FFCC00', '#00FF00', '#6699FF'],
  },
  d3: {
    label: 'D3 配色',
    colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD'],
  },
};

const isGradientPalette = (key: string): boolean => key.startsWith('pal');

const normalizedOptions = computed(() => {
  const rawOptions = props.options as string | string[] | undefined;
  const options = Array.isArray(rawOptions)
    ? rawOptions
    : typeof rawOptions === 'string'
      ? rawOptions.split(',')
      : [];

  return options.map((key) => key.trim()).filter(Boolean);
});

const availablePalettes = computed(() =>
  normalizedOptions.value
    .filter((key) => paletteConfigs[key])
    .map((key) => ({
      value: key,
      isGradient: isGradientPalette(key),
      ...paletteConfigs[key]!,
    })),
);

const selectedPalette = computed(
  () =>
    availablePalettes.value.find((palette) => palette.value === props.modelValue) ??
    availablePalettes.value[0],
);

const open = ref(false);

const handleChange = (value: string) => {
  emit('update:modelValue', value);
  open.value = false;
};

const handleKeydown = (e: KeyboardEvent) => {
  if (e.key === 'Escape') {
    open.value = false;
  }
};

const getGradientStyle = (colors: string[]) => ({
  background: `linear-gradient(to right, ${colors.join(', ')})`,
});
</script>

<template>
  <div
    class="palette-select-wrapper"
    tabindex="0"
    @blur="open = false"
    @keydown="handleKeydown"
  >
    <button
      type="button"
      class="palette-trigger"
      :class="{ 'is-open': open }"
      :title="selectedPalette ? `${selectedPalette.label} (${selectedPalette.value})` : ''"
      @click="open = !open"
    >
      <span
        v-if="selectedPalette?.isGradient"
        class="selected-palette-preview"
        :style="getGradientStyle(selectedPalette.colors)"
      ></span>
      <span v-else class="selected-palette-preview palette-blocks">
        <span
          v-for="(color, index) in selectedPalette?.colors ?? []"
          :key="index"
          class="color-block"
          :style="{ backgroundColor: color }"
        ></span>
      </span>
      <span class="palette-label-text">
        {{ selectedPalette?.label || modelValue }}
      </span>
      <Icon
        icon="lucide:chevron-down"
        class="palette-arrow"
        :class="{ rotated: open }"
      />
    </button>

    <div v-if="open" class="palette-menu" role="listbox">
      <button
        v-for="palette in availablePalettes"
        :key="palette.value"
        type="button"
        role="option"
        :aria-selected="palette.value === modelValue"
        class="palette-option"
        :class="{ active: palette.value === modelValue }"
        :title="`${palette.label} (${palette.value})`"
        @mousedown.prevent="handleChange(palette.value)"
      >
        <span
          v-if="palette.isGradient"
          class="palette-preview"
          :style="getGradientStyle(palette.colors)"
        ></span>
        <span v-else class="palette-preview palette-blocks">
          <span
            v-for="(color, index) in palette.colors"
            :key="index"
            class="color-block"
            :style="{ backgroundColor: color }"
          ></span>
        </span>
        <span class="palette-option-meta">
          <span class="palette-option-name">{{ palette.label }}</span>
          <span class="palette-option-key">{{ palette.value }}</span>
        </span>
        <Icon
          v-if="palette.value === modelValue"
          icon="lucide:check"
          class="palette-check"
        />
      </button>
    </div>
  </div>
</template>

<style scoped>
.palette-select-wrapper {
  position: relative;
  width: 100%;
  outline: none;
}

.palette-trigger {
  display: flex;
  gap: 8px;
  align-items: center;
  width: 100%;
  height: 32px;
  padding: 0 10px;
  cursor: pointer;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control, 6px);
  transition:
    border-color 180ms ease,
    box-shadow 180ms ease;
}

.palette-trigger:hover,
.palette-trigger.is-open,
.palette-select-wrapper:focus-visible .palette-trigger {
  border-color: hsl(var(--primary));
  box-shadow: 0 0 0 2px hsl(var(--primary) / 14%);
}

.selected-palette-preview {
  display: flex;
  flex: 1;
  min-width: 56px;
  height: 16px;
  overflow: hidden;
  border: 1px solid rgb(0 0 0 / 12%);
  border-radius: 4px;
}

.palette-label-text {
  flex: none;
  max-width: 96px;
  overflow: hidden;
  font-size: 12px;
  font-weight: 500;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.palette-arrow {
  flex: none;
  font-size: 14px;
  color: var(--workbench-text-muted);
  transition: transform 180ms ease;
}

.palette-arrow.rotated {
  transform: rotate(180deg);
}

.palette-menu {
  position: absolute;
  z-index: 30;
  top: calc(100% + 4px);
  left: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  min-width: 220px;
  max-height: 260px;
  padding: 6px;
  overflow-y: auto;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: 8px;
  box-shadow: 0 10px 24px rgb(0 0 0 / 12%);
}

.palette-option {
  display: flex;
  gap: 8px;
  align-items: center;
  width: 100%;
  padding: 6px 8px;
  text-align: left;
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 6px;
  transition:
    background-color 140ms ease,
    border-color 140ms ease;
}

.palette-option:hover {
  background-color: var(--workbench-surface-subtle);
}

.palette-option.active {
  background-color: var(--workbench-primary-soft);
  border-color: var(--workbench-primary-border);
}

.palette-preview {
  display: flex;
  flex: 1;
  min-width: 72px;
  height: 16px;
  overflow: hidden;
  border: 1px solid rgb(0 0 0 / 12%);
  border-radius: 4px;
}

.palette-option-meta {
  display: flex;
  flex: none;
  gap: 4px;
  align-items: baseline;
}

.palette-option-name {
  font-size: 12px;
  font-weight: 500;
  color: var(--workbench-text);
}

.palette-option-key {
  font-family: var(--font-mono, monospace);
  font-size: 11px;
  color: var(--workbench-text-muted);
}

.palette-check {
  flex: none;
  font-size: 14px;
  color: hsl(var(--primary));
}

.palette-blocks {
  display: flex;
  gap: 1px;
}

.color-block {
  flex: 1;
  height: 100%;
}
</style>
