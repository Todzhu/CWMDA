<script lang="ts" setup>
/**
 * 分析工具通用使用页面 - 配置驱动版本
 *
 * 布局：左侧结果展示 / 右侧参数配置
 */
import type { AnalysisTool, TaskStatusResponse } from '#/api/analysis-tools';

import type { KnockoutCheckRequest } from './knockout-preflight';

import { computed, onBeforeUnmount, ref, toRaw, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';

import { Page } from '@vben/common-ui';
import { useTabs } from '@vben/hooks';

import { message, Spin, TabPane, Tabs } from 'antdv-next';

import {
  cancelTask,
  downloadAllTaskFiles,
  executeAnalysisTool,
  getAnalysisTool,
  getTaskFiles,
  getTaskInputData,
  getTaskStatus,
  preflightAnalysisTool,
  saveTaskFilesToMyData,
} from '#/api/analysis-tools';
import { fetchAuthenticatedBlob } from '#/api/request';
import { triggerBlobDownload } from '#/shared';
import { getAnalysisToolsPath, getTaskCenterPath } from '#/utils/route-helpers';

import DataFileSelector from './components/DataFileSelector.vue';
import DynamicForm from './components/DynamicForm.vue';
import ToolDetailHeader from './components/ToolDetailHeader.vue';
import ToolResultWorkspace from './components/ToolResultWorkspace.vue';
import {
  isKnockoutTool,
  useKnockoutPreflight,
  withKnockoutExampleGene,
} from './knockout-preflight';
import {
  getMetadataValueOptions,
  hasParameterValue,
  isParameterRequired,
  normalizeScTenifoldMetadataParameters,
} from './metadata-params';

const route = useRoute();
const router = useRouter();
const { setTabTitle } = useTabs();

const normalizeParamProperty = (rawItem: Record<string, any>) => {
  const item = { ...rawItem };
  const typeWidget = item.typeWidget;
  delete item.key;
  delete item.typeWidget;

  if (Array.isArray(typeWidget)) {
    item.type = item.type ?? typeWidget[0];
    item.widget = item.widget ?? typeWidget[1];
  }
  if (item.enum === '') {
    delete item.enum;
  } else if (typeof item.enum === 'string') {
    item.enum = item.enum
      .split(',')
      .map((value: string) => value.trim())
      .filter(Boolean);
  }
  return item;
};

const buildDefaultParams = (properties?: Record<string, any>) => {
  const defaults: Record<string, unknown> = {};
  for (const [key, prop] of Object.entries(properties || {})) {
    if (prop.default !== undefined) {
      defaults[key] = prop.default;
    }
  }
  return defaults;
};

const normalizeParamSchema = (rawSchema: unknown) => {
  if (!rawSchema) return null;

  let schema: any = rawSchema;
  if (typeof schema === 'string') {
    try {
      schema = JSON.parse(schema);
    } catch {
      return null;
    }
  }

  let sourceProperties = schema?.properties;
  if (!Array.isArray(sourceProperties) && Array.isArray(schema?.param_items)) {
    sourceProperties = schema.param_items;
  }

  if (Array.isArray(sourceProperties)) {
    const properties: Record<string, any> = {};
    const order: string[] = [];

    for (const rawItem of sourceProperties) {
      const key = rawItem?.key;
      if (!key) continue;
      properties[key] = normalizeParamProperty(rawItem);
      order.push(key);
    }

    return {
      ...schema,
      type: 'object',
      properties,
      order: Array.isArray(schema?.order) ? schema.order : order,
    };
  }

  if (sourceProperties && typeof sourceProperties === 'object') {
    const properties: Record<string, any> = {};
    const order = Array.isArray(schema?.order)
      ? schema.order.filter((key: string) => key in sourceProperties)
      : Object.keys(sourceProperties);

    for (const [key, rawItem] of Object.entries(sourceProperties)) {
      properties[key] = normalizeParamProperty(
        rawItem as Record<string, unknown>,
      );
    }

    return {
      ...schema,
      type: 'object',
      properties,
      order,
    };
  }

  return null;
};

// ========== 工具信息 ==========
const toolId = computed(() => Number(route.params.id));
const tool = ref<AnalysisTool | null>(null);
const loading = ref(false);
const analyzing = ref(false);
const activeTab = ref('data');
const showGuide = ref(true);

const hasOutputConfig = computed(() => {
  const config = tool.value?.output_config as null | {
    outputs?: Array<{ visible?: boolean }>;
  };
  return Boolean(config?.outputs?.some((item) => item?.visible !== false));
});

// ========== 表单与表头状态 ==========
const formParams = ref<Record<string, unknown>>({});
const currentHeaders = ref<Record<string, string[]>>({});
const dataFileSelectorRef = ref<InstanceType<typeof DataFileSelector>>();

const handleHeadersChange = (headers: Record<string, string[]>) => {
  currentHeaders.value = headers;
};

const dynamicParamSchema = computed(() => {
  if (!tool.value?.param_schema) return null;

  const normalizedSchema = normalizeParamSchema(toRaw(tool.value.param_schema));
  if (!normalizedSchema) return null;
  const schema = structuredClone(normalizedSchema);

  if (schema.properties) {
    for (const [, prop] of Object.entries(schema.properties) as any) {
      if (prop.widget === 'column_select') {
        const fileKey =
          prop.fileKey || tool.value.example_data?.[0]?.key || 'data_input';
        const headers =
          currentHeaders.value[fileKey] ||
          Object.values(currentHeaders.value).find(
            (items) => items.length > 0,
          ) ||
          [];

        if (headers.length > 0) {
          prop.type = 'string';
          prop.enum = headers;
          prop.widget = 'select';
        }
      }

      const preview = dataFileSelectorRef.value?.rdsPreview;
      if (preview?.columns && preview.columns.length > 0) {
        if (prop.widget === 'metadata_column_select') {
          const categoryCols = preview.columns
            .filter((col: any) => col.type === 'category')
            .map((col: any) => col.name);
          if (categoryCols.length > 0) {
            prop.type = 'string';
            prop.enum = categoryCols;
          }
        }
        if (prop.widget === 'metadata_value_select' && prop.depends_on) {
          const selectedCol = formParams.value[prop.depends_on] as string;
          if (selectedCol) {
            const colMeta = preview.columns.find(
              (col: any) => col.name === selectedCol,
            );
            const options = getMetadataValueOptions(colMeta);
            if (options.length > 0) {
              prop.type = 'string';
              prop.enum = options;
            }
          }
        }
      }
    }
  }
  return schema;
});

// ========== 结果状态 ==========
const hasResult = ref(false);
const taskFailed = ref(false);
const taskCancelled = ref(false);
const savingToMyData = ref(false);
const cancellingTask = ref(false);
const requestFailureStage = ref<'status' | 'submit' | null>(null);
const errorMessage = ref('');
const taskId = ref<string>('');
const outputDir = ref<string>('');
let isUnmounted = false;
let loadSession = 0;
let pollTimer: ReturnType<typeof setTimeout> | null = null;

const clearPollTimer = () => {
  if (pollTimer) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }
};

