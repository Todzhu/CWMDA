<script lang="ts" setup>
import type { ParamItem } from './types';

import { nextTick, onUnmounted, ref, watch } from 'vue';

// @ts-ignore
import { Icon } from '@iconify/vue';
import {
  Button,
  Cascader,
  Col,
  Form,
  FormItem,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Space,
  Switch,
  Table,
  Tag,
  TextArea,
  Tooltip,
} from 'antdv-next';
// @ts-ignore
import Sortable from 'sortablejs';

import { typeWidgetOptions } from './types';

const props = defineProps<{
  active: boolean;
  paramItems: ParamItem[];
}>();

const paramColumns = [
  { title: '排序', dataIndex: 'sort', width: 50, align: 'center' as const },
  { title: 'Key', dataIndex: 'key', width: 120 },
  { title: '标题', dataIndex: 'title', width: 140 },
  { title: '类型', dataIndex: 'typeWidget', width: 160 },
  { title: '必填', dataIndex: 'required', width: 60, align: 'center' as const },
  { title: '分组', dataIndex: 'group', width: 100 },
  { title: '操作', dataIndex: 'action', width: 120, align: 'center' as const },
];

const createEmptyParam = (): ParamItem => ({
  key: '',
  typeWidget: ['string', 'text'],
  title: '',
  description: '',
  default: '',
  enum: '',
  disabledEnum: '',
  fileKey: '',
  depends_on: '',
  required: false,
  group: '通用参数',
});

const paramEditVisible = ref(false);
const editingParamIndex = ref(-1);
const editingParam = ref<ParamItem>(createEmptyParam());

const addParam = () => {
  editingParamIndex.value = -1;
  editingParam.value = createEmptyParam();
  paramEditVisible.value = true;
};

const openParamEditModal = (index: number) => {
  editingParamIndex.value = index;
  editingParam.value = { ...props.paramItems[index]! };
  paramEditVisible.value = true;
};

const removeParam = (index: number) => {
  props.paramItems.splice(index, 1);
};

const handleParamEditOk = () => {
  if (editingParamIndex.value === -1) {
    props.paramItems.push({ ...editingParam.value });
  } else {
    props.paramItems[editingParamIndex.value] = { ...editingParam.value };
  }
  paramEditVisible.value = false;
  editingParamIndex.value = -1;
};

const handleParamEditCancel = () => {
  paramEditVisible.value = false;
  editingParamIndex.value = -1;
};

let sortableInstance: Sortable | null = null;
let sortableTimer: ReturnType<typeof setTimeout> | null = null;

const destroySortable = () => {
  if (sortableTimer) {
    clearTimeout(sortableTimer);
    sortableTimer = null;
  }
  if (sortableInstance) {
    sortableInstance.destroy();
    sortableInstance = null;
  }
};

const initSortable = () => {
  const el = document.querySelector(
    '.param-table .ant-table-tbody',
  ) as HTMLElement | null;
  if (!el) return;

  destroySortable();

  sortableInstance = Sortable.create(el, {
    handle: '.drag-handle',
    animation: 300,
    ghostClass: 'sortable-ghost',
    onEnd: ({
      oldIndex,
      newIndex,
    }: {
      newIndex?: number;
      oldIndex?: number;
    }) => {
      if (
        typeof oldIndex !== 'number' ||
        typeof newIndex !== 'number' ||
        oldIndex === newIndex
      ) {
        return;
      }
      const targetRow = props.paramItems.splice(oldIndex, 1)[0];
      if (targetRow) {
        props.paramItems.splice(newIndex, 0, targetRow);
      }
    },
  });
};

watch(
  () => props.active,
  (isActive) => {
    if (isActive) {
      nextTick(() => {
        if (sortableTimer) clearTimeout(sortableTimer);
        sortableTimer = setTimeout(initSortable, 100);
      });
    } else {
      destroySortable();
    }
  },
  { immediate: true },
);

onUnmounted(() => {
  destroySortable();
});
</script>

