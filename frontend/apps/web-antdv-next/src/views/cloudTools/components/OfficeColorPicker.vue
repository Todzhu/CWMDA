<script lang="ts" setup>
/**
 * OfficeColorPicker - 科研配色选择器
 *
 * 触发器展示棋盘格底纹色块 + 等宽 Hex 色值（浅色/白色同样清晰可辨），
 * 弹层支持主题色板、标准色板、直接输入 Hex 色值与系统取色器。
 */
import { computed, ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import { Button, Input, Popover } from 'antdv-next';

const props = defineProps<{
  defaultColor?: string;
  modelValue?: string;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void;
  (e: 'change', value: string): void;
}>();

const visible = ref(false);
const nativeInput = ref<HTMLInputElement>();

const themeColors = [
  [
    '#000000',
    '#FFFFFF',
    '#44546A',
    '#4472C4',
    '#ED7D31',
    '#A5A5A5',
    '#FFC000',
    '#5B9BD5',
    '#70AD47',
  ],
  [
    '#F2F2F2',
    '#7F7F7F',
    '#D6DCE4',
    '#D9E1F2',
    '#FCE4D6',
    '#EDEDED',
    '#FFF2CC',
    '#DDEBF7',
    '#E2EFDA',
  ],
  [
    '#D9D9D9',
    '#595959',
    '#ACB9CA',
    '#B4C6E7',
    '#F8CBAD',
    '#DBDBDB',
    '#FFE699',
    '#BDD7EE',
    '#C6E0B4',
  ],
  [
    '#BFBFBF',
    '#3F3F3F',
    '#8497B0',
    '#8EA9DB',
    '#F4B084',
    '#C9C9C9',
    '#FFD966',
    '#9BC2E6',
    '#A9D08E',
  ],
  [
    '#A6A6A6',
    '#262626',
    '#333F50',
    '#305496',
    '#C65911',
    '#7B7B7B',
    '#BF9000',
    '#2F75B5',
    '#548235',
  ],
  [
    '#7F7F7F',
    '#0C0C0C',
    '#222B35',
    '#203764',
    '#833C0C',
    '#525252',
    '#806000',
    '#1F4E78',
    '#375623',
  ],
];

const standardColors = [
  '#C00000',
  '#FF0000',
  '#FFC000',
  '#FFFF00',
  '#92D050',
  '#00B050',
  '#00B0F0',
  '#0070C0',
  '#002060',
  '#7030A0',
];

const currentColor = computed(() =>
  String(props.modelValue || props.defaultColor || '#000000').toUpperCase(),
);

const hexDraft = ref(currentColor.value);
watch(currentColor, (val) => {
  hexDraft.value = val;
});

const handleSelect = (color: string, closePopover = true) => {
  const normalized = color.trim().toUpperCase();
  emit('update:modelValue', normalized);
  emit('change', normalized);
  if (closePopover) {
    visible.value = false;
  }
};

const handleDefault = () => {
  if (props.defaultColor) {
    handleSelect(props.defaultColor);
  }
};

const applyHexDraft = () => {
  const raw = hexDraft.value.trim();
  const withHash = raw.startsWith('#') ? raw : `#${raw}`;
  if (/^#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$/.test(withHash)) {
    handleSelect(withHash, false);
  } else {
    hexDraft.value = currentColor.value;
  }
};
</script>

<template>
  <Popover
    v-model:open="visible"
    trigger="click"
    placement="bottomLeft"
    overlay-class-name="office-color-picker-popover"
  >
    <template #content>
      <div class="color-panel">
        <div class="top-actions">
          <div class="current-color-preview-box">
            <div
              class="current-color-preview"
              :style="{ backgroundColor: currentColor }"
            ></div>
          </div>
          <Input
            v-model:value="hexDraft"
            size="small"
            class="hex-input"
            placeholder="#000000"
            :maxlength="7"
            @press-enter="applyHexDraft"
            @blur="applyHexDraft"
          />
          <Button
            v-if="defaultColor"
            size="small"
            @click="handleDefault"
          >
            默认
          </Button>
        </div>

        <div class="section-title">主题颜色</div>
        <div class="color-grid">
          <div
            v-for="(_col, colIndex) in themeColors[0]"
            :key="colIndex"
            class="color-column"
          >
            <button
              v-for="(rowColor, rowIndex) in themeColors.map(
                (row) => row[colIndex]!,
              )"
              :key="rowIndex"
              type="button"
              class="color-cell"
              :class="{ selected: rowColor.toUpperCase() === currentColor }"
              :style="{ backgroundColor: rowColor }"
              :title="rowColor"
              @click="handleSelect(rowColor)"
            ></button>
          </div>
        </div>

        <div class="section-title mt-2">标准颜色</div>
        <div class="standard-grid">
          <button
            v-for="color in standardColors"
            :key="color"
            type="button"
            class="color-cell"
            :class="{ selected: color.toUpperCase() === currentColor }"
            :style="{ backgroundColor: color }"
            :title="color"
            @click="handleSelect(color)"
          ></button>
        </div>

        <button
          type="button"
          class="more-colors"
          @click="nativeInput?.click()"
        >
          <Icon icon="lucide:pipette" />
          <span>自定义取色...</span>
          <input
            ref="nativeInput"
            type="color"
            class="hidden-input"
            :value="currentColor"
            @input="(e) => handleSelect((e.target as HTMLInputElement).value, false)"
          />
        </button>
      </div>
    </template>

    <button
      type="button"
      class="color-trigger"
      :class="{ 'is-open': visible }"
      :title="`选择颜色（当前 ${currentColor}）`"
    >
      <span class="color-swatch-frame">
        <span
          class="color-swatch-fill"
          :style="{ backgroundColor: currentColor }"
        ></span>
      </span>
      <span class="color-hex-text">{{ currentColor }}</span>
      <Icon icon="lucide:chevron-down" class="color-trigger-arrow" />
    </button>
  </Popover>
