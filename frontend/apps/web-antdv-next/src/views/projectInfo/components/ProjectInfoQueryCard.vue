<script lang="ts" setup>
import type { ProjectInfoQueryParams } from '../types';

import { Button, Card, Form, FormItem, Input, Select, Space } from 'antdv-next';

const props = defineProps<{
  modelValue: ProjectInfoQueryParams;
  secondLevelCodeOptions: Array<{ label: string; value: string }>;
}>();

const emit = defineEmits<{
  (e: 'reset'): void;
  (e: 'search'): void;
  (e: 'update:modelValue', value: ProjectInfoQueryParams): void;
}>();

const updateField = <K extends keyof ProjectInfoQueryParams>(
  key: K,
  value: ProjectInfoQueryParams[K],
) => {
  emit('update:modelValue', { ...props.modelValue, [key]: value });
};
</script>

<template>
  <Card class="query-card" :bordered="false">
    <Form layout="vertical">
      <div class="query-grid">
        <FormItem label="关键词">
          <Input
            :value="modelValue.keyword"
            allow-clear
            placeholder="项目编号 / 项目名称 / 客户单位 / 合同编号"
            @press-enter="emit('search')"
            @update:value="(val) => updateField('keyword', val)"
          />
        </FormItem>
        <FormItem label="项目编号">
          <Input
            :value="modelValue.project_no"
            allow-clear
            placeholder="如 SC2510316165"
            @press-enter="emit('search')"
            @update:value="(val) => updateField('project_no', val)"
          />
        </FormItem>
        <FormItem label="项目名称">
          <Input
            :value="modelValue.project_name"
            allow-clear
            placeholder="输入项目名称"
            @press-enter="emit('search')"
            @update:value="(val) => updateField('project_name', val)"
          />
        </FormItem>
        <FormItem label="客户单位">
          <Input
            :value="modelValue.customer_company"
            allow-clear
            placeholder="输入客户单位"
            @press-enter="emit('search')"
            @update:value="(val) => updateField('customer_company', val)"
          />
        </FormItem>
        <FormItem label="二级编码">
          <Select
            :options="secondLevelCodeOptions"
            :value="modelValue.second_level_code"
            allow-clear
            option-filter-prop="label"
            placeholder="请选择二级编码"
            show-search
            @change="
              (val) => {
                updateField(
                  'second_level_code',
                  val ? String(val) : undefined,
                );
                emit('search');
              }
            "
          />
        </FormItem>
        <FormItem class="query-actions" label=" ">
          <Space>
            <Button type="primary" @click="emit('search')">查询</Button>
            <Button @click="emit('reset')">重置</Button>
          </Space>
        </FormItem>
      </div>
    </Form>
  </Card>
</template>

<style scoped>
.query-card {
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.query-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(150px, 1fr));
  gap: 12px;
  align-items: end;
}

.query-grid :deep(.ant-form-item) {
  margin-bottom: 0;
}

.query-actions {
  white-space: nowrap;
}

@media (max-width: 1280px) {
  .query-grid {
    grid-template-columns: repeat(3, minmax(180px, 1fr));
  }
}

@media (max-width: 768px) {
  .query-grid {
    grid-template-columns: 1fr;
  }
}
</style>
