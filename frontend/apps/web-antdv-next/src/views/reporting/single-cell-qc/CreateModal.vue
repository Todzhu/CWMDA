<script lang="ts" setup>
import type {
  CreateSingleCellQcJobData,
  SingleCellQcSample,
} from '#/api/reporting';

import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';
import { useRouter } from 'vue-router';

import {
  Alert,
  Button,
  DatePicker,
  Form,
  FormItem,
  Input,
  message,
  Modal,
  Select,
  Steps,
  Table,
  Tag,
  TextArea,
} from 'antdv-next';
import dayjs from 'dayjs';

import {
  checkSingleCellReportNoApi,
  createSingleCellQcJobApi,
  scanSingleCellSamplesApi,
  searchSingleCellProjectsApi,
} from '#/api/reporting';
import { resolveMainProjectInfoApi } from '#/api/project-info';

import { defaultReportTitle, formatBytes, validSampleIds } from './helpers';

const props = defineProps<{ open: boolean }>();
const emit = defineEmits<{ close: [] }>();
const router = useRouter();
const step = ref(0);
const loadingProject = ref(false);
const submitting = ref(false);
const reportNoChecking = ref(false);
const reportNoAvailable = ref<boolean | null>(null);
const projectOptions = ref<Array<{ label: string; value: string }>>([]);
const projectSearchText = ref('');
const searchingProjects = ref(false);
const samples = ref<SingleCellQcSample[]>([]);
const selectedSamples = ref<string[]>([]);
const conflicts = ref<Record<string, string[]>>({});
let searchTimer: ReturnType<typeof setTimeout> | undefined;
let searchRequestId = 0;
let projectLoadRequestId = 0;
let reportNoRequestId = 0;

const CONFLICT_FIELD_LABELS: Record<string, string> = {
  client_name: '联系人',
  client_org: '客户单位',
  platform: '测序平台',
  project_name: '项目名称',
  species: '物种',
};

const getConflictFieldLabel = (field: string) =>
  CONFLICT_FIELD_LABELS[field] || field;

const form = reactive<CreateSingleCellQcJobData>({
  main_project_no: '',
  report_no: '',
  report_title: '单细胞测序质控报告',
  report_date: dayjs().format('YYYY-MM-DD'),
  project_name: '',
  client_org: '',
  client_name: '',
  species: '',
  platform: '',
  selected_samples: [],
  remark: '',
});

const selectedSize = computed(() =>
  samples.value
    .filter((sample) => selectedSamples.value.includes(sample.sample_id))
    .reduce((total, sample) => total + sample.total_size, 0),
);
const canContinue = computed(() =>
  Boolean(
    form.main_project_no &&
    form.report_no &&
    form.report_title &&
    form.project_name &&
    form.client_org &&
    form.client_name &&
    form.species &&
    form.platform &&
    reportNoAvailable.value,
  ),
);

const canContinueHint = computed(() => {
  if (!form.main_project_no) return '请先选择主项目号';
  if (loadingProject.value) return '正在加载项目资料与样本...';
  if (samples.value.length === 0) return '当前项目未扫描到 FASTQ 样本';
  if (!form.report_no) return '请输入报告编号并完成可用性校验';
  if (reportNoAvailable.value === false) return '报告编号已存在，请更换';
  if (!reportNoAvailable.value) return '请先失焦验证报告编号是否可用';
  if (
    !form.report_title ||
    !form.project_name ||
    !form.client_org ||
    !form.client_name ||
    !form.species ||
    !form.platform
  ) {
    return '请补全所有带 * 的必填资料';
  }
  return '';
});

