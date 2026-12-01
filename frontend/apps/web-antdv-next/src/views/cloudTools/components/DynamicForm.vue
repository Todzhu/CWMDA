<script lang="ts" setup>
/**
 * DynamicForm - 根据 JSON Schema 动态生成生信工具参数表单
 *
 * 特性：
 * - 分组布局（支持大表单分级折叠 + 折叠摘要 + 单组重置）
 * - 偏离默认值圆点标记与修改项计数
 * - 吸底操作栏（次级工具按钮 + 清晰主 CTA）
 * - 全语义主题令牌适配（无硬编码蓝/浅色，暗色模式一致）
 */
import { computed, ref, watch } from 'vue';

// @ts-ignore
import { Icon } from '@iconify/vue';
import {
  Button,
  Input,
  InputNumber,
  Select,
  Slider,
  Switch,
  Tooltip,
} from 'antdv-next';

import {
  isParameterDisabled,
  isParameterRequired,
  updateParameterWithDependents,
} from '../metadata-params';
import OfficeColorPicker from './OfficeColorPicker.vue';
import PaletteSelect from './PaletteSelect.vue';

interface SchemaProperty {
  type?: string;
  title?: string;
  description?: string;
  default?: unknown;
  widget?: string;
  enum?: string[];
  disabledEnum?: string[];
  minimum?: number;
  maximum?: number;
  step?: number;
  group?: string;
  deprecated?: boolean;
  required?: boolean;
  required_when?: string;
  depends_on?: string;
  fileKey?: string;
  key?: string;
  typeWidget?: string[];
}

interface SchemaPropertyWithKey extends SchemaProperty {
  key: string;
}

interface ParamSchema {
  type: 'object';
  param_items?: SchemaPropertyWithKey[];
  properties?: Record<string, SchemaProperty> | SchemaPropertyWithKey[];
  required?: string[];
  order?: string[];
}

const props = withDefaults(
  defineProps<{
    collapsible?: boolean;
    modelValue: Record<string, unknown>;
    schema: null | ParamSchema;
    showActions?: boolean;
    stickyFooter?: boolean;
    submitDisabled?: boolean;
    submitLoading?: boolean;
    submitText?: string;
  }>(),
  {
    collapsible: false,
    showActions: true,
    stickyFooter: false,
    submitDisabled: false,
    submitLoading: false,
    submitText: '开始分析',
  },
);

const emit = defineEmits<{
  (e: 'update:modelValue', value: Record<string, unknown>): void;
  (e: 'reset'): void;
  (e: 'import'): void;
  (e: 'export'): void;
  (e: 'submit'): void;
}>();

const expandedGroups = ref<Record<string, boolean>>({});

const normalizeProperty = (key: string, rawProp: SchemaProperty) => {
  const prop = { ...rawProp };
  if (Array.isArray(prop.typeWidget)) {
    prop.type = prop.type ?? prop.typeWidget[0];
    prop.widget = prop.widget ?? prop.typeWidget[1];
  }
  const rawEnum = prop.enum as unknown;
  if (rawEnum === '') {
    delete prop.enum;
  } else if (typeof rawEnum === 'string') {
    prop.enum = rawEnum
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean);
  }
  delete prop.typeWidget;
  return {
    key,
    ...prop,
  };
};

const normalizedProperties = computed<Record<string, SchemaProperty>>(() => {
  const rawProperties = props.schema?.properties;
  let rawItems: null | SchemaPropertyWithKey[] = null;
  if (Array.isArray(rawProperties)) rawItems = rawProperties;
  else if (Array.isArray(props.schema?.param_items)) {
    rawItems = props.schema.param_items;
  }

  if (rawItems) {
    const result: Record<string, SchemaProperty> = {};
    for (const item of rawItems) {
      if (!item.key) continue;
      const { key, ...prop } = item;
      result[key] = prop;
    }
    return result;
  }

  if (rawProperties && !Array.isArray(rawProperties)) {
    return rawProperties;
  }

  return {};
});

// 解析 schema 属性列表（按 order 数组排序）
const properties = computed(() => {
  const schemaProperties = normalizedProperties.value;
  const allKeys = Object.keys(schemaProperties).filter(
    (key) => !schemaProperties[key]?.deprecated,
  );
  if (allKeys.length === 0) return [];
  const orderedKeys = props.schema?.order
    ? [
        ...props.schema.order.filter((k) => allKeys.includes(k)),
        ...allKeys.filter((k) => !props.schema!.order!.includes(k)),
      ]
    : allKeys;
  return orderedKeys.map((key) =>
    normalizeProperty(key, schemaProperties[key]!),
  );
});