</template>

<style scoped>
.color-panel {
  width: 248px;
  padding: 2px;
}

.top-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  padding-bottom: 10px;
  margin-bottom: 10px;
  border-bottom: 1px solid var(--workbench-border);
}

.current-color-preview-box {
  flex: none;
  width: 28px;
  height: 28px;
  padding: 2px;
  background-image:
    linear-gradient(45deg, rgb(0 0 0 / 8%) 25%, transparent 25%),
    linear-gradient(-45deg, rgb(0 0 0 / 8%) 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, rgb(0 0 0 / 8%) 75%),
    linear-gradient(-45deg, transparent 75%, rgb(0 0 0 / 8%) 75%);
  background-position: 0 0, 0 4px, 4px -4px, -4px 0;
  background-size: 8px 8px;
  border: 1px solid var(--workbench-border);
  border-radius: 5px;
}

.current-color-preview {
  width: 100%;
  height: 100%;
  border: 1px solid rgb(0 0 0 / 12%);
  border-radius: 3px;
}

.hex-input {
  flex: 1;
  font-family: var(--font-mono, monospace);
  font-variant-numeric: tabular-nums;
}

.section-title {
  margin-bottom: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--workbench-text-muted);
}

.color-grid {
  display: flex;
  gap: 3px;
  justify-content: space-between;
}

.color-column {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.standard-grid {
  display: flex;
  gap: 3px;
  justify-content: space-between;
  margin-bottom: 8px;
}

.color-cell {
  width: 20px;
  height: 20px;
  padding: 0;
  cursor: pointer;
  border: 1px solid rgb(0 0 0 / 14%);
  border-radius: 3px;
  transition: transform 120ms ease, box-shadow 120ms ease;
}

.color-cell:hover {
  z-index: 1;
  box-shadow: 0 0 0 2px hsl(var(--primary));
  transform: scale(1.15);
}

.color-cell.selected {
  box-shadow: 0 0 0 2px hsl(var(--primary));
}

.mt-2 {
  margin-top: 10px;
}

.more-colors {
  display: flex;
  gap: 6px;
  align-items: center;
  width: 100%;
  padding: 8px 4px 2px;
  margin-top: 8px;
  font-size: 12px;
  font-weight: 500;
  color: hsl(var(--primary));
  cursor: pointer;
  background: transparent;
  border: 0;
  border-top: 1px solid var(--workbench-border);
}

.more-colors:hover {
  opacity: 0.85;
}

.hidden-input {
  position: absolute;
  width: 0;
  height: 0;
  opacity: 0;
}

.color-trigger {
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

.color-trigger:hover,
.color-trigger.is-open {
  border-color: hsl(var(--primary));
  box-shadow: 0 0 0 2px hsl(var(--primary) / 14%);
}

.color-swatch-frame {
  display: inline-flex;
  flex: none;
  width: 18px;
  height: 18px;
  padding: 1px;
  background-image:
    linear-gradient(45deg, rgb(0 0 0 / 10%) 25%, transparent 25%),
    linear-gradient(-45deg, rgb(0 0 0 / 10%) 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, rgb(0 0 0 / 10%) 75%),
    linear-gradient(-45deg, transparent 75%, rgb(0 0 0 / 10%) 75%);
  background-position: 0 0, 0 3px, 3px -3px, -3px 0;
  background-size: 6px 6px;
  border: 1px solid rgb(0 0 0 / 18%);
  border-radius: 4px;
}

.color-swatch-fill {
  width: 100%;
  height: 100%;
  border-radius: 2px;
}

.color-hex-text {
  flex: 1;
  overflow: hidden;
  font-family: var(--font-mono, monospace);
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text);
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.color-trigger-arrow {
  flex: none;
  font-size: 14px;
  color: var(--workbench-text-muted);
}
</style>
