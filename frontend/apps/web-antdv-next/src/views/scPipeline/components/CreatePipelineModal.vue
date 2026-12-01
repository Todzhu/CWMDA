<script lang="ts" setup>
/**
 * 新建单细胞分析项目对话框
 */
import type { SourceProject } from '#/api/sc-pipeline';
import type { ProjectInfoItem } from '../../projectInfo/types';

import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import { Form, FormItem, Input, message, Modal, Select, TextArea } from 'antdv-next';

import { resolveProjectInfoApi } from '#/api/project-info';
import { createPipelineApi, listSourceProjectsApi } from '#/api/sc-pipeline';

export interface WorkflowStepSummary {
  description: string;
  icon: string;
  index: number;
  label: string;
}

const props = defineProps<{
  open: boolean;
  workflowSteps: WorkflowStepSummary[];
}>();

const emit = defineEmits<{
  (e: 'created', pipelineId: string): void;
  (e: 'update:open', value: boolean): void;
}>();

const createFormRef = ref();
const createLoading = ref(false);

const createForm = reactive({
  name: '',
  projectId: undefined as string | undefined,
  species: 'human',
  tissue: undefined as string | undefined,
  description: '',
});

const speciesOptions = [
  { value: 'human', label: '人类 (Homo sapiens)' },
  { value: 'mouse', label: '小鼠 (Mus musculus)' },
];

const platformOptions = [
  { value: '10x', label: '10x' },
  { value: 'C4', label: 'C4' },
  { value: 'SeekSoul', label: 'SeekSoul' },
];

const createFormRules = {
  name: [
    { required: true, message: '请输入项目名称', trigger: 'blur' },
    { min: 2, max: 50, message: '名称长度为 2-50 个字符', trigger: 'blur' },
  ],
  projectId: [{ required: true, message: '请选择项目编号', trigger: 'change' }],
  species: [{ required: true, message: '请选择样本物种', trigger: 'change' }],
  tissue: [{ required: true, message: '请选择平台类型', trigger: 'change' }],
};

const sourceProjects = ref<SourceProject[]>([]);
const loadingSourceProjects = ref(false);
let sourceProjectSearchTimer: null | ReturnType<typeof setTimeout> = null;

const sourceProjectOptions = computed(() =>
  sourceProjects.value.map((project) => ({
    value: project.project_id,
    label: project.project_id,
    disabled: project.valid === false,
  })),
);

const loadSourceProjects = async (keyword = '') => {
  loadingSourceProjects.value = true;
  try {
    sourceProjects.value = await listSourceProjectsApi({
      keyword: keyword.trim() || undefined,
      limit: 20,
    });
  } finally {
    loadingSourceProjects.value = false;
  }
};

const handleSourceProjectSearch = (keyword: string) => {
  if (sourceProjectSearchTimer) {
    clearTimeout(sourceProjectSearchTimer);
  }
  sourceProjectSearchTimer = setTimeout(() => {
    void loadSourceProjects(keyword);
  }, 300);
};

const resolvingProjectInfo = ref(false);
const projectInfoCandidates = ref<ProjectInfoItem[]>([]);
const selectedProjectInfoId = ref<number | undefined>();
const projectInfoMatchType = ref<'' | 'exact' | 'multiple' | 'none' | 'prefix'>('');
let projectInfoResolveSeq = 0;
const autoFilledProjectDescription = ref('');
const autoFilledProjectName = ref('');

const projectInfoCandidateOptions = computed(() =>
  projectInfoCandidates.value.map((item) => ({
    value: item.id,
    label:
      [item.project_no, item.project_name].filter(Boolean).join(' - ') ||
      String(item.id),
  })),
);