const resetWorkspaceState = () => {
  clearPollTimer();
  analyzing.value = false;
  activeTab.value = 'data';
  showGuide.value = true;
  formParams.value = {};
  currentHeaders.value = {};
  hasResult.value = false;
  taskFailed.value = false;
  taskCancelled.value = false;
  requestFailureStage.value = null;
  errorMessage.value = '';
  taskId.value = '';
  outputDir.value = '';
};

onBeforeUnmount(() => {
  isUnmounted = true;
  clearPollTimer();
});

// ========== Knockout 预检 ==========
const isKnockout = computed(() => isKnockoutTool(tool.value?.script_path));
const knockoutInput = computed(() => {
  const selector = dataFileSelectorRef.value;
  return {
    urls: selector?.getFileUrls?.() ?? {},
    ids: selector?.getFileIds?.() ?? {},
    loading: selector?.filesLoading ?? false,
  };
});

const preflightHint = computed(() => {
  if (knockoutInput.value.loading) {
    return '文件正在读取，完成后自动检查目标基因。';
  }
  if (!knockoutInput.value.urls.input && !knockoutInput.value.ids.input) {
    return '请选择输入文件，再填写目标基因进行检查。';
  }
  if (!String(formParams.value.ko_gene ?? '').trim()) {
    return '请在参数设置中填写目标基因；PBMC3K 示例推荐使用 LYZ。';
  }
  if (
    hasParameterValue(formParams.value.celltype_col) &&
    !hasParameterValue(formParams.value.celltype)
  ) {
    return '请选择目标细胞类型，或清空细胞类型列以检查全部细胞。';
  }
  return '输入变化后会自动重新检查。';
});