// 按分组整理属性
const groupedProperties = computed(() => {
  const groupOrder: string[] = [];
  const groups: Record<string, SchemaPropertyWithKey[]> = {};

  for (const prop of properties.value) {
    let groupName = prop.group;

    if (!groupName) {
      const lowerKey = prop.key.toLowerCase();
      groupName =
        lowerKey.includes('color') ||
        lowerKey.includes('颜色') ||
        lowerKey.includes('title') ||
        lowerKey.includes('标题') ||
        lowerKey.includes('size') ||
        lowerKey.includes('大小') ||
        lowerKey.includes('width') ||
        lowerKey.includes('height')
          ? '通用参数'
          : '特殊参数';
    }

    if (!groups[groupName]) {
      groups[groupName] = [];
      groupOrder.push(groupName);
    }
    groups[groupName]!.push(prop);
  }

  return groupOrder.map(
    (name) => [name, groups[name]!] as [string, SchemaPropertyWithKey[]],
  );
});

const isRequired = (prop: SchemaPropertyWithKey) =>
  isParameterRequired(
    prop.key,
    prop,
    props.modelValue,
    props.schema?.required ?? [],
  );

const isDisabled = (prop: SchemaPropertyWithKey) =>
  isParameterDisabled(prop, props.modelValue);

const isFieldModified = (prop: SchemaPropertyWithKey): boolean => {
  if (prop.default === undefined) return false;
  const current = props.modelValue[prop.key];
  if (current === undefined) return false;
  if (prop.type === 'boolean') {
    return Boolean(current) !== Boolean(prop.default);
  }
  if (prop.type === 'integer' || prop.type === 'number') {
    const curNum = Number(current);
    const defNum = Number(prop.default);
    if (Number.isFinite(curNum) && Number.isFinite(defNum)) {
      return Math.abs(curNum - defNum) > 1e-9;
    }
  }
  if (typeof current === 'string' && typeof prop.default === 'string') {
    if (getWidgetType(prop) === 'color') {
      return current.trim().toUpperCase() !== prop.default.trim().toUpperCase();
    }
    return current !== prop.default;
  }
  return JSON.stringify(current) !== JSON.stringify(prop.default);
};

const totalModifiedCount = computed(() =>
  properties.value.filter((prop) => isFieldModified(prop)).length,
);

const getGroupRequiredCount = (items: SchemaPropertyWithKey[]) =>
  items.filter((item) => isRequired(item)).length;

const getGroupModifiedCount = (items: SchemaPropertyWithKey[]) =>
  items.filter((item) => isFieldModified(item)).length;

const canCollapseGroups = computed(
  () => props.collapsible && groupedProperties.value.length >= 3,
);

const PRIMARY_GROUP_PATTERN = /核心|基础|必选|主要|特殊|数据/i;

const isPrimaryGroup = (
  groupName: string,
  items: SchemaPropertyWithKey[],
  index: number,
) =>
  index < 2 ||
  PRIMARY_GROUP_PATTERN.test(groupName) ||
  getGroupRequiredCount(items) > 0;

// 初始化折叠状态（仅在分组结构变化时重置）
watch(
  () => groupedProperties.value.map(([name]) => name).join('|'),
  () => {
    const nextState: Record<string, boolean> = {};
    groupedProperties.value.forEach(([groupName, items], idx) => {
      if (!canCollapseGroups.value) {
        nextState[groupName] = true;
      } else {
        nextState[groupName] = isPrimaryGroup(groupName, items, idx);
      }
    });
    expandedGroups.value = nextState;
  },
  { immediate: true },
);

const isGroupExpanded = (groupName: string): boolean => {
  if (!canCollapseGroups.value) return true;
  return expandedGroups.value[groupName] !== false;
};

const toggleGroup = (groupName: string) => {
  if (!canCollapseGroups.value) return;
  expandedGroups.value = {
    ...expandedGroups.value,
    [groupName]: !isGroupExpanded(groupName),
  };
};

const getGroupSummaryPreview = (items: SchemaPropertyWithKey[]): string => {
  const parts: string[] = [];
  for (const item of items) {
    const val = props.modelValue[item.key] ?? item.default;
    if (val === undefined || val === null || val === '') continue;
    const formatted =
      typeof val === 'boolean' ? (val ? '开' : '关') : String(val);
    parts.push(`${item.title || item.key}: ${formatted}`);
    if (parts.length >= 2) break;
  }
  return parts.length > 0 ? parts.join(' · ') : `共 ${items.length} 项`;
};

