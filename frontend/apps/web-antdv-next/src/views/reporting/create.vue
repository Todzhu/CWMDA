<script lang="ts" setup>
import type { CreateReportJobData } from '#/api/reporting';

import type { ReportTypeOption } from './components/ReportTypeSection.vue';
import type { RequiredReportField } from './report-create';

import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';
import { useRouter } from 'vue-router';

import { Page } from '@vben/common-ui';

import { Button, Card, Form, message, Modal } from 'antdv-next';
import dayjs from 'dayjs';
import {
  Activity,
  ArrowLeft,
  Dna,
  FlaskConical,
  Microscope,
  RotateCcw,
  Sparkles,
} from 'lucide-vue-next';

import { createReportJobApi } from '#/api/reporting';

import OmicsReportForm from './components/OmicsReportForm.vue';
import ReportCreateSidebar from './components/ReportCreateSidebar.vue';
import ReportTypeSection from './components/ReportTypeSection.vue';
import {
  buildNextReportForm,
  getMissingRequiredFields,
  isReportDraftMeaningful,
} from './report-create';
import SingleCellQcCreateModal from './single-cell-qc/CreateModal.vue';

type SubmitMode = 'continue' | 'view';

const DRAFT_STORAGE_KEY = 'report-create-draft-v1';
const router = useRouter();
const formRef = ref();
const submittingMode = ref<null | SubmitMode>(null);
const singleCellModalOpen = ref(false);
const draftSavedAt = ref('');
let saveDraftTimer: ReturnType<typeof setTimeout> | undefined;

const createDefaultProjectId = () =>
  `REP-${new Date().toISOString().slice(0, 10).replaceAll('-', '')}-${Date.now().toString().slice(-6)}`;
const createDefaultReportDate = () => dayjs().format('YYYY-MM-DD');

const createDefaultForm = (): CreateReportJobData => ({
  project_type: 'proteomics',
  project_name: '',
  project_id: createDefaultProjectId(),
  report_date: createDefaultReportDate(),
  client_org: '',
  client_name: '',
  remark: '',
  case_name: 'A',
  n_case: 5,
  control_name: 'B',
  n_control: 5,
});

function restoreDraft(): CreateReportJobData {
  const fallback = createDefaultForm();
  try {
    const draft = localStorage.getItem(DRAFT_STORAGE_KEY);
    if (!draft) return fallback;
    return { ...fallback, ...JSON.parse(draft) };
  } catch {
    localStorage.removeItem(DRAFT_STORAGE_KEY);
    return fallback;
  }
}

const form = reactive<CreateReportJobData>(restoreDraft());
const selectedReportType = ref<string>(form.project_type);

const projectTypeOptions: ReportTypeOption[] = [
  {
    label: '蛋白组学',
    value: 'proteomics',
    description: '定量蛋白表达分析',
    icon: Dna,
  },
  {
    label: '修饰组学',
    value: 'ptm',
    description: 'PTM 位点与功能富集',
    icon: Sparkles,
  },
  {
    label: '代谢组学',
    value: 'metabolism',
    description: '代谢物差异与通路分析',
    icon: FlaskConical,
  },
  {
    label: '转录组学',
    value: 'rnaseq',
    description: 'RNA-seq 表达与差异分析',
    icon: Activity,
  },
  {
    label: '单细胞质控',
    value: 'single_cell_qc',
    description: 'FASTQ 项目级 fastp 质控',
    badge: '独立向导',
    icon: Microscope,
  },
];

const selectedProjectType = computed(
  () =>
    projectTypeOptions.find(
      (item) => item.value === selectedReportType.value,
    ) ?? projectTypeOptions[0]!,
);
const isSingleCellReport = computed(
  () => selectedReportType.value === 'single_cell_qc',
);

function selectProjectType(value: string) {
  selectedReportType.value = value;
  if (value === 'single_cell_qc') {
    singleCellModalOpen.value = true;
    return;
  }
  form.project_type = value as CreateReportJobData['project_type'];
}