const preflightRequest = computed<KnockoutCheckRequest | null>(() => {
  if (!isKnockout.value || knockoutInput.value.loading) return null;
  const gene = String(formParams.value.ko_gene ?? '').trim();
  if (
    !gene ||
    (!knockoutInput.value.urls.input && !knockoutInput.value.ids.input)
  ) {
    return null;
  }
  if (
    hasParameterValue(formParams.value.celltype_col) &&
    !hasParameterValue(formParams.value.celltype)
  ) {
    return null;
  }
  const params: Record<string, unknown> = { ko_gene: gene };
  for (const key of [
    'celltype_col',
    'celltype',
    'min_cells',
    'max_cells',
    'nComp',
  ]) {
    if (formParams.value[key] !== undefined) {
      params[key] = formParams.value[key];
    }
  }
  return {
    toolId: toolId.value,
    data: {
      files: knockoutInput.value.ids,
      file_urls: knockoutInput.value.urls,
      file_contents: {},
      params,
    },
  };
});

const {
  result: preflightResult,
  status: preflightStatus,
  error: preflightError,
  ensureValid: ensurePreflight,
} = useKnockoutPreflight(preflightRequest, preflightAnalysisTool);

const handleExamplesLoaded = (examples: Array<{ url?: string }>) => {
  if (
    isKnockout.value &&
    examples.some((example) =>
      example.url?.endsWith(
        '/scRNA/scTenifoldKnk/data/pbmc3k_counts_demo.rds',
      ),
    )
  ) {
    formParams.value = withKnockoutExampleGene(formParams.value);
  }
};

// ========== API 调用 ==========
const fetchTool = async (targetToolId: number, session: number) => {
  loading.value = true;
  try {
    const fetchedTool = await getAnalysisTool(targetToolId);
    if (session !== loadSession || isUnmounted) return false;
    const normalizedParamSchema = normalizeScTenifoldMetadataParameters(
      fetchedTool.script_path,
      normalizeParamSchema(fetchedTool.param_schema),
    );
    tool.value = {
      ...fetchedTool,
      param_schema: normalizedParamSchema,
    };
    if (tool.value?.title) {
      document.title = `${tool.value.title} - ${import.meta.env.VITE_APP_TITLE}`;
      setTabTitle(tool.value.title);
    }
    if (tool.value?.param_schema?.properties) {
      formParams.value = buildDefaultParams(
        tool.value.param_schema.properties as Record<string, any>,
      );
    }
    return true;
  } catch (error) {
    if (session === loadSession && !isUnmounted) {
      message.error('获取工具信息失败');
    }
    console.error(error);
    return false;
  } finally {
    if (session === loadSession && !isUnmounted) {
      loading.value = false;
    }
  }
};