const projectInfoResolveText = computed(() => {
  if (resolvingProjectInfo.value) return '正在匹配项目信息...';
  if (projectInfoMatchType.value === 'exact') {
    return '已精确匹配项目信息，并自动填入项目名称和描述。';
  }
  if (projectInfoMatchType.value === 'prefix') {
    const projectNo = projectInfoCandidates.value[0]?.project_no;
    return `已按项目主号匹配到项目信息${projectNo ? `：${projectNo}` : ''}，并自动填入项目名称和描述。`;
  }
  if (projectInfoMatchType.value === 'multiple') {
    return '找到多个项目信息，请选择对应记录后自动填入。';
  }
  if (projectInfoMatchType.value === 'none') {
    return '未匹配到项目信息，可检查项目信息缓存是否已同步。';
  }
  return '';
});

const buildProjectDescription = (item: ProjectInfoItem) => {
  const parts = [
    item.project_no ? `项目信息编号：${item.project_no}` : '',
    item.customer_company ? `客户单位：${item.customer_company}` : '',
    item.contract_no ? `合同编号：${item.contract_no}` : '',
    item.second_level_code ? `二级编码：${item.second_level_code}` : '',
  ].filter(Boolean);
  return parts.join('；').slice(0, 200);
};

const applyProjectInfo = (item: ProjectInfoItem, fallbackProjectId?: string) => {
  const projectName = item.project_name || fallbackProjectId || item.project_no || '';
  const projectDescription = buildProjectDescription(item);

  if (
    projectName &&
    (!createForm.name ||
      createForm.name === fallbackProjectId ||
      createForm.name === autoFilledProjectName.value)
  ) {
    createForm.name = projectName;
    autoFilledProjectName.value = projectName;
  }

  if (
    projectDescription &&
    (!createForm.description ||
      createForm.description === autoFilledProjectDescription.value)
  ) {
    createForm.description = projectDescription;
    autoFilledProjectDescription.value = projectDescription;
  }
};

const resetProjectInfoResolve = () => {
  projectInfoResolveSeq += 1;
  resolvingProjectInfo.value = false;
  projectInfoCandidates.value = [];
  selectedProjectInfoId.value = undefined;
  projectInfoMatchType.value = '';
  autoFilledProjectDescription.value = '';
  autoFilledProjectName.value = '';
};

const resolveProjectInfoForProject = async (projectId?: string) => {
  const currentSeq = ++projectInfoResolveSeq;
  projectInfoCandidates.value = [];
  selectedProjectInfoId.value = undefined;
  projectInfoMatchType.value = '';

  if (!projectId) {
    resetProjectInfoResolve();
    return;
  }

  resolvingProjectInfo.value = true;
  try {
    const result = await resolveProjectInfoApi(projectId);
    if (currentSeq !== projectInfoResolveSeq) return;
    projectInfoMatchType.value = result.match_type;
    projectInfoCandidates.value = result.items || [];

    if (
      result.items.length === 1 &&
      (result.match_type === 'exact' || result.match_type === 'prefix')
    ) {
      selectedProjectInfoId.value = result.items[0]?.id;
      applyProjectInfo(result.items[0] as ProjectInfoItem, projectId);
    }
  } catch {
    if (currentSeq !== projectInfoResolveSeq) return;
    projectInfoMatchType.value = 'none';
    projectInfoCandidates.value = [];
  } finally {
    if (currentSeq === projectInfoResolveSeq) {
      resolvingProjectInfo.value = false;
    }
  }
};

const handleProjectInfoCandidateChange = (projectInfoId?: any) => {
  const item = projectInfoCandidates.value.find(
    (candidate) => candidate.id === projectInfoId,
  );
  if (item) {
    applyProjectInfo(item, createForm.projectId);
  }
};

const getConfirmedProjectInfo = () => {
  if (selectedProjectInfoId.value) {
    return projectInfoCandidates.value.find(
      (candidate) => candidate.id === selectedProjectInfoId.value,
    );
  }
  if (projectInfoCandidates.value.length === 1) {
    return projectInfoCandidates.value[0];
  }
  return undefined;
};

