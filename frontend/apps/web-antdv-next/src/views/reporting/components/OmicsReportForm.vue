<script lang="ts" setup>
import type { CreateReportJobData } from '#/api/reporting';

import { computed } from 'vue';

import { DatePicker, FormItem, Input, InputNumber, TextArea } from 'antdv-next';
import { RefreshCw } from 'lucide-vue-next';

const props = defineProps<{
  form: CreateReportJobData;
  hasSameGroupName: boolean;
  totalSamples: number;
}>();

const emit = defineEmits<{
  (e: 'regenerateProjectId'): void;
}>();

const groupNamePresets = [
  { caseName: 'Tumor', controlName: 'Normal', label: 'Tumor / Normal' },
  { caseName: 'Treat', controlName: 'Ctrl', label: 'Treat / Ctrl' },
];

const sampleCountPresets = [
  { label: '3v3', nCase: 3, nControl: 3 },
  { label: '5v5', nCase: 5, nControl: 5 },
  { label: '6v6', nCase: 6, nControl: 6 },
];

function applyNamePreset(caseName: string, controlName: string) {
  props.form.case_name = caseName;
  props.form.control_name = controlName;
}

function applyCountPreset(nCase: number, nControl: number) {
  props.form.n_case = nCase;
  props.form.n_control = nControl;
}

function formatSamplePreview(groupName: string, count: number): string {
  const cleanName = groupName.trim() || 'Group';
  const safeCount = Math.max(0, Math.floor(Number(count) || 0));
  if (safeCount === 0) return '-';
  if (safeCount <= 3) {
    return Array.from(
      { length: safeCount },
      (_, idx) => `${cleanName}_${idx + 1}`,
    ).join(', ');
  }
  return `${cleanName}_1, ${cleanName}_2, …, ${cleanName}_${safeCount}`;
}

const casePreview = computed(() =>
  formatSamplePreview(props.form.case_name, props.form.n_case),
);
const controlPreview = computed(() =>
  formatSamplePreview(props.form.control_name, props.form.n_control),
);
</script>

<template>
  <section class="form-section">
    <div class="section-heading">
      <span class="section-index">02</span>
      <h2>项目基础信息</h2>
      <span class="section-subtitle">用于报告封面、任务检索与交付记录</span>
    </div>

    <div class="form-row-top">
      <FormItem label="项目名称" name="project_name" class="compact-item">
        <Input
          id="report-create-project_name"
          v-model:value="props.form.project_name"
          placeholder="例如：肺癌组织蛋白组分析"
        />
      </FormItem>
      <FormItem label="项目编号" name="project_id" class="compact-item">
        <Input
          id="report-create-project_id"
          v-model:value="props.form.project_id"
          placeholder="请输入项目编号"
          class="mono-input"
        >
          <template #suffix>
            <button
              type="button"
              class="input-action"
              title="重新生成项目编号"
              aria-label="重新生成项目编号"
              @click="emit('regenerateProjectId')"
            >
              <RefreshCw :size="14" />
            </button>
          </template>
        </Input>
      </FormItem>
    </div>

    <div class="form-row-meta">
      <FormItem label="客户单位" name="client_org" class="compact-item">
        <Input
          id="report-create-client_org"
          v-model:value="props.form.client_org"
          placeholder="请输入客户单位"
        />
      </FormItem>
      <FormItem label="联系人" name="client_name" class="compact-item">
        <Input
          id="report-create-client_name"
          v-model:value="props.form.client_name"
          placeholder="请输入联系人"
        />
      </FormItem>
      <FormItem label="报告日期" name="report_date" class="compact-item">
        <DatePicker
          id="report-create-report_date"
          v-model:value="props.form.report_date"
          value-format="YYYY-MM-DD"
          format="YYYY-MM-DD"
          placeholder="请选择报告日期"
          class="w-full"
        />
      </FormItem>
    </div>

    <FormItem label="备注（选填）" name="remark" class="compact-item mb-0">
      <TextArea
        v-model:value="props.form.remark"
        :auto-size="{ minRows: 1, maxRows: 3 }"
        :maxlength="500"
        show-count
        placeholder="项目背景、特殊说明或交付要求（可留空）"
      />
    </FormItem>
  </section>

  <section class="form-section">
    <div class="section-heading section-heading--with-tools">
      <span class="section-index">03</span>
      <h2>样本分组</h2>
      <span class="section-subtitle">实验组与对照组设计</span>
      <div class="preset-bar">
        <button
          v-for="preset in groupNamePresets"
          :key="preset.label"
          type="button"
          class="preset-chip"
          :class="{
            'is-active':
              props.form.case_name === preset.caseName &&
              props.form.control_name === preset.controlName,
          }"
          @click="applyNamePreset(preset.caseName, preset.controlName)"
        >
          {{ preset.label }}
        </button>
        <span class="preset-divider" aria-hidden="true"></span>
        <button
          v-for="preset in sampleCountPresets"
          :key="preset.label"
          type="button"
          class="preset-chip preset-chip--mono"
          :class="{
            'is-active':
              Number(props.form.n_case) === preset.nCase &&
              Number(props.form.n_control) === preset.nControl,
          }"
          @click="applyCountPreset(preset.nCase, preset.nControl)"
        >
          {{ preset.label }}
        </button>
        <span class="sample-total">共 {{ totalSamples }} 样本</span>
      </div>
    </div>

    <div class="group-table">
      <div class="group-row group-row--header" aria-hidden="true">
        <span>分组角色</span>
        <span>分组名称</span>
        <span>样本数</span>
      </div>
      <div class="group-row">
        <strong>
          <span class="group-mark group-mark--case"></span>
          实验组
        </strong>
        <FormItem name="case_name" class="mb-0">
          <Input
            id="report-create-case_name"
            v-model:value="props.form.case_name"
            placeholder="例如 Tumor"
          />
        </FormItem>
        <FormItem name="n_case" class="mb-0">
          <InputNumber
            id="report-create-n_case"
            v-model:value="props.form.n_case"
            :min="1"
            :precision="0"
            class="w-full"
          />
        </FormItem>
      </div>
      <div class="group-row">
        <strong>
          <span class="group-mark group-mark--control"></span>
          对照组
        </strong>
        <FormItem name="control_name" class="mb-0">
          <Input
            id="report-create-control_name"
            v-model:value="props.form.control_name"
            placeholder="例如 Normal"
            :status="hasSameGroupName ? 'error' : undefined"
          />
          <p v-if="hasSameGroupName" class="inline-error">
            对照组名称不能与实验组相同
          </p>
        </FormItem>
        <FormItem name="n_control" class="mb-0">
          <InputNumber
            id="report-create-n_control"
            v-model:value="props.form.n_control"
            :min="1"
            :precision="0"
            class="w-full"
          />
        </FormItem>
      </div>
    </div>

    <div class="sample-preview" aria-label="生成样本名预览">
      <span class="sample-preview__label">样本名预览</span>
      <div class="sample-preview__items">
        <code>{{ casePreview }}</code>
        <span class="sample-preview__vs">vs</span>
        <code>{{ controlPreview }}</code>
      </div>
    </div>
  </section>