const submitAnalysis = async () => {
  const selector = dataFileSelectorRef.value;
  if (selector?.filesLoading) {
    message.warning('请等待输入文件加载完成');
    return;
  }
  const fileContents = selector?.getFileContents() ?? {};
  const fileUrls = selector?.getFileUrls?.() ?? {};
  const filesParam = selector?.getFileIds?.() ?? {};

  const inputSchema = tool.value?.input_schema as null | {
    files?: Array<{ key: string; label?: string; required?: boolean }>;
  };
  if (inputSchema?.files) {
    for (const file of inputSchema.files) {
      const hasFile = Boolean(
        filesParam[file.key] ||
          fileContents[file.key] ||
          fileUrls[file.key],
      );
      if (file.required && !hasFile) {
        message.warning(`请选择 ${file.label || file.key}`);
        return;
      }
    }
  }

  const paramSchema = tool.value?.param_schema as null | {
    properties?: Record<
      string,
      {
        maximum?: number;
        minimum?: number;
        required?: boolean;
        required_when?: string;
        title?: string;
        type?: string;
      }
    >;
    required?: string[];
  };
  if (paramSchema?.properties) {
    for (const [key, config] of Object.entries(paramSchema.properties)) {
      const value = formParams.value[key];
      if (
        isParameterRequired(key, config, formParams.value, paramSchema.required)
      ) {
        if (!hasParameterValue(value)) {
          message.warning(`${config.title || key} 是必填项`);
          return;
        }
      }
      if (
        (config.type === 'number' || config.type === 'integer') &&
        typeof value === 'number' &&
        !Number.isNaN(value)
      ) {
        if (config.minimum !== undefined && value < config.minimum) {
          message.warning(`${config.title || key} 不能小于 ${config.minimum}`);
          return;
        }
        if (config.maximum !== undefined && value > config.maximum) {
          message.warning(`${config.title || key} 不能大于 ${config.maximum}`);
          return;
        }
      }
    }
  }

  if (isKnockout.value && !(await ensurePreflight())) {
    activeTab.value = 'params';
    message.warning(
      preflightResult.value?.message ||
        preflightError.value ||
        preflightHint.value,
    );
    return;
  }

  const session = loadSession;
  analyzing.value = true;
  showGuide.value = false;
  hasResult.value = false;
  taskFailed.value = false;
  taskCancelled.value = false;
  requestFailureStage.value = null;
  errorMessage.value = '';
  message.loading('正在提交分析任务...', 0);
  let submitted = false;

  try {
    const response = await executeAnalysisTool(toolId.value, {
      files: filesParam,
      file_contents: fileContents,
      file_urls: fileUrls,
      params: formParams.value,
    });

    if (session !== loadSession || isUnmounted) return;
    taskId.value = String(response.task_id);
    submitted = true;
    message.destroy();

    if (response.is_long_running) {
      message.success('任务已提交，请在任务中心查看进度');
      analyzing.value = false;
      router.push(getTaskCenterPath(router));
      return;
    }

    message.loading('任务已提交，正在分析中...', 0);

    const pollStatus = async (
      attempt = 0,
    ): Promise<null | TaskStatusResponse> => {
      if (isUnmounted || taskCancelled.value || session !== loadSession) {
        return null;
      }
      const status = await getTaskStatus(response.task_id);
      if (isUnmounted || taskCancelled.value || session !== loadSession) {
        return null;
      }
      if (['cancelling', 'pending', 'running'].includes(status.status)) {
        const delayMs = Math.min(2000 + attempt * 500, 10_000);
        await new Promise<void>((resolve) => {
          pollTimer = setTimeout(() => {
            pollTimer = null;
            resolve();
          }, delayMs);
        });
        if (isUnmounted || taskCancelled.value || session !== loadSession) {
          return null;
        }
        return pollStatus(attempt + 1);
      }
      return status;
    };

    const finalStatus = await pollStatus();
    if (!finalStatus || isUnmounted || session !== loadSession) return;
    message.destroy();

    if (finalStatus.status === 'completed') {
      outputDir.value = finalStatus.output_dir || '';
      hasResult.value = true;
      message.success('分析完成！');
    } else if (finalStatus.status === 'cancelled') {
      taskCancelled.value = true;
      errorMessage.value = finalStatus.error_message || '任务已取消';
      message.info('任务已取消');
    } else {
      taskFailed.value = true;
      errorMessage.value = finalStatus.error_message || '分析失败，请重试';
      message.error(finalStatus.error_message || '分析失败，请重试');
    }
  } catch (error: any) {
    if (session !== loadSession || isUnmounted) return;
    message.destroy();
    requestFailureStage.value = submitted ? 'status' : 'submit';
    errorMessage.value =
      [error?.msg, error?.detail, error?.message].find(
        (value) => typeof value === 'string' && value.trim(),
      ) || '请求失败，请稍后重试';
    message.error(errorMessage.value);
    console.error(error);
  } finally {
    if (session === loadSession && !isUnmounted) {
      analyzing.value = false;
    }
  }
};