const totalSamples = computed(
  () => Number(form.n_case || 0) + Number(form.n_control || 0),
);
const missingFields = computed(() => getMissingRequiredFields(form));
const hasSameGroupName = computed(
  () =>
    Boolean(form.case_name.trim()) &&
    form.case_name.trim() === form.control_name.trim(),
);
const isReadyToSubmit = computed(
  () => missingFields.value.length === 0 && !hasSameGroupName.value,
);
const validationIssueCount = computed(
  () => missingFields.value.length + (hasSameGroupName.value ? 1 : 0),
);

const rules: Record<string, any[]> = {
  project_name: [
    { required: true, message: '请输入项目名称', trigger: 'blur' },
  ],
  project_id: [{ required: true, message: '请输入项目编号', trigger: 'blur' }],
  report_date: [
    { required: true, message: '请选择报告日期', trigger: 'change' },
  ],
  client_org: [{ required: true, message: '请输入客户单位', trigger: 'blur' }],
  client_name: [{ required: true, message: '请输入联系人', trigger: 'blur' }],
  case_name: [{ required: true, message: '请输入实验组名称', trigger: 'blur' }],
  control_name: [
    { required: true, message: '请输入对照组名称', trigger: 'blur' },
  ],
  n_case: [
    {
      required: true,
      type: 'number',
      min: 1,
      message: '实验组样本数必须大于 0',
      trigger: 'change',
    },
  ],
  n_control: [
    {
      required: true,
      type: 'number',
      min: 1,
      message: '对照组样本数必须大于 0',
      trigger: 'change',
    },
  ],
};

function clearSavedDraft() {
  localStorage.removeItem(DRAFT_STORAGE_KEY);
  draftSavedAt.value = '';
}

function resetForm() {
  Object.assign(form, createDefaultForm());
  selectedReportType.value = form.project_type;
  formRef.value?.clearValidate();
  clearSavedDraft();
}

function confirmReset() {
  if (!isReportDraftMeaningful(form)) {
    resetForm();
    return;
  }
  Modal.confirm({
    title: '清空当前填写内容？',
    content: '项目、客户和分组信息将被清空，此操作无法撤销。',
    okText: '确认清空',
    cancelText: '继续填写',
    okButtonProps: { danger: true },
    onOk: resetForm,
  });
}

function regenerateProjectId() {
  form.project_id = createDefaultProjectId();
  formRef.value?.clearValidate('project_id');
}

function focusField(field: RequiredReportField) {
  formRef.value?.scrollToField?.(field, {
    behavior: 'smooth',
    block: 'center',
  });
  window.setTimeout(() => {
    document.querySelector<HTMLElement>(`#report-create-${field}`)?.focus();
  }, 220);
}

async function submit(mode: SubmitMode) {
  try {
    await formRef.value?.validate();
    if (hasSameGroupName.value) {
      message.error('实验组和对照组名称不能相同');
      focusField('control_name');
      return;
    }

    submittingMode.value = mode;
    const res = await createReportJobApi({ ...form });
    clearSavedDraft();

    if (mode === 'continue') {
      Object.assign(
        form,
        buildNextReportForm(
          form,
          createDefaultProjectId(),
          createDefaultReportDate(),
        ),
      );
      formRef.value?.clearValidate();
      message.success('任务已提交，常用信息已保留，可继续创建');
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }

    message.success('报告任务已提交，预计约 2 分钟完成');
    await router.push(`/mock-report/${res.id}/view`);
  } catch (error: any) {
    if (error?.errorFields?.length) {
      const firstField = error.errorFields[0]?.name?.[0] as
        | RequiredReportField
        | undefined;
      if (firstField) focusField(firstField);
      message.warning('请先完善必填信息');
    } else {
      message.error('创建失败，请稍后重试');
    }
  } finally {
    submittingMode.value = null;
  }
}

watch(
  form,
  () => {
    if (saveDraftTimer) clearTimeout(saveDraftTimer);
    saveDraftTimer = setTimeout(() => {
      if (isReportDraftMeaningful(form)) {
        localStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify(form));
        draftSavedAt.value = dayjs().format('HH:mm');
      } else {
        clearSavedDraft();
      }
    }, 500);
  },
  { deep: true },
);

onBeforeUnmount(() => {
  if (saveDraftTimer) clearTimeout(saveDraftTimer);
});
</script>