const columns = [
  { title: '样本编号', dataIndex: 'sample_id', key: 'sample_id', width: 150 },
  {
    title: 'R1/R2 配对',
    dataIndex: 'pair_count',
    key: 'pair_count',
    width: 110,
  },
  {
    title: 'Lane/批次',
    dataIndex: 'lane_count',
    key: 'lane_count',
    width: 110,
  },
  { title: '数据量', dataIndex: 'total_size', key: 'total_size', width: 120 },
  {
    title: 'R1 读长',
    dataIndex: 'r1_read_lengths',
    key: 'r1_read_lengths',
    width: 110,
  },
  {
    title: 'R2 读长',
    dataIndex: 'r2_read_lengths',
    key: 'r2_read_lengths',
    width: 110,
  },
  { title: '状态', key: 'status', width: 210 },
];

function reset() {
  cancelPendingProjectSearch();
  projectLoadRequestId += 1;
  reportNoRequestId += 1;
  loadingProject.value = false;
  reportNoChecking.value = false;
  step.value = 0;
  projectSearchText.value = '';
  projectOptions.value = [];
  samples.value = [];
  selectedSamples.value = [];
  conflicts.value = {};
  reportNoAvailable.value = null;
  Object.assign(form, {
    main_project_no: '',
    report_no: '',
    report_title: '单细胞测序质控报告',
    report_date: dayjs().format('YYYY-MM-DD'),
    project_name: '',
    client_org: '',
    client_name: '',
    species: '',
    platform: '',
    selected_samples: [],
    remark: '',
  });
}

function close() {
  if (loadingProject.value || submitting.value) return;
  emit('close');
}

function cancelPendingProjectSearch() {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = undefined;
  searchRequestId += 1;
  searchingProjects.value = false;
}

function scheduleProjectSearch(keyword: string) {
  if (searchTimer) clearTimeout(searchTimer);
  const normalizedKeyword = keyword.trim();
  const requestId = ++searchRequestId;
  if (!normalizedKeyword) {
    projectOptions.value = [];
    searchingProjects.value = false;
    return;
  }
  searchTimer = setTimeout(async () => {
    searchTimer = undefined;
    searchingProjects.value = true;
    try {
      const response = await searchSingleCellProjectsApi(normalizedKeyword);
      if (requestId !== searchRequestId) return;
      projectOptions.value = response.items.map((item) => ({
        label: item.project_no,
        value: item.project_no,
      }));
    } catch {
      if (requestId === searchRequestId) projectOptions.value = [];
    } finally {
      if (requestId === searchRequestId) searchingProjects.value = false;
    }
  }, 300);
}

function searchProjects(keyword: string) {
  projectSearchText.value = keyword;
  scheduleProjectSearch(keyword);
}

async function selectProject(projectNo: string) {
  projectSearchText.value = '';
  cancelPendingProjectSearch();
  await loadProject(projectNo);
}

async function loadProject(projectNo: string) {
  const requestId = ++projectLoadRequestId;
  if (!projectNo) {
    loadingProject.value = false;
    return;
  }
  const fieldMap: Record<string, keyof CreateSingleCellQcJobData> = {
    project_name: 'project_name',
    client_org: 'client_org',
    client_name: 'client_name',
    species: 'species',
    platform: 'platform',
  };
  for (const target of Object.values(fieldMap)) {
    (form[target] as string) = '';
  }
  form.report_title = '';
  conflicts.value = {};
  samples.value = [];
  selectedSamples.value = [];
  loadingProject.value = true;
  try {
    const [lims, scan] = await Promise.all([
      resolveMainProjectInfoApi(projectNo),
      scanSingleCellSamplesApi(projectNo),
    ]);
    if (requestId !== projectLoadRequestId) return;
    for (const [field, target] of Object.entries(fieldMap)) {
      const merged = lims.fields[field];
      if (merged?.value) (form[target] as string) = merged.value;
      if (merged?.conflicted) conflicts.value[field] = merged.candidates;
    }
    form.report_title = defaultReportTitle(form.project_name);
    samples.value = scan.samples;
    selectedSamples.value = validSampleIds(scan.samples);
    message.success(`已发现 ${scan.valid_sample_count} 个有效样本`);
  } catch (error: any) {
    if (requestId !== projectLoadRequestId) return;
    samples.value = [];
    selectedSamples.value = [];
    message.error(error?.message || error?.msg || '项目资料加载失败');
  } finally {
    if (requestId === projectLoadRequestId) {
      loadingProject.value = false;
    }
  }
}