const handleCancelCurrentTask = async () => {
  if (!taskId.value) return;
  cancellingTask.value = true;
  try {
    await cancelTask(Number(taskId.value));
    clearPollTimer();
    taskCancelled.value = true;
    analyzing.value = false;
    errorMessage.value = '任务已取消';
    message.destroy();
    message.info('任务已取消');
  } catch (error: any) {
    message.error(error?.msg || error?.detail || '取消任务失败');
  } finally {
    cancellingTask.value = false;
  }
};

const handleSaveToMyData = async () => {
  if (!hasResult.value || !taskId.value) {
    return message.warning('请先完成分析');
  }
  savingToMyData.value = true;
  try {
    const res = await saveTaskFilesToMyData(Number(taskId.value));
    message.success(
      `已保存到我的数据「${res.folder_name}」（${res.saved_count} 个文件）`,
    );
  } catch (error: any) {
    message.error(error?.msg || error?.detail || '保存到我的数据失败');
  } finally {
    savingToMyData.value = false;
  }
};

const downloadResult = async () => {
  if (!hasResult.value || !taskId.value) {
    return message.warning('请先提交分析');
  }

  const numericTaskId = Number(taskId.value);
  message.loading({ content: '正在打包结果文件...', key: 'download' });

  try {
    // 优先调用后端单次 ZIP 打包接口（Stage 2 新增）
    const zipBlob = await downloadAllTaskFiles(numericTaskId);
    const safeTitle = (tool.value?.title || `task_${numericTaskId}`).replace(
      /[^\w\u4e00-\u9fa5-]+/g,
      '_',
    );
    triggerBlobDownload(zipBlob, `${safeTitle}_task_${numericTaskId}.zip`);
    message.success({ content: '结果打包下载完成', key: 'download' });
    return;
  } catch (zipError: any) {
    const status = zipError?.response?.status;
    // 若后端尚未重启导致 download-all 返回 404/405，优雅回退到逐个下载
    if (status && status !== 404 && status !== 405) {
      console.error('打包下载失败:', zipError);
      message.error({ content: '下载失败，请重试', key: 'download' });
      return;
    }
  }

  try {
    const outputs = await getTaskFiles(numericTaskId);
    if (!outputs.length) {
      message.info({ content: '暂无可下载的结果文件', key: 'download' });
      return;
    }
    for (const output of outputs) {
      const fileUrl = `/api/v1/sys/analysis-tools/tasks/${taskId.value}/files/${output.name}`;
      const blob = await fetchAuthenticatedBlob(fileUrl);
      triggerBlobDownload(blob, output.name);
      if (outputs.length > 1) {
        await new Promise((resolve) => setTimeout(resolve, 300));
      }
    }
    message.success({ content: '下载完成', key: 'download' });
  } catch (error) {
    console.error('下载失败:', error);
    message.error({ content: '下载失败，请重试', key: 'download' });
  }
};

const handleReset = () => {
  if (tool.value?.param_schema?.properties) {
    formParams.value = buildDefaultParams(
      tool.value.param_schema.properties as Record<string, any>,
    );
    message.success('参数已重置');
  }
};

const handleImportParams = () => {
  const input = document.createElement('input');
  input.type = 'file';
  input.accept = 'application/json';
  input.addEventListener('change', async (e: any) => {
    const file = e.target.files[0];
    if (!file) return;

    try {
      const text = await file.text();
      const json = JSON.parse(text);
      if (json && typeof json === 'object' && !Array.isArray(json)) {
        const schemaProps = tool.value?.param_schema?.properties as
          | Record<string, unknown>
          | undefined;
        const allowedKeys = schemaProps
          ? new Set(Object.keys(schemaProps))
          : null;
        const filtered = allowedKeys
          ? Object.fromEntries(
              Object.entries(json as Record<string, unknown>).filter(([k]) =>
                allowedKeys.has(k),
              ),
            )
          : (json as Record<string, unknown>);
        formParams.value = { ...formParams.value, ...filtered };
        message.success('参数导入成功');
      } else {
        message.error('参数文件必须为 JSON 对象');
      }
    } catch {
      message.error('参数文件格式错误');
    }
  });
  input.click();
};

