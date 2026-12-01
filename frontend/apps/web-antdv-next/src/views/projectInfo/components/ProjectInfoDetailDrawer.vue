<script lang="ts" setup>
import type { ProjectInfoItem } from '../types';

import { computed } from 'vue';

import { Drawer } from 'antdv-next';

import { formatDateTime } from '#/shared';

const props = defineProps<{
  open: boolean;
  record: null | ProjectInfoItem;
}>();

const emit = defineEmits<{
  (e: 'update:open', value: boolean): void;
}>();

const formatSingleCellAgainFlag = (value?: null | number) => {
  if (value === 1) return '允许';
  if (value === 0) return '不允许';
  return '';
};

const detailSections = computed<Array<[string, unknown]>>(() => {
  const item = props.record;
  if (!item) return [];
  return [
    ['项目编号', item.project_no],
    ['项目名称', item.project_name],
    ['项目类型', item.link_type],
    ['客户单位', item.customer_company],
    ['合同编号', item.contract_no],
    ['云平台分析', formatSingleCellAgainFlag(item.single_cell_again_flag)],
    ['物种', item.species_abb],
    ['物种英文缩写', item.species_eng_abb],
    ['项目联系人', item.project_contact_name],
    ['联系人邮箱', item.project_contact_mail],
    ['联系人电话', item.project_contact_phone],
    ['项目经理', item.project_manager_name],
    ['项目经理邮箱', item.project_manager_mail],
    ['项目经理电话', item.project_manager_phone],
    ['实验处理人', item.experiment_handler_name],
    ['实验处理人邮箱', item.experiment_handler_mail],
    ['实验处理人电话', item.experiment_handler_phone],
    ['销售', item.saler_name],
    ['销售邮箱', item.saler_mail],
    ['销售电话', item.saler_phone],
    ['报告审核人', item.report_auditor_name],
    ['报告审核邮箱', item.report_auditor_mail],
    ['报告审核电话', item.report_audit_phone],
    ['二级编码', item.second_level_code],
    ['数据地址', item.db_address],
    ['回调地址', item.callback_url],
    ['进度 ID', item.progress_id],
    ['LIMS 项目 ID', item.project_id],
    ['同步时间', item.synced_at ? formatDateTime(item.synced_at) : '-'],
  ];
});
</script>

<template>
  <Drawer
    :open="open"
    destroy-on-close
    placement="right"
    title="项目信息详情"
    width="720"
    @update:open="(val) => emit('update:open', val)"
  >
    <div v-if="record" class="detail-list">
      <div
        v-for="[label, value] in detailSections"
        :key="label"
        class="detail-row"
      >
        <div class="detail-label">{{ label }}</div>
        <div class="detail-value">{{ value || '-' }}</div>
      </div>
    </div>
  </Drawer>
</template>

<style scoped>
.detail-list {
  overflow: hidden;
  background: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.detail-row {
  display: grid;
  grid-template-columns: 160px minmax(0, 1fr);
  min-height: 40px;
  border-bottom: 1px solid var(--workbench-border);
}

.detail-row:last-child {
  border-bottom: 0;
}

.detail-label {
  padding: 10px 12px;
  font-size: 13px;
  color: var(--workbench-text-muted);
  background: var(--workbench-surface-subtle);
  border-right: 1px solid var(--workbench-border);
}

.detail-value {
  min-width: 0;
  padding: 10px 12px;
  overflow-wrap: anywhere;
  font-size: 13px;
  color: var(--workbench-text);
}

@media (max-width: 768px) {
  .detail-row {
    grid-template-columns: 1fr;
  }

  .detail-label {
    border-right: 0;
    border-bottom: 1px solid var(--workbench-border);
  }
}
</style>