const resetGroup = (items: SchemaPropertyWithKey[]) => {
  let nextValues = { ...props.modelValue };
  for (const prop of items) {
    if (prop.default !== undefined && isFieldModified(prop)) {
      nextValues = updateParameterWithDependents(
        prop.key,
        prop.default,
        nextValues,
        normalizedProperties.value,
      );
    }
  }
  emit('update:modelValue', nextValues);
};

// 初始化默认值
watch(
  () => props.schema,
  (schema) => {
    if (!schema) return;
    const defaults: Record<string, unknown> = {};
    for (const [key, prop] of Object.entries(normalizedProperties.value)) {
      if (prop.default !== undefined && props.modelValue[key] === undefined) {
        defaults[key] = prop.default;
      }
    }
    if (Object.keys(defaults).length > 0) {
      emit('update:modelValue', { ...props.modelValue, ...defaults });
    }
  },
  { immediate: true },
);

// 更新单个字段
const updateField = (key: string, value: unknown) => {
  emit(
    'update:modelValue',
    updateParameterWithDependents(
      key,
      value,
      props.modelValue,
      normalizedProperties.value,
    ),
  );
};

const getPlaceholder = (prop: SchemaPropertyWithKey) => {
  if (isDisabled(prop)) {
    const dependency = properties.value.find(
      (item) => item.key === prop.depends_on,
    );
    return `请先选择${dependency?.title || '依赖参数'}`;
  }
  if (prop.widget === 'metadata_value_select') {
    return '请选择或输入细胞类型（可多选）';
  }
  return prop.description || `请输入${prop.title || prop.key}`;
};

const getEnumOptions = (prop: SchemaPropertyWithKey): string[] => {
  return Array.isArray(prop.enum) ? prop.enum : [];
};

const getSelectOptions = (prop: SchemaPropertyWithKey) => {
  const disabledValues = new Set(prop.disabledEnum || []);
  return getEnumOptions(prop).map((value) => ({
    disabled: disabledValues.has(value),
    label: value,
    value,
  }));
};