const handleExportParams = () => {
  const data = JSON.stringify(formParams.value, null, 2);
  const blob = new Blob([data], { type: 'application/json' });
  triggerBlobDownload(
    blob,
    `${tool.value?.title || 'analysis'}_params_${Date.now()}.json`,
  );
  message.success('参数导出成功');
};

const loadTaskResult = async (taskIdFromUrl: number, session: number) => {
  try {
    const status = await getTaskStatus(taskIdFromUrl);
    if (session !== loadSession || isUnmounted) return;
    if (status.id !== taskIdFromUrl || status.tool_id !== toolId.value) {
      message.error('任务与当前工具不匹配');
      return;
    }
    if (status.status === 'completed') {
      taskId.value = String(taskIdFromUrl);
      outputDir.value = status.output_dir || '';
      hasResult.value = true;
      showGuide.value = false;

      try {
        const inputData = await getTaskInputData(taskIdFromUrl);
        if (session !== loadSession || isUnmounted) return;
        if (inputData.input_params) {
          formParams.value = inputData.input_params as Record<string, unknown>;
        }
        if (
          inputData.file_contents &&
          Object.keys(inputData.file_contents).length > 0
        ) {
          setTimeout(() => {
            if (session === loadSession && !isUnmounted) {
              dataFileSelectorRef.value?.setFileContents(
                inputData.file_contents,
              );
            }
          }, 100);
        }
      } catch (error) {
        console.error('加载任务输入数据失败:', error);
      }

      message.success('已加载任务结果');
    } else if (status.status === 'failed') {
      taskFailed.value = true;
      errorMessage.value = status.error_message || '任务执行失败';
      showGuide.value = false;
    }
    return true;
  } catch (error) {
    console.error('加载任务结果失败:', error);
  }
};

// 监听路由工具 ID 或 task_id 变化，避免组件复用时显示上一个工具的残留状态
watch(
  () => [route.params.id, route.query.task_id, route.query.task_name] as const,
  async ([rawId, taskIdParam, taskNameParam]) => {
    const nextId = Number(rawId);
    if (!Number.isFinite(nextId) || nextId <= 0) return;

    const session = ++loadSession;
    resetWorkspaceState();
    const ok = await fetchTool(nextId, session);
    if (!ok || session !== loadSession || isUnmounted) return;

    if (taskIdParam) {
      const matched = await loadTaskResult(Number(taskIdParam), session);
      if (
        matched &&
        session === loadSession &&
        taskNameParam &&
        typeof taskNameParam === 'string'
      ) {
        setTabTitle(taskNameParam);
        document.title = `${taskNameParam} - ${import.meta.env.VITE_APP_TITLE}`;
      }
    }
  },
  { immediate: true },
);
</script>