async function checkReportNo() {
  const requestId = ++reportNoRequestId;
  reportNoAvailable.value = null;
  if (!form.report_no.trim()) {
    reportNoChecking.value = false;
    return;
  }
  reportNoChecking.value = true;
  try {
    const result = await checkSingleCellReportNoApi(form.report_no.trim());
    if (requestId !== reportNoRequestId) return;
    reportNoAvailable.value = result.available;
  } catch (error: any) {
    if (requestId !== reportNoRequestId) return;
    reportNoAvailable.value = null;
    message.error(error?.message || error?.msg || '检查报告编号失败');
  } finally {
    if (requestId === reportNoRequestId) {
      reportNoChecking.value = false;
    }
  }
}

async function submit() {
  if (selectedSamples.value.length === 0) {
    message.warning('请至少选择一个有效样本');
    return;
  }
  submitting.value = true;
  try {
    const result = await createSingleCellQcJobApi({
      ...form,
      selected_samples: [...selectedSamples.value],
    });
    message.success('质控任务已提交，离开页面不会影响后台运行');
    emit('close');
    await router.push(`/mock-report/${result.id}/view`);
    reset();
  } catch (error: any) {
    message.error(error?.message || error?.msg || '创建失败，请稍后重试');
  } finally {
    submitting.value = false;
  }
}

watch(
  () => form.report_no,
  () => {
    reportNoAvailable.value = null;
  },
);

watch(
  () => props.open,
  (open) => {
    if (!open) {
      projectSearchText.value = '';
      cancelPendingProjectSearch();
      return;
    }
    if (projectOptions.value.length === 0) scheduleProjectSearch('SC');
  },
);

onBeforeUnmount(cancelPendingProjectSearch);
</script>