const getNumberValue = (prop: SchemaPropertyWithKey) => {
  const value = props.modelValue[prop.key];
  if (typeof value === 'number') return value;
  if (typeof value === 'string' && value !== '') {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return typeof prop.default === 'number' ? prop.default : 0;
};

const normalizeIntegerValue = (prop: SchemaPropertyWithKey, value: number) => {
  const min = prop.minimum;
  const max = prop.maximum;
  let nextValue = Math.round(value);
  if (typeof min === 'number') nextValue = Math.max(min, nextValue);
  if (typeof max === 'number') nextValue = Math.min(max, nextValue);
  return nextValue;
};

const updateIntegerField = (
  prop: SchemaPropertyWithKey,
  value: null | number,
) => {
  const fallback = getNumberValue(prop);
  updateField(prop.key, normalizeIntegerValue(prop, value ?? fallback));
};

const stepIntegerField = (prop: SchemaPropertyWithKey, direction: -1 | 1) => {
  const step = Number.isFinite(prop.step) ? Number(prop.step) : 1;
  const current = getNumberValue(prop);
  updateIntegerField(prop, current + direction * Math.max(1, Math.round(step)));
};

const getNumberPrecision = (prop: SchemaPropertyWithKey) => {
  const step = prop.step ?? 0.01;
  const stepText = String(step);
  if (!stepText.includes('.')) return 0;
  return stepText.split('.')[1]?.length ?? 0;
};

const normalizeNumberValue = (prop: SchemaPropertyWithKey, value: number) => {
  const min = prop.minimum;
  const max = prop.maximum;
  const precision = getNumberPrecision(prop);
  let nextValue = Number(value.toFixed(precision));
  if (typeof min === 'number') nextValue = Math.max(min, nextValue);
  if (typeof max === 'number') nextValue = Math.min(max, nextValue);
  return Number(nextValue.toFixed(precision));
};

const updateNumberField = (
  prop: SchemaPropertyWithKey,
  value: null | number,
) => {
  const fallback = getNumberValue(prop);
  updateField(prop.key, normalizeNumberValue(prop, value ?? fallback));
};

const stepNumberField = (prop: SchemaPropertyWithKey, direction: -1 | 1) => {
  const step = typeof prop.step === 'number' ? prop.step : 0.01;
  const current = getNumberValue(prop);
  updateNumberField(prop, current + direction * step);
};

// 确定渲染的组件类型
const getWidgetType = (prop: SchemaPropertyWithKey): string => {
  if (
    prop.widget === 'metadata_column_select' ||
    prop.widget === 'column_select'
  ) {
    return prop.enum && prop.enum.length > 0 ? 'select' : 'text';
  }
  if (prop.widget === 'metadata_value_select') {
    return isDisabled(prop) ? 'text' : 'multi-select';
  }

  if (prop.widget) return prop.widget;
  if (prop.enum) return 'select';
  if (prop.type === 'boolean') return 'switch';
  if (prop.type === 'integer' || prop.type === 'number') return 'slider';

  const lowerKey = prop.key.toLowerCase();
  if (lowerKey.includes('color') || lowerKey.includes('颜色')) return 'color';

  return 'text';
};

/**
 * 智能推导滑块步长：避免未指定 step 的字号/角度/宽高默认退回 0.01 导致出现 45.00
 */
const getSliderStep = (prop: SchemaPropertyWithKey): number => {
  if (typeof prop.step === 'number' && Number.isFinite(prop.step) && prop.step > 0) {
    return prop.step;
  }
  if (prop.type === 'integer') return 1;

  const span = (prop.maximum ?? 100) - (prop.minimum ?? 0);
  const defaultNum = typeof prop.default === 'number' ? prop.default : undefined;
  const defaultIsInt = defaultNum !== undefined && Number.isInteger(defaultNum);

  if (span >= 20 && (defaultIsInt || defaultNum === undefined)) {
    return 1;
  }
  if (span >= 4) {
    if (defaultNum === undefined || Math.abs((defaultNum * 2) - Math.round(defaultNum * 2)) < 1e-6) {
      return 0.5;
    }
    return 0.1;
  }
  return 0.01;
};

const getSliderPrecision = (prop: SchemaPropertyWithKey): number | undefined => {
  if (prop.type === 'integer') return 0;
  return undefined;
};

const getTextInputValue = (prop: SchemaPropertyWithKey) => {
  const value = props.modelValue[prop.key];
  if (value !== undefined && value !== null) {
    return String(value);
  }
  if (prop.default !== undefined && prop.default !== null) {
    return String(prop.default);
  }
  return '';
};

const handleReset = () => emit('reset');
const handleImport = () => emit('import');
const handleExport = () => emit('export');
const handleSubmit = () => emit('submit');
</script>

<template>
  <div class="dynamic-form" :class="{ 'is-sticky-layout': stickyFooter }">
    <div class="param-scroll-body">
      <!-- 参数分组 -->
      <div v-if="schema && groupedProperties.length > 0" class="param-groups">
        <section
          v-for="[groupName, items] in groupedProperties"
          :key="groupName"
          class="param-group"
          :class="{
            'is-collapsible': canCollapseGroups,
            'is-collapsed': !isGroupExpanded(groupName),
          }"
        >
          <div
            class="param-group-header"
            :role="canCollapseGroups ? 'button' : undefined"
            :tabindex="canCollapseGroups ? 0 : undefined"
            @click="toggleGroup(groupName)"
            @keydown.enter.prevent="toggleGroup(groupName)"
            @keydown.space.prevent="toggleGroup(groupName)"
          >
            <div class="param-group-heading">
              <Icon
                v-if="canCollapseGroups"
                icon="lucide:chevron-right"
                class="group-chevron"
                :class="{ expanded: isGroupExpanded(groupName) }"
              />
              <h4 class="param-group-title">{{ groupName }}</h4>
              <span
                v-if="getGroupRequiredCount(items) > 0"
                class="group-badge is-required"
              >
                必填 {{ getGroupRequiredCount(items) }}
              </span>
              <span
                v-if="getGroupModifiedCount(items) > 0"
                class="group-badge is-modified"
              >
                已改 {{ getGroupModifiedCount(items) }}
              </span>
            </div>
            <div class="param-group-meta">
              <span
                v-if="!isGroupExpanded(groupName)"
                class="group-collapsed-summary"
              >
                {{ getGroupSummaryPreview(items) }}
              </span>
              <button
                v-if="getGroupModifiedCount(items) > 0"
                type="button"
                class="group-reset-btn"
                title="恢复该分组全部参数为默认值"
                @click.stop="resetGroup(items)"
              >
                <Icon icon="lucide:rotate-ccw" />
                <span>重置本组</span>
              </button>
            </div>
          </div>

          <div v-show="isGroupExpanded(groupName)" class="param-grid">
            <div
              v-for="prop in items"
              :key="prop.key"
              class="param-item"
              :class="{
                'is-switch': getWidgetType(prop) === 'switch',
                'is-modified': isFieldModified(prop),
              }"
            >
              <!-- 标签 -->
              <div class="param-label">
                <span class="label-text">{{ prop.title || prop.key }}</span>
                <span v-if="isRequired(prop)" class="required-mark">*</span>
                <Tooltip
                  v-if="isFieldModified(prop)"
                  :title="`已修改（默认：${String(prop.default)}）`"
                  placement="top"
                >
                  <span class="modified-dot" aria-label="已修改"></span>
                </Tooltip>
                <Tooltip
                  v-if="prop.description"
                  placement="topLeft"
                  :overlay-style="{ maxWidth: '320px' }"
                >
                  <template #title>
                    <div class="tooltip-content">
                      <div class="tooltip-title">
                        {{ prop.title || prop.key }}
                      </div>
                      <div class="tooltip-desc">{{ prop.description }}</div>
                    </div>
                  </template>
                  <Icon icon="lucide:help-circle" class="help-icon" />
                </Tooltip>
              </div>

              <!-- 输入控件 -->
              <div class="param-control">
                <!-- 滑块+数字输入组合 -->
                <template v-if="getWidgetType(prop) === 'slider'">
                  <div class="slider-input-combo">
                    <Slider
                      :value="
                        (modelValue[prop.key] as number) ?? prop.default ?? 0
                      "
                      :min="prop.minimum ?? 0"
                      :max="prop.maximum ?? 100"
                      :step="getSliderStep(prop)"
                      class="slider"
                      @change="(val) => updateField(prop.key, val)"
                    />
                    <InputNumber
                      :value="
                        (modelValue[prop.key] as number) ?? prop.default ?? 0
                      "
                      :min="prop.minimum"
                      :max="prop.maximum"
                      :step="getSliderStep(prop)"
                      :precision="getSliderPrecision(prop)"
                      class="number-input"
                      @change="(val) => updateField(prop.key, val)"
                    />
                  </div>
                </template>

                <!-- 调色板选择器 -->
                <template v-else-if="getWidgetType(prop) === 'palette_select'">
                  <PaletteSelect
                    :model-value="
                      (modelValue[prop.key] as string) ?? prop.default ?? 'pal2'
                    "
                    :options="
                      getEnumOptions(prop).length > 0
                        ? getEnumOptions(prop)
                        : ['pal1', 'pal2', 'pal3', 'pal4', 'pal5']
                    "
                    @update:model-value="(val) => updateField(prop.key, val)"
                  />
                </template>

                <!-- 下拉选择 / 列名选择 -->
                <template
                  v-else-if="
                    getWidgetType(prop) === 'select' ||
                    getWidgetType(prop) === 'column_select'
                  "
                >
                  <Select
                    :value="(modelValue[prop.key] as string) ?? prop.default"
                    class="select-input"
                    style="width: 100%"
                    :options="getSelectOptions(prop)"
                    :disabled="isDisabled(prop)"
                    :placeholder="
                      getEnumOptions(prop).length > 0
                        ? '请选择'
                        : '请先加载数据文件'
                    "
                    @change="(val) => updateField(prop.key, val)"
                  />
                </template>

                <!-- 多选下拉（值以逗号分隔字符串存储，兼容 R 脚本） -->
                <template v-else-if="getWidgetType(prop) === 'multi-select'">
                  <Select
                    :value="
                      typeof modelValue[prop.key] === 'string' &&
                      modelValue[prop.key]
                        ? (modelValue[prop.key] as string).split(',')
                        : Array.isArray(modelValue[prop.key])
                          ? modelValue[prop.key]
                          : []
                    "
                    class="select-input"
                    style="width: 100%"
                    :mode="
                      prop.widget === 'metadata_value_select'
                        ? 'tags'
                        : 'multiple'
                    "
                    :options="getSelectOptions(prop)"
                    :disabled="isDisabled(prop)"
                    :token-separators="[',']"
                    show-search
                    :max-tag-count="3"
                    :placeholder="getPlaceholder(prop)"
                    @change="
                      (val) =>
                        updateField(
                          prop.key,
                          Array.isArray(val) ? val.join(',') : val,
                        )
                    "
                  />
                </template>

                <!-- 开关 -->
                <template v-else-if="getWidgetType(prop) === 'switch'">
                  <Switch
                    :checked="
                      (modelValue[prop.key] as boolean) ?? prop.default ?? false
                    "
                    size="small"
                    @change="(checked) => updateField(prop.key, checked)"
                  />
                </template>

                <!-- 整数步进输入 -->
                <template v-else-if="getWidgetType(prop) === 'integer-stepper'">
                  <div class="integer-stepper">
                    <Button
                      class="stepper-button"
                      size="small"
                      @click="stepIntegerField(prop, -1)"
                    >
                      <Icon icon="lucide:minus" />
                    </Button>
                    <InputNumber
                      :value="getNumberValue(prop)"
                      :min="prop.minimum"
                      :max="prop.maximum"
                      :step="prop.step ?? 1"
                      :precision="0"
                      class="stepper-input"
                      @change="
                        (val) => updateIntegerField(prop, val as number | null)
                      "
                    />
                    <Button
                      class="stepper-button"
                      size="small"
                      @click="stepIntegerField(prop, 1)"
                    >
                      <Icon icon="lucide:plus" />
                    </Button>
                  </div>
                </template>

                <!-- 小数步进输入 -->
                <template v-else-if="getWidgetType(prop) === 'number-stepper'">
                  <div class="integer-stepper">
                    <Button
                      class="stepper-button"
                      size="small"
                      @click="stepNumberField(prop, -1)"
                    >
                      <Icon icon="lucide:minus" />
                    </Button>
                    <InputNumber
                      :value="getNumberValue(prop)"
                      :min="prop.minimum"
                      :max="prop.maximum"
                      :step="prop.step ?? 0.01"
                      :precision="getNumberPrecision(prop)"
                      class="stepper-input"
                      @change="
                        (val) => updateNumberField(prop, val as number | null)
                      "
                    />
                    <Button
                      class="stepper-button"
                      size="small"
                      @click="stepNumberField(prop, 1)"
                    >
                      <Icon icon="lucide:plus" />
                    </Button>
                  </div>
                </template>

                <!-- 整数输入 -->
                <template v-else-if="getWidgetType(prop) === 'int'">
                  <InputNumber
                    :value="(modelValue[prop.key] as number) ?? prop.default"
                    :min="prop.minimum"
                    :max="prop.maximum"
                    :step="prop.step ?? 1"
                    :precision="0"
                    class="number-input-only"
                    @change="(val) => updateField(prop.key, val)"
                  />
                </template>

                <!-- 浮点数输入 -->
                <template v-else-if="getWidgetType(prop) === 'float'">
                  <InputNumber
                    :value="(modelValue[prop.key] as number) ?? prop.default"
                    :min="prop.minimum"
                    :max="prop.maximum"
                    :step="prop.step ?? 0.01"
                    class="number-input-only"
                    @change="(val) => updateField(prop.key, val)"
                  />
                </template>

                <!-- 数字输入 (通用) -->
                <template v-else-if="getWidgetType(prop) === 'number'">
                  <InputNumber
                    :value="(modelValue[prop.key] as number) ?? prop.default"
                    :min="prop.minimum"
                    :max="prop.maximum"
                    :step="prop.step ?? 0.01"
                    class="number-input-only"
                    @change="(val) => updateField(prop.key, val)"
                  />
                </template>

                <!-- 颜色选择器 -->
                <template v-else-if="getWidgetType(prop) === 'color'">
                  <div class="color-input-wrapper">
                    <OfficeColorPicker
                      :model-value="
                        (modelValue[prop.key] as string) ??
                        prop.default ??
                        '#000000'
                      "
                      :default-color="prop.default as string"
                      @update:model-value="(val) => updateField(prop.key, val)"
                    />
                  </div>
                </template>

                <!-- 文本输入 -->
                <template v-else>
                  <Input
                    :value="getTextInputValue(prop)"
                    :disabled="isDisabled(prop)"
                    :placeholder="getPlaceholder(prop)"
                    class="text-input"
                    @change="
                      (e: Event) =>
                        updateField(
                          prop.key,
                          (e.target as HTMLInputElement).value,
                        )
                    "
                  />
                </template>
              </div>
            </div>
          </div>
        </section>
      </div>

      <div v-else class="empty-schema">
        <p>此工具暂无可配置参数，可直接提交分析</p>
      </div>
    </div>

    <!-- 底部操作栏（支持吸底固定，突出单一主 CTA） -->
    <div
      v-if="showActions"
      class="form-actions"
      :class="{ 'is-sticky': stickyFooter }"
    >
      <div
        v-if="schema && groupedProperties.length > 0"
        class="form-actions-secondary"
      >
        <Tooltip title="恢复全部参数为默认值">
          <Button
            size="middle"
            class="secondary-action-btn"
            @click="handleReset"
          >
            <Icon icon="lucide:rotate-ccw" />
            <span>重置{{ totalModifiedCount > 0 ? ` (${totalModifiedCount})` : '' }}</span>
          </Button>
        </Tooltip>
        <Tooltip title="从本地 JSON 文件导入参数">
          <Button
            size="middle"
            class="secondary-action-btn"
            @click="handleImport"
          >
            <Icon icon="lucide:upload" />
            <span>导入</span>
          </Button>
        </Tooltip>
        <Tooltip title="导出当前参数配置为 JSON">
          <Button
            size="middle"
            class="secondary-action-btn"
            @click="handleExport"
          >
            <Icon icon="lucide:download" />
            <span>导出</span>
          </Button>
        </Tooltip>
      </div>

      <Button
        type="primary"
        class="submit-btn"
        :disabled="submitDisabled"
        :loading="submitLoading"
        @click="handleSubmit"
      >
        <Icon v-if="!submitLoading" icon="lucide:play" />
        <span>{{ submitText }}</span>
      </Button>
    </div>
  </div>