<template>
  <div>
    <div class="tab-actions">
      <Button type="primary" size="small" @click="addParam">
        + 添加参数
      </Button>
    </div>
    <Table
      class="param-table"
      :columns="paramColumns"
      :data-source="props.paramItems"
      :pagination="false"
      size="small"
    >
      <template #bodyCell="{ column, record, index }">
        <template v-if="column.dataIndex === 'sort'">
          <Icon
            icon="mdi:drag"
            class="drag-handle"
            style="font-size: 18px; color: var(--workbench-text-muted); cursor: move"
          />
        </template>
        <template v-else-if="column.dataIndex === 'key'">
          <span class="param-key">{{ record.key || '-' }}</span>
        </template>
        <template v-else-if="column.dataIndex === 'title'">
          <Tooltip v-if="record.description" :title="record.description">
            <span class="param-title">{{ record.title || record.key }}</span>
          </Tooltip>
          <span v-else class="param-title">
            {{ record.title || record.key }}
          </span>
        </template>
        <template v-else-if="column.dataIndex === 'typeWidget'">
          <Tag color="blue">{{ record.typeWidget?.[0] || 'string' }}</Tag>
          <Tag>{{ record.typeWidget?.[1] || 'text' }}</Tag>
        </template>
        <template v-else-if="column.dataIndex === 'required'">
          <Tag v-if="record.required" color="red">必填</Tag>
          <span v-else class="optional-text">可选</span>
        </template>
        <template v-else-if="column.dataIndex === 'group'">
          <span class="group-text">{{ record.group || '通用参数' }}</span>
        </template>
        <template v-else-if="column.dataIndex === 'action'">
          <Space :size="4">
            <Button type="link" size="small" @click="openParamEditModal(index)">
              编辑
            </Button>
            <Popconfirm title="确定删除?" @confirm="removeParam(index)">
              <Button type="link" danger size="small">删除</Button>
            </Popconfirm>
          </Space>
        </template>
      </template>
    </Table>

    <Modal
      v-model:open="paramEditVisible"
      :title="editingParamIndex === -1 ? '添加参数' : '编辑参数'"
      width="560px"
      :mask-closable="false"
      @ok="handleParamEditOk"
      @cancel="handleParamEditCancel"
    >
      <Form layout="vertical" class="param-edit-form">
        <Row :gutter="16">
          <Col :span="12">
            <FormItem label="参数 Key" required>
              <Input v-model:value="editingParam.key" placeholder="参数唯一标识" />
            </FormItem>
          </Col>
          <Col :span="12">
            <FormItem label="参数标题">
              <Input v-model:value="editingParam.title" placeholder="显示名称" />
            </FormItem>
          </Col>
        </Row>

        <FormItem label="参数描述">
          <TextArea
            v-model:value="editingParam.description"
            :rows="2"
            placeholder="参数说明，用于 tooltip 提示"
          />
        </FormItem>

        <Row :gutter="16">
          <Col :span="12">
            <FormItem label="类型/控件">
              <Cascader
                v-model:value="editingParam.typeWidget"
                :options="typeWidgetOptions"
                placeholder="选择类型和控件"
                style="width: 100%"
              />
            </FormItem>
          </Col>
          <Col :span="12">
            <FormItem label="默认值">
              <Input v-model:value="editingParam.default" placeholder="默认值" />
            </FormItem>
          </Col>
        </Row>

        <Row :gutter="16">
          <Col :span="12">
            <FormItem label="分组">
              <Input v-model:value="editingParam.group" placeholder="通用参数" />
            </FormItem>
          </Col>
          <Col :span="12">
            <FormItem label="必填">
              <Switch v-model:checked="editingParam.required" />
            </FormItem>
          </Col>
        </Row>

        <template
          v-if="
            ['select', 'multi-select', 'palette_select'].includes(
              editingParam.typeWidget?.[1] || '',
            )
          "
        >
          <FormItem label="选项列表">
            <TextArea
              v-model:value="editingParam.enum"
              :rows="2"
              placeholder="多个选项用逗号分隔，如: 选项1,选项2,选项3"
            />
          </FormItem>
          <FormItem label="禁用选项 (可选)">
            <Input
              v-model:value="editingParam.disabledEnum"
              placeholder="逗号分隔的禁用枚举值"
            />
          </FormItem>
        </template>

        <FormItem
          v-if="editingParam.typeWidget?.[1] === 'column_select'"
          label="绑定输入文件 Key (fileKey)"
        >
          <Input
            v-model:value="editingParam.fileKey"
            placeholder="对应 input_schema 中的文件 key"
          />
        </FormItem>

        <FormItem
          v-if="editingParam.typeWidget?.[1] === 'metadata_value_select'"
          label="依赖参数 Key (depends_on)"
        >
          <Input
            v-model:value="editingParam.depends_on"
            placeholder="例如: celltype_col"
          />
        </FormItem>

        <Row
          v-if="
            ['number', 'integer'].includes(editingParam.typeWidget?.[0] || '')
          "
          :gutter="16"
        >
          <Col :span="8">
            <FormItem label="最小值">
              <InputNumber
                v-model:value="editingParam.minimum"
                style="width: 100%"
              />
            </FormItem>
          </Col>
          <Col :span="8">
            <FormItem label="最大值">
              <InputNumber
                v-model:value="editingParam.maximum"
                style="width: 100%"
              />
            </FormItem>
          </Col>
          <Col :span="8">
            <FormItem label="步长">
              <InputNumber
                v-model:value="editingParam.step"
                :min="0"
                :step="editingParam.typeWidget?.[0] === 'integer' ? 1 : 0.01"
                style="width: 100%"
                :placeholder="
                  editingParam.typeWidget?.[0] === 'integer' ? '如 1' : '如 0.1'
                "
              />
            </FormItem>
          </Col>
        </Row>
      </Form>
    </Modal>
  </div>
</template>

<style scoped>
.tab-actions {
  margin-bottom: 12px;
}

.sortable-ghost {
  background-color: var(--workbench-primary-soft) !important;
  opacity: 0.8;
}

.param-key {
  padding: 2px 6px;
  font-family: var(--font-mono);
  font-size: 12px;
  color: hsl(var(--primary));
  background: var(--workbench-primary-soft);
  border-radius: 4px;
}

.param-title {
  color: var(--workbench-text);
  cursor: default;
}

.param-title:hover {
  color: hsl(var(--primary));
}

.optional-text,
.group-text {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.param-edit-form {
  padding: 8px 0;
}
</style>
