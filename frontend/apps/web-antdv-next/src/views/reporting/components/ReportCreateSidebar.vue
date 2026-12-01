<script lang="ts" setup>
import type { CreateReportJobData } from '#/api/reporting';

import type { RequiredReportField } from '../report-create';

import { Button } from 'antdv-next';
import { ArrowRight, CheckCircle2, CircleAlert } from 'lucide-vue-next';

import { requiredReportFieldLabels } from '../report-create';

defineProps<{
  form: CreateReportJobData;
  hasSameGroupName: boolean;
  isReadyToSubmit: boolean;
  missingFields: RequiredReportField[];
  projectTypeLabel: string;
  submittingMode: 'continue' | 'view' | null;
  totalSamples: number;
  validationIssueCount: number;
}>();

const emit = defineEmits<{
  (e: 'focusField', field: RequiredReportField): void;
  (e: 'submit', mode: 'continue' | 'view'): void;
}>();
</script>

<template>
  <aside class="summary-card" aria-label="提交前核对">
    <div class="summary-header">
      <h2>提交前核对</h2>
      <span
        class="status-pill"
        :class="{ 'is-ready': isReadyToSubmit }"
        role="status"
      >
        <CheckCircle2 v-if="isReadyToSubmit" :size="13" />
        <CircleAlert v-else :size="13" />
        {{
          isReadyToSubmit ? '已就绪' : `${validationIssueCount} 项待补全`
        }}
      </span>
    </div>

    <div
      v-if="missingFields.length > 0 || hasSameGroupName"
      class="missing-panel"
    >
      <span class="missing-panel__hint">点击快速定位填写</span>
      <div class="missing-fields">
        <button
          v-for="field in missingFields"
          :key="field"
          type="button"
          @click="emit('focusField', field)"
        >
          {{ requiredReportFieldLabels[field] }}
          <ArrowRight :size="11" />
        </button>
        <button
          v-if="hasSameGroupName"
          type="button"
          class="is-danger"
          @click="emit('focusField', 'control_name')"
        >
          分组名称重复
          <ArrowRight :size="11" />
        </button>
      </div>
    </div>

    <dl class="summary-kv">
      <div class="summary-kv__row">
        <dt>报告模板</dt>
        <dd>{{ projectTypeLabel }}</dd>
      </div>
      <div class="summary-kv__row">
        <dt>项目名称</dt>
        <dd :class="{ 'is-placeholder': !form.project_name.trim() }">
          {{ form.project_name.trim() || '待填写' }}
        </dd>
      </div>
      <div class="summary-kv__row">
        <dt>项目编号</dt>
        <dd class="is-mono">{{ form.project_id || '-' }}</dd>
      </div>
      <div class="summary-kv__row">
        <dt>报告日期</dt>
        <dd class="is-mono">{{ form.report_date || '-' }}</dd>
      </div>
      <div class="summary-kv__row">
        <dt>客户单位</dt>
        <dd :class="{ 'is-placeholder': !form.client_org.trim() }">
          {{ form.client_org.trim() || '未填写' }}
        </dd>
      </div>
      <div class="summary-kv__row">
        <dt>联系人</dt>
        <dd :class="{ 'is-placeholder': !form.client_name.trim() }">
          {{ form.client_name.trim() || '未填写' }}
        </dd>
      </div>
      <div class="summary-kv__row">
        <dt>样本设计</dt>
        <dd class="is-mono">
          {{ form.case_name || '-' }}({{ form.n_case || 0 }}) vs
          {{ form.control_name || '-' }}({{ form.n_control || 0 }})
          <span class="kv-total">· {{ totalSamples }}例</span>
        </dd>
      </div>
    </dl>

    <div class="summary-actions">
      <Button
        type="primary"
        block
        class="action-primary"
        :loading="submittingMode === 'view'"
        :disabled="Boolean(submittingMode) && submittingMode !== 'view'"
        @click="emit('submit', 'view')"
      >
        创建并查看任务
      </Button>
      <Button
        block
        class="action-secondary"
        :loading="submittingMode === 'continue'"
        :disabled="Boolean(submittingMode) && submittingMode !== 'continue'"
        @click="emit('submit', 'continue')"
      >
        创建并继续
      </Button>
    </div>
  </aside>
</template>

<style scoped>
.summary-card {
  position: sticky;
  top: 12px;
  overflow: hidden;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.summary-header {
  display: flex;
  gap: 8px;
  align-items: center;
  justify-content: space-between;
  padding: 12px 18px;
  background: #f7f7f5;
  border-bottom: 1px solid #c8c8c2;
}

.summary-header h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: #121212;
}

.status-pill {
  display: inline-flex;
  gap: 5px;
  align-items: center;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: #b45309;
  background: #fef3c7;
  border: 1px solid #fcd34d;
  border-radius: 2px;
}

.status-pill.is-ready {
  color: #15803d;
  background: #dcfce7;
  border-color: #86efac;
}

.missing-panel {
  padding: 11px 18px;
  background: #fffaf5;
  border-bottom: 1px solid #e5e5df;
}

.missing-panel__hint {
  display: block;
  margin-bottom: 7px;
  font-size: 11px;
  color: #787872;
}

.missing-fields {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.missing-fields button {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  height: 24px;
  padding: 0 8px;
  font-size: 11.5px;
  font-weight: 500;
  color: #121212;
  cursor: pointer;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
  transition:
    color 120ms ease,
    border-color 120ms ease,
    background-color 120ms ease;
}

.missing-fields button:hover {
  color: #ea580c;
  background: #fff7f2;
  border-color: #ea580c;
}

.missing-fields button.is-danger {
  color: #b91c1c;
  border-color: #fca5a5;
}

.summary-kv {
  padding: 6px 18px;
  margin: 0;
}

.summary-kv__row {
  display: flex;
  gap: 12px;
  align-items: baseline;
  justify-content: space-between;
  padding: 8px 0;
  border-bottom: 1px dashed #e5e5df;
}

.summary-kv__row:last-child {
  border-bottom: 0;
}

.summary-kv__row dt {
  flex: 0 0 auto;
  font-size: 12px;
  color: #787872;
}

.summary-kv__row dd {
  min-width: 0;
  margin: 0;
  overflow: hidden;
  font-size: 12.5px;
  font-weight: 600;
  color: #121212;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.summary-kv__row dd.is-placeholder {
  font-weight: 400;
  color: #9e9e97;
}

.summary-kv__row dd.is-mono {
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
}

.kv-total {
  margin-left: 2px;
  color: #787872;
}

.summary-actions {
  display: grid;
  gap: 8px;
  padding: 14px 18px 16px;
  background: #f7f7f5;
  border-top: 1px solid #c8c8c2;
}

.action-primary {
  height: 36px;
  font-weight: 600;
  border-radius: 2px;
}

.action-secondary {
  height: 34px;
  color: #121212;
  background: #ffffff;
  border-color: #c8c8c2;
  border-radius: 2px;
}

.action-secondary:hover {
  color: #ea580c;
  border-color: #ea580c;
}

@media (max-width: 1180px) {
  .summary-card {
    position: static;
  }
}
</style>