</template>

<style scoped>
.dynamic-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.dynamic-form.is-sticky-layout {
  gap: 0;
  height: 100%;
  min-height: 0;
}

.param-scroll-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.dynamic-form.is-sticky-layout .param-scroll-body {
  flex: 1;
  min-height: 0;
  padding: 16px 20px 20px;
  overflow-y: auto;
  scrollbar-color: hsl(var(--border)) transparent;
  scrollbar-width: thin;
}

/* 参数分组 */
.param-groups {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.param-group {
  padding-bottom: 14px;
  border-bottom: 1px solid var(--workbench-border);
}

.param-group:last-child {
  padding-bottom: 0;
  border-bottom: none;
}

.param-group.is-collapsible {
  padding: 12px 14px;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control, 8px);
}

.param-group.is-collapsible.is-collapsed {
  padding: 10px 14px;
  background-color: var(--workbench-surface-subtle);
}

.param-group-header {
  display: flex;
  gap: 8px;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.param-group.is-collapsible .param-group-header {
  cursor: pointer;
  user-select: none;
}

.param-group.is-collapsible.is-collapsed .param-group-header {
  margin-bottom: 0;
}

.param-group-heading {
  display: flex;
  gap: 6px;
  align-items: center;
  min-width: 0;
}

.group-chevron {
  flex: none;
  font-size: 14px;
  color: var(--workbench-text-muted);
  transition: transform 180ms ease;
}

.group-chevron.expanded {
  transform: rotate(90deg);
}

.param-group-title {
  margin: 0;
  font-size: 13.5px;
  font-weight: 600;
  color: var(--workbench-text);
}

.group-badge {
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 0 6px;
  font-size: 11px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  border-radius: 4px;
}

.group-badge.is-required {
  color: #dc2626;
  background-color: rgb(220 38 38 / 10%);
}

.group-badge.is-modified {
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
}

.param-group-meta {
  display: flex;
  gap: 8px;
  align-items: center;
  min-width: 0;
}

.group-collapsed-summary {
  max-width: 240px;
  overflow: hidden;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-reset-btn {
  display: inline-flex;
  flex: none;
  gap: 3px;
  align-items: center;
  padding: 2px 6px;
  font-size: 11.5px;
  color: var(--workbench-text-muted);
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: 4px;
  transition:
    color 150ms ease,
    background-color 150ms ease;
}

.group-reset-btn:hover {
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
}

/* 参数网格 */
.param-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 12px 20px;
  align-items: end;
}

.param-item {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}

/* 开关类字段：行内紧凑卡片，消除下方留白和视觉错位 */
.param-item.is-switch {
  flex-direction: row;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
  min-height: 36px;
  padding: 6px 10px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control, 6px);
}