const handleProjectChange = (value?: any) => {
  const projectId = typeof value === 'string' && value ? value : undefined;
  const previousProjectId = createForm.projectId;
  if (
    projectId &&
    (!createForm.name ||
      createForm.name === previousProjectId ||
      createForm.name === autoFilledProjectName.value)
  ) {
    createForm.name = projectId;
    autoFilledProjectName.value = projectId;
  }
  if (createForm.description === autoFilledProjectDescription.value) {
    createForm.description = '';
    autoFilledProjectDescription.value = '';
  }
  createForm.projectId = projectId;
  void resolveProjectInfoForProject(projectId);
};

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) return;
    Object.assign(createForm, {
      name: '',
      projectId: undefined,
      species: 'human',
      tissue: undefined,
      description: '',
    });
    resetProjectInfoResolve();
    void loadSourceProjects();
  },
);

const handleCreateConfirm = async () => {
  try {
    await createFormRef.value?.validate();
    createLoading.value = true;

    const res = await createPipelineApi({
      name: createForm.name,
      project_id: createForm.projectId,
      project_info: getConfirmedProjectInfo(),
      species: createForm.species,
      tissue: createForm.tissue,
      description: createForm.description,
    });

    message.success('项目创建成功');
    emit('update:open', false);
    emit('created', String(res.id));
  } catch (error: any) {
    if (error?.errorFields) {
      return;
    }
    if (!error?.response && !error?.code) {
      message.error(error?.message || '创建失败');
    }
  } finally {
    createLoading.value = false;
  }
};

const handleCreateCancel = () => {
  emit('update:open', false);
};

onBeforeUnmount(() => {
  if (sourceProjectSearchTimer) {
    clearTimeout(sourceProjectSearchTimer);
    sourceProjectSearchTimer = null;
  }
});
</script>

<template>
  <Modal
    :open="props.open"
    title="新建单细胞分析项目"
    :confirm-loading="createLoading"
    :width="920"
    @update:open="(val: boolean) => emit('update:open', val)"
    @ok="handleCreateConfirm"
    @cancel="handleCreateCancel"
  >
    <div class="create-modal-content">
      <Form
        ref="createFormRef"
        :model="createForm"
        :rules="createFormRules"
        layout="vertical"
        class="create-form"
      >
        <FormItem label="项目编号" name="projectId">
          <Select
            v-model:value="createForm.projectId"
            :options="sourceProjectOptions"
            :loading="loadingSourceProjects"
            show-search
            allow-clear
            :filter-option="false"
            option-filter-prop="label"
            placeholder="输入项目编号搜索"
            :not-found-content="
              loadingSourceProjects ? '正在加载项目编号...' : '未发现可用项目编号'
            "
            @change="handleProjectChange"
            @search="handleSourceProjectSearch"
          />
          <div
            v-if="projectInfoResolveText"
            class="project-info-resolve"
            :class="`project-info-resolve-${projectInfoMatchType || 'loading'}`"
          >
            <div class="project-info-resolve-status">
              <Icon
                :icon="
                  resolvingProjectInfo
                    ? 'lucide:loader-circle'
                    : projectInfoMatchType === 'none'
                      ? 'lucide:alert-circle'
                      : 'lucide:database'
                "
              />
              <span>{{ projectInfoResolveText }}</span>
            </div>
            <Select
              v-if="projectInfoCandidates.length > 1"
              v-model:value="selectedProjectInfoId"
              class="project-info-resolve-select"
              :options="projectInfoCandidateOptions"
              placeholder="请选择项目信息记录"
              @change="handleProjectInfoCandidateChange"
            />
          </div>
        </FormItem>

        <FormItem label="项目名称" name="name">
          <Input
            v-model:value="createForm.name"
            placeholder="例如：PBMC 3K 单细胞分析"
            :maxlength="50"
            show-count
          />
        </FormItem>

        <FormItem label="样本物种" name="species">
          <Select
            v-model:value="createForm.species"
            :options="speciesOptions"
            placeholder="选择样本物种"
          />
        </FormItem>

        <FormItem label="平台类型" name="tissue">
          <Select
            v-model:value="createForm.tissue"
            :options="platformOptions"
            placeholder="选择平台类型"
          />
        </FormItem>

        <FormItem label="项目描述" name="description">
          <TextArea
            v-model:value="createForm.description"
            placeholder="可选，简要描述项目目的或备注信息"
            :rows="3"
            :maxlength="200"
            show-count
          />
        </FormItem>
      </Form>

      <aside class="prepare-panel">
        <div class="prepare-title">
          <Icon icon="lucide:clipboard-check" />
          创建前准备
        </div>
        <div class="prepare-list">
          <div class="prepare-item">
            <Icon icon="lucide:folder-kanban" />
            <span>每个样本目录包含 barcodes.tsv.gz、features.tsv.gz、matrix.mtx.gz。</span>
          </div>
          <div class="prepare-item">
            <Icon icon="lucide:file-bar-chart-2" />
            <span>可选上传 metrics_summary.csv 和 web_summary.html，用于展示测序统计。</span>
          </div>
          <div class="prepare-item">
            <Icon icon="lucide:table" />
            <span>创建后在数据导入步骤维护 sample 和 group 分组信息。</span>
          </div>
        </div>
        <div class="modal-workflow">
          <div class="modal-workflow-title">分析流程</div>
          <div class="modal-workflow-steps">
            <div
              v-for="step in props.workflowSteps"
              :key="step.label"
              class="modal-workflow-step"
            >
              <span>{{ step.index }}</span>
              {{ step.label }}
            </div>
          </div>
        </div>
      </aside>
    </div>
  </Modal>