<template>
  <Modal
    :open="open"
    width="980px"
    title="新建单细胞质控报告"
    :footer="null"
    :mask-closable="false"
    @cancel="close"
  >
    <Steps
      :current="step"
      class="mb-6"
      :items="[{ title: '项目与报告资料' }, { title: '选择分析样本' }]"
    />
    <Form v-if="step === 0" layout="vertical" :model="form">
      <Alert
        class="mb-4"
        type="info"
        show-icon
        message="选择主项目号后会自动合并 LIMS 子项目，并扫描 NAS 中以文件夹命名的样本。自动填充内容可在创建前修改。"
      />
      <div class="form-grid">
        <FormItem label="主项目号" required>
          <Select
            v-model:value="form.main_project_no"
            show-search
            :search-value="projectSearchText"
            :filter-option="false"
            :options="projectOptions"
            :loading="searchingProjects || loadingProject"
            placeholder="输入并选择主项目号，如 SC2601050075"
            @search="searchProjects"
            @change="selectProject"
          />
        </FormItem>
        <FormItem
          label="报告编号"
          required
          :validate-status="
            reportNoAvailable === false
              ? 'error'
              : reportNoAvailable
                ? 'success'
                : undefined
          "
          :help="
            reportNoAvailable === false
              ? '报告编号已存在'
              : reportNoAvailable
                ? '报告编号可用'
                : ''
          "
        >
          <Input
            v-model:value.trim="form.report_no"
            :loading="reportNoChecking"
            placeholder="例如 BZ202603250002"
            @blur="checkReportNo"
          />
        </FormItem>
        <FormItem label="项目名称" required>
          <Input v-model:value.trim="form.project_name" />
        </FormItem>
        <FormItem label="报告标题" required>
          <Input v-model:value.trim="form.report_title" />
        </FormItem>
        <FormItem label="客户单位" required>
          <Input v-model:value.trim="form.client_org" />
        </FormItem>
        <FormItem label="联系人" required>
          <Input v-model:value.trim="form.client_name" />
        </FormItem>
        <FormItem label="物种" required>
          <Input v-model:value.trim="form.species" />
        </FormItem>
        <FormItem label="测序平台" required>
          <Input v-model:value.trim="form.platform" />
        </FormItem>
        <FormItem label="报告日期" required>
          <DatePicker
            v-model:value="form.report_date"
            value-format="YYYY-MM-DD"
            class="w-full"
          />
        </FormItem>
        <FormItem label="备注（选填）">
          <TextArea v-model:value="form.remark" :rows="2" :maxlength="4000" />
        </FormItem>
      </div>
      <Alert
        v-for="(values, field) in conflicts"
        :key="field"
        class="mb-2"
        type="warning"
        show-icon
        :message="`${getConflictFieldLabel(String(field))} 在 LIMS 子项目中存在多个值：${values.join(' / ')}，请确认上方填写内容。`"
      />
    </Form>

    <div v-else>
      <Alert
        class="mb-4"
        type="warning"
        show-icon
        :message="`将对 ${selectedSamples.length} 个样本的全部 Reads 进行后台质控，输入数据约 ${formatBytes(selectedSize)}。不会保存 Clean FASTQ。`"
      />
      <div class="sample-toolbar">
        <strong>样本选择</strong><span>默认全选有效样本；无效样本不可选</span>
      </div>
      <div class="table-scroll">
        <Table
          :columns="columns"
          :data-source="samples"
          row-key="sample_id"
          :pagination="false"
          :scroll="{ x: 920, y: 430 }"
          :row-selection="{
            selectedRowKeys: selectedSamples,
            onChange: (keys: any[]) => (selectedSamples = keys as string[]),
            getCheckboxProps: (record: any) => ({ disabled: !record.valid }),
          }"
        >
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'total_size'">
              {{ formatBytes(record.total_size) }}
            </template>
            <template v-else-if="column.key === 'r1_read_lengths'">
              {{ record.r1_read_lengths.join('/') }} bp
            </template>
            <template v-else-if="column.key === 'r2_read_lengths'">
              {{ record.r2_read_lengths.join('/') }} bp
            </template>
            <template v-else-if="column.key === 'status'">
              <Tag :color="record.valid ? 'success' : 'error'">
                {{ record.valid ? '可分析' : record.errors.join('；') }}
              </Tag>
            </template>
          </template>
        </Table>
      </div>
    </div>

    <div class="modal-actions">
      <span
        v-if="step === 0 && canContinueHint"
        class="mr-auto text-xs text-amber-600"
      >
        {{ canContinueHint }}
      </span>
      <Button @click="close">取消</Button>
      <Button v-if="step === 1" @click="step = 0">上一步</Button>
      <Button
        v-if="step === 0"
        type="primary"
        :disabled="!canContinue || samples.length === 0"
        :loading="loadingProject"
        @click="step = 1"
      >
        下一步：选择样本
      </Button>
      <Button
        v-else
        type="primary"
        :disabled="selectedSamples.length === 0"
        :loading="submitting"
        @click="submit"
      >
        创建并查看任务
      </Button>
    </div>
  </Modal>
</template>

<style scoped>
.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 18px;
}
.sample-toolbar {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
  color: var(--workbench-text-muted);
}
.sample-toolbar strong {
  color: var(--workbench-text);
}
.table-scroll {
  max-width: 100%;
  overflow-x: auto;
  border: 1px solid var(--workbench-border);
  border-radius: 8px;
}
.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--workbench-border);
}
@media (max-width: 640px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
  .sample-toolbar {
    flex-direction: column;
  }
  .modal-actions {
    flex-wrap: wrap;
  }
}
</style>