.param-item.is-switch.is-modified {
  border-color: var(--workbench-primary-border);
}

.param-item.is-switch .param-label {
  margin-bottom: 0;
}

.param-item.is-switch .param-control {
  display: inline-flex;
  flex: none;
  align-items: center;
  width: auto;
}

/* 标签 */
.param-label {
  display: flex;
  gap: 4px;
  align-items: center;
  min-width: 0;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--workbench-text-muted);
}

.label-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.required-mark {
  font-weight: 700;
  color: #dc2626;
}

.modified-dot {
  display: inline-block;
  flex: none;
  width: 6px;
  height: 6px;
  background-color: hsl(var(--primary));
  border-radius: 50%;
}

.help-icon {
  flex: none;
  font-size: 13px;
  color: var(--workbench-text-muted);
  cursor: help;
  opacity: 0.72;
  transition:
    color 160ms ease,
    opacity 160ms ease;
}

.help-icon:hover {
  color: hsl(var(--primary));
  opacity: 1;
}

.tooltip-content {
  padding: 4px 0;
}

.tooltip-title {
  margin-bottom: 4px;
  font-size: 13px;
  font-weight: 600;
  color: #fff;
}

.tooltip-desc {
  font-size: 12px;
  line-height: 1.6;
  color: rgb(255 255 255 / 88%);
}