<template>
  <Page content-class="report-create-page">
    <main class="report-shell">
      <header class="create-toolbar">
        <div class="create-toolbar__left">
          <Button
            size="small"
            class="back-button"
            @click="router.push('/mock-report')"
          >
            <ArrowLeft :size="14" />
            返回列表
          </Button>
          <span class="toolbar-divider" aria-hidden="true"></span>
          <h1>创建报告</h1>
          <span class="async-badge">
            <span class="status-dot"></span>
            后台异步生成，离开页面不影响任务
          </span>
        </div>

        <div v-if="!isSingleCellReport" class="create-toolbar__right">
          <span class="draft-status">
            <span class="draft-dot"></span>
            {{
              draftSavedAt ? `草稿已于 ${draftSavedAt} 保存` : '草稿自动保存'
            }}
          </span>
          <Button
            size="small"
            danger
            class="reset-button"
            :disabled="Boolean(submittingMode)"
            @click="confirmReset"
          >
            <RotateCcw :size="13" />
            清空
          </Button>
        </div>
      </header>

      <div
        class="report-layout"
        :class="{ 'report-layout--single': isSingleCellReport }"
      >
        <Card :bordered="false" class="form-card">
          <Form ref="formRef" :model="form" :rules="rules" layout="vertical">
            <ReportTypeSection
              :is-single-cell-report="isSingleCellReport"
              :options="projectTypeOptions"
              :selected-type="selectedReportType"
              @open-single-cell-modal="singleCellModalOpen = true"
              @select-type="selectProjectType"
            />
            <OmicsReportForm
              v-if="!isSingleCellReport"
              :form="form"
              :has-same-group-name="hasSameGroupName"
              :total-samples="totalSamples"
              @regenerate-project-id="regenerateProjectId"
            />
          </Form>
        </Card>

        <ReportCreateSidebar
          v-if="!isSingleCellReport"
          :form="form"
          :has-same-group-name="hasSameGroupName"
          :is-ready-to-submit="isReadyToSubmit"
          :missing-fields="missingFields"
          :project-type-label="selectedProjectType.label"
          :submitting-mode="submittingMode"
          :total-samples="totalSamples"
          :validation-issue-count="validationIssueCount"
          @focus-field="focusField"
          @submit="submit"
        />
      </div>
    </main>

    <SingleCellQcCreateModal
      :open="singleCellModalOpen"
      @close="singleCellModalOpen = false"
    />
  </Page>
</template>

<style scoped>
:deep(.report-create-page) {
  min-height: calc(100vh - 96px);
  padding: 12px 16px 20px;
  background: var(--swiss-canvas, #eaeae7);
}

.report-shell {
  width: 100%;
}

.create-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  min-height: 46px;
  padding: 8px 14px;
  margin-bottom: 12px;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.create-toolbar__left,
.create-toolbar__right {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.back-button {
  display: inline-flex;
  gap: 5px;
  align-items: center;
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
  color: #121212;
  background: #ffffff;
  border-color: #c8c8c2;
  border-radius: 2px;
}

.back-button:hover {
  color: #ea580c;
  border-color: #ea580c;
}

.toolbar-divider {
  width: 1px;
  height: 16px;
  background: #d4d4ce;
}

.create-toolbar h1 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  line-height: 20px;
  color: #121212;
}

.async-badge {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  padding: 2px 8px;
  font-size: 11.5px;
  color: #52524e;
  background: #f7f7f5;
  border: 1px solid #dfdfd9;
  border-radius: 2px;
}

.status-dot,
.draft-dot {
  width: 6px;
  height: 6px;
  background: #16a34a;
  border-radius: 50%;
}

.draft-status {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  font-size: 12px;
  color: #787872;
}

.reset-button {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
  border-radius: 2px;
}

.report-layout {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(360px, 3fr);
  gap: 16px;
  align-items: start;
}

.report-layout--single {
  grid-template-columns: minmax(0, 1fr);
}

.form-card {
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
  box-shadow: none;
}

:deep(.form-card > .ant-card-body) {
  padding: 0;
}

@media (max-width: 1180px) {
  .report-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 768px) {
  :deep(.report-create-page) {
    padding: 10px 10px 18px;
  }

  .async-badge {
    display: none;
  }
}
</style>