</template>

<style scoped>
.form-section {
  padding: 14px 20px 16px;
  border-bottom: 1px solid #dfdfd9;
}

.form-section:last-child {
  border-bottom: 0;
}

.section-heading {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 11px;
}

.section-index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 20px;
  padding: 0 6px;
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #ea580c;
  background: #fff7f2;
  border: 1px solid #fed7aa;
  border-radius: 2px;
}

.section-heading h2 {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  line-height: 20px;
  color: #121212;
}

.section-subtitle {
  font-size: 12px;
  color: #787872;
}

.form-row-top {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
  gap: 14px;
}

.form-row-meta {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

:deep(.compact-item) {
  margin-bottom: 10px;
}

:deep(.compact-item.mb-0) {
  margin-bottom: 0;
}

:deep(.compact-item .ant-form-item-label) {
  padding-bottom: 4px;
}

:deep(.compact-item .ant-form-item-label > label) {
  height: 20px;
  font-size: 12px;
  font-weight: 600;
  color: #3a3a37;
}

:deep(.mono-input input) {
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-size: 12.5px;
}

.input-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 3px;
  color: #787872;
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: 2px;
}

.input-action:hover {
  color: #ea580c;
  background: #fff7f2;
}

.preset-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  align-items: center;
  margin-left: auto;
}

.preset-chip {
  height: 24px;
  padding: 0 8px;
  font-size: 11px;
  font-weight: 500;
  color: #52524e;
  cursor: pointer;
  background: #f7f7f5;
  border: 1px solid #d4d4ce;
  border-radius: 2px;
  transition:
    color 120ms ease,
    border-color 120ms ease,
    background-color 120ms ease;
}

.preset-chip--mono {
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-variant-numeric: tabular-nums;
}

.preset-chip:hover {
  color: #121212;
  background: #ffffff;
  border-color: #787872;
}

.preset-chip.is-active {
  font-weight: 600;
  color: #ea580c;
  background: #fff7f2;
  border-color: #fdba74;
}

.preset-divider {
  width: 1px;
  height: 14px;
  margin: 0 2px;
  background: #d4d4ce;
}

.sample-total {
  padding: 2px 8px;
  margin-left: 4px;
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #121212;
  background: #f2f2ee;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.group-table {
  overflow: hidden;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.group-row {
  display: grid;
  grid-template-columns: 112px minmax(180px, 1fr) 140px;
  gap: 12px;
  align-items: start;
  padding: 9px 12px;
  border-top: 1px solid #dfdfd9;
}

.group-row--header {
  padding-top: 6px;
  padding-bottom: 6px;
  font-size: 11.5px;
  font-weight: 600;
  color: #787872;
  background: #f7f7f5;
  border-top: 0;
}

.group-row > strong {
  display: flex;
  gap: 7px;
  align-items: center;
  min-height: 32px;
  font-size: 12.5px;
  font-weight: 600;
  color: #121212;
}

.group-mark {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.group-mark--case {
  background: #ea580c;
}

.group-mark--control {
  background: #16a34a;
}

.inline-error {
  margin: 4px 0 0;
  font-size: 11.5px;
  color: hsl(var(--destructive));
}

.sample-preview {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 7px 11px;
  margin-top: 10px;
  background: #f7f7f5;
  border: 1px solid #dfdfd9;
  border-radius: 2px;
}

.sample-preview__label {
  flex: 0 0 auto;
  font-size: 11px;
  font-weight: 600;
  color: #787872;
}

.sample-preview__items {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  min-width: 0;
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-size: 11.5px;
  color: #272725;
}

.sample-preview__items code {
  padding: 1px 6px;
  font-family: inherit;
  background: #ffffff;
  border: 1px solid #dfdfd9;
  border-radius: 2px;
}

.sample-preview__vs {
  font-size: 11px;
  font-weight: 600;
  color: #787872;
}

@media (max-width: 900px) {
  .form-row-top,
  .form-row-meta {
    grid-template-columns: 1fr;
    gap: 0;
  }
}

@media (max-width: 768px) {
  .form-section {
    padding: 14px 14px 16px;
  }

  .preset-bar {
    margin-left: 0;
  }

  .group-row {
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }

  .group-row--header {
    display: none;
  }

  .group-row > strong {
    grid-column: 1 / -1;
    min-height: auto;
  }
}
</style>