/* 输入控件 */
.param-control {
  width: 100%;
  min-width: 0;
}

.slider-input-combo {
  display: flex;
  flex: 1;
  gap: 10px;
  align-items: center;
}

.slider {
  flex: 1;
  margin: 6px 4px;
}

.number-input {
  width: 76px;
  font-variant-numeric: tabular-nums;
}

.select-input {
  flex: 1;
  width: 100%;
}

.number-input-only {
  flex: 1;
  width: 100%;
  font-variant-numeric: tabular-nums;
}

.integer-stepper {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) 32px;
  gap: 6px;
  align-items: center;
  width: 100%;
}

.stepper-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  padding: 0;
}

.stepper-button :deep(svg) {
  font-size: 15px;
}

.stepper-input {
  width: 100%;
  font-variant-numeric: tabular-nums;
}

.stepper-input :deep(.ant-input-number-handler-wrap) {
  display: none;
}

.text-input {
  flex: 1;
  width: 100%;
}

.color-input-wrapper {
  display: flex;
  width: 100%;
}

/* 底部操作栏 */
.form-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
  padding-top: 14px;
  border-top: 1px solid var(--workbench-border);
}

.form-actions.is-sticky {
  flex: none;
  padding: 12px 20px;
  background-color: var(--workbench-surface);
  border-top: 1px solid var(--workbench-border);
}