<template>
  <Page
    auto-content-height
    class="page-container"
    content-class="detail-page-content"
  >
    <Spin :spinning="loading" wrapper-class-name="detail-spin">
      <ToolDetailHeader
        :tool="tool"
        @back="router.push(getAnalysisToolsPath(router))"
      />

      <div class="main-content">
        <ToolResultWorkspace
          :analyzing="analyzing"
          :cancelling-task="cancellingTask"
          :error-message="errorMessage"
          :guide-doc="tool?.guide_doc"
          :has-output-config="hasOutputConfig"
          :has-result="hasResult"
          :output-config="tool?.output_config ?? null"
          :output-dir="outputDir"
          :request-failure-stage="requestFailureStage"
          :saving-to-my-data="savingToMyData"
          :show-guide="showGuide"
          :task-cancelled="taskCancelled"
          :task-failed="taskFailed"
          :task-id="taskId"
          @cancel-task="handleCancelCurrentTask"
          @download="downloadResult"
          @open-guide="showGuide = true"
          @open-task-center="router.push(getTaskCenterPath(router))"
          @preview-result="showGuide = false"
          @resubmit="submitAnalysis"
          @save-to-my-data="handleSaveToMyData"
        />

        <div class="control-panel">
          <Tabs v-model:active-key="activeTab" class="config-tabs">
            <TabPane key="data" tab="数据文件">
              <div class="config-section data-section">
                <DataFileSelector
                  :key="toolId"
                  ref="dataFileSelectorRef"
                  :schema="tool?.input_schema ?? null"
                  :example-data="tool?.example_data ?? null"
                  @headers-change="handleHeadersChange"
                  @examples-loaded="handleExamplesLoaded"
                  @next-step="activeTab = 'params'"
                />
              </div>
            </TabPane>

            <TabPane key="params" tab="参数设置">
              <div class="config-section params-section">
                <DynamicForm
                  v-model="formParams"
                  :collapsible="true"
                  :sticky-footer="true"
                  :submit-loading="
                    analyzing || (isKnockout && preflightStatus === 'checking')
                  "
                  :schema="(dynamicParamSchema as any) ?? null"
                  @reset="handleReset"
                  @import="handleImportParams"
                  @export="handleExportParams"
                  @submit="submitAnalysis"
                />
              </div>
            </TabPane>
          </Tabs>
        </div>
      </div>
    </Spin>
  </Page>
</template>

<style scoped>
@media (max-width: 1024px) {
  .main-content {
    flex-direction: column;
    height: auto;
    padding: 0 16px 24px;
  }

  .control-panel {
    flex: none;
    width: 100%;
    max-width: 100%;
  }
}

.page-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding-bottom: 0;
  overflow: hidden;
  background-color: var(--workbench-bg-layout) !important;
}

:deep(.detail-page-content) {
  display: flex;
  flex: 1;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  padding: 0 !important;
  overflow: hidden !important;
}

:deep(.detail-spin),
:deep(.ant-spin-nested-loading),
:deep(.ant-spin-container) {
  display: flex;
  flex: 1;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

.main-content {
  display: flex;
  flex: 1;
  gap: 16px;
  min-height: 0;
  padding: 0 16px 16px;
}

.control-panel {
  display: flex;
  flex: 0 0 620px;
  flex-direction: column;
  max-width: 620px;
  min-height: 0;
  overflow: hidden;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border-strong);
  border-radius: var(--radius-card);
}

.config-tabs {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

:deep(.config-tabs .ant-tabs-nav) {
  flex: none;
  padding: 0 16px;
  margin: 0;
  background-color: var(--workbench-surface-subtle);
  border-bottom: 1px solid var(--workbench-border);
}

:deep(.config-tabs .ant-tabs-content-holder) {
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

:deep(.config-tabs .ant-tabs-content) {
  flex: 1;
  height: 100%;
  min-height: 0;
}

:deep(.config-tabs .ant-tabs-tabpane) {
  height: 100%;
  min-height: 0;
}

:deep(.config-tabs .ant-tabs-tab) {
  padding: 11px 0;
  margin: 0 18px 0 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--workbench-text-muted);
  transition: color 160ms var(--ease-workbench);
}

:deep(.config-tabs .ant-tabs-tab:hover) {
  color: var(--workbench-text);
}

:deep(.config-tabs .ant-tabs-tab-active) {
  font-weight: 700;
}

:deep(.config-tabs .ant-tabs-tab-btn) {
  padding: 4px 6px;
  border-radius: var(--radius-control);
}

:deep(.config-tabs .ant-tabs-tab-active .ant-tabs-tab-btn) {
  color: var(--swiss-signal);
  background-color: transparent;
}

:deep(.config-tabs .ant-tabs-ink-bar) {
  display: block;
  height: 2px;
  background-color: var(--swiss-signal);
}

.config-section.data-section {
  height: 100%;
  padding: 18px 20px;
  overflow-y: auto;
  scrollbar-color: var(--workbench-border) transparent;
  scrollbar-width: thin;
}

.config-section.params-section {
  height: 100%;
  padding: 0;
  overflow: hidden;
}
</style>