</template>

<style scoped>
.create-modal-content {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 20px;
}

.create-form {
  padding-top: 8px;
}

.create-form :deep(.ant-form-item-label) {
  font-weight: 500;
}

.project-info-resolve {
  padding: 10px 12px;
  margin-top: 8px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.project-info-resolve-status {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  font-size: 12px;
  line-height: 1.5;
  color: var(--workbench-text-muted);
}

.project-info-resolve-status :deep(svg) {
  flex: none;
  margin-top: 2px;
  color: hsl(var(--primary));
}

.project-info-resolve-loading .project-info-resolve-status :deep(svg) {
  animation: project-info-spin 1s linear infinite;
}

.project-info-resolve-none {
  background-color: var(--workbench-warning-soft);
  border-color: var(--workbench-warning-border);
}

.project-info-resolve-none .project-info-resolve-status,
.project-info-resolve-none .project-info-resolve-status :deep(svg) {
  color: hsl(var(--warning));
}

.project-info-resolve-select {
  width: 100%;
  margin-top: 8px;
}

@keyframes project-info-spin {
  from {
    transform: rotate(0deg);
  }

  to {
    transform: rotate(360deg);
  }
}

.prepare-panel {
  padding: 16px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.prepare-title {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 12px;
  font-size: 15px;
  font-weight: 600;
  color: var(--workbench-text);
}

.prepare-title :deep(svg) {
  color: hsl(var(--primary));
}

.prepare-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.prepare-item {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  font-size: 12px;
  line-height: 1.6;
  color: var(--workbench-text-muted);
}

.prepare-item :deep(svg) {
  flex: none;
  margin-top: 3px;
  color: hsl(var(--primary));
}

.modal-workflow {
  padding-top: 14px;
  margin-top: 14px;
  border-top: 1px solid var(--workbench-border);
}

.modal-workflow-title {
  margin-bottom: 10px;
  font-size: 13px;
  font-weight: 600;
  color: var(--workbench-text);
}

.modal-workflow-steps {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.modal-workflow-step {
  display: flex;
  gap: 6px;
  align-items: center;
  min-width: 0;
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.modal-workflow-step span {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
  border-radius: 50%;
}

@media (max-width: 900px) {
  .create-modal-content {
    grid-template-columns: 1fr;
  }
}
</style>