.form-actions-secondary {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}

.secondary-action-btn {
  display: inline-flex;
  gap: 5px;
  align-items: center;
  color: var(--workbench-text-muted);
}

.submit-btn {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  min-width: 112px;
  margin-left: auto;
  font-weight: 600;
}

/* 空状态 */
.empty-schema {
  display: flex;
  gap: 8px;
  align-items: center;
  justify-content: center;
  padding: 20px;
  font-size: 13px;
  color: var(--workbench-text-muted);
  text-align: center;
  background-color: var(--workbench-surface-subtle);
  border: 1px dashed var(--workbench-border);
  border-radius: var(--radius-control, 8px);
}

.empty-schema p {
  margin: 0;
}

/* 主题统一控件覆盖（消除硬编码 #09f 蓝轨撞色） */
:deep(.ant-input),
:deep(.ant-input-number),
:deep(.ant-select-selector) {
  border-color: var(--workbench-border) !important;
  border-radius: var(--radius-control, 6px) !important;
}

:deep(.ant-input),
:deep(.ant-input-number-input) {
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text) !important;
}

:deep(.ant-input::placeholder) {
  color: var(--workbench-text-muted) !important;
}

:deep(.ant-input:hover),
:deep(.ant-input-number:hover),
:deep(.ant-select-selector:hover) {
  border-color: hsl(var(--primary)) !important;
}

:deep(.ant-slider-track) {
  background-color: hsl(var(--primary));
}

:deep(.ant-slider:hover .ant-slider-track) {
  background-color: hsl(var(--primary));
}

:deep(.ant-slider-handle::after) {
  box-shadow: 0 0 0 2px hsl(var(--primary));
}

:deep(.ant-switch-checked) {
  background-color: hsl(var(--primary));
}

:deep(.ant-switch-checked:hover:not(.ant-switch-disabled)) {
  background-color: hsl(var(--primary));
  opacity: 0.9;
}

@media (max-width: 768px) {
  .param-grid {
    grid-template-columns: 1fr;
  }

  .group-collapsed-summary {
    display: none;
  }
}
</style>
