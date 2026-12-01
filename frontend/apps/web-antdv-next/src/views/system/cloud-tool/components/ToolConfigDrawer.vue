<script lang="ts" setup>
import type { AnalysisTool } from '#/api/analysis-tools';

import type {
  BasicInfoState,
  ExampleItem,
  InputFileItem,
  OutputItem,
  ParamItem,
} from './tool-config/types';

import { computed, ref, watch } from 'vue';

// @ts-ignore
import { Icon } from '@iconify/vue';
import {
  Button,
  Drawer,
  message,
  Space,
  TabPane,
  Tabs,
  Upload,
} from 'antdv-next';

import { updateCloudToolApi } from '#/api/analysis-tools';
import { triggerBlobDownload } from '#/shared';

import BasicInfoTab from './tool-config/BasicInfoTab.vue';
import ExampleDataTab from './tool-config/ExampleDataTab.vue';
import InputSchemaTab from './tool-config/InputSchemaTab.vue';
import OutputSchemaTab from './tool-config/OutputSchemaTab.vue';
import ParamSchemaTab from './tool-config/ParamSchemaTab.vue';
import {
  buildToolUpdatePayload,
  parseToolToConfigState,
} from './tool-config/types';

const props = defineProps<{
  open: boolean;
  tool: AnalysisTool | null;
}>();

const emit = defineEmits<{
  (e: 'saved'): void;
  (e: 'update:open', value: boolean): void;
}>();

const visible = computed({
  get: () => props.open,
  set: (v) => emit('update:open', v),
});

const loading = ref(false);
const activeTab = ref('basic');

const basicInfo = ref<BasicInfoState>({
  runner_type: 'r_script',
  script_path: '',
  guide_doc: '',
  video_url: '',
  env_type: '',
  env_config: {},
  is_long_running: false,
});
const exampleItems = ref<ExampleItem[]>([]);
const inputFiles = ref<InputFileItem[]>([]);
const paramItems = ref<ParamItem[]>([]);
const outputItems = ref<OutputItem[]>([]);
const outputRequiredAny = ref<string[][]>([]);

watch(
  () => props.tool,
  (tool) => {
    if (!tool) return;
    const parsed = parseToolToConfigState(tool);
    basicInfo.value = parsed.basicInfo;
    exampleItems.value = parsed.exampleItems;
    inputFiles.value = parsed.inputFiles;
    paramItems.value = parsed.paramItems;
    outputItems.value = parsed.outputItems;
    outputRequiredAny.value = parsed.outputRequiredAny;
  },
  { immediate: true },
);

const addInputFile = () => {
  inputFiles.value.push({
    key: '',
    label: '',
    required: true,
    extensions: '.txt, .csv',
  });
};

const removeInputFile = (index: number) => {
  inputFiles.value.splice(index, 1);
};

const addOutput = () => {
  outputItems.value.push({ key: '', path: '', type: 'echarts', title: '' });
};

const removeOutput = (index: number) => {
  outputItems.value.splice(index, 1);
};

const addExample = () => {
  exampleItems.value.push({
    key: '',
    name: '',
    url: '',
    description: '',
    fileName: '',
  });
};

const removeExample = (index: number) => {
  exampleItems.value.splice(index, 1);
};

const handleSave = async () => {
  if (!props.tool) return;

  const updateData = buildToolUpdatePayload({
    basicInfo: basicInfo.value,
    exampleItems: exampleItems.value,
    inputFiles: inputFiles.value,
    outputItems: outputItems.value,
    outputRequiredAny: outputRequiredAny.value,
    paramItems: paramItems.value,
  });

  loading.value = true;
  try {
    await updateCloudToolApi(props.tool.id, updateData);
    message.success('配置保存成功');
    emit('saved');
    visible.value = false;
  } catch (error) {
    message.error('保存失败');
    console.error(error);
  } finally {
    loading.value = false;
  }
};

const handleExportConfig = () => {
  const config = {
    version: '1.0',
    tool_title: props.tool?.title || 'unknown',
    exported_at: new Date().toISOString(),
    basic_info: basicInfo.value,
    input_files: inputFiles.value,
    param_items: paramItems.value,
    output_items: outputItems.value,
    output_required_any: outputRequiredAny.value,
    example_items: exampleItems.value,
  };

  const blob = new Blob([JSON.stringify(config, null, 2)], {
    type: 'application/json',
  });
  triggerBlobDownload(
    blob,
    `tool_config_${props.tool?.title || 'export'}_${new Date().toISOString().slice(0, 10)}.json`,
  );
  message.success('配置已导出');
};

const handleImportConfig = async (file: File) => {
  try {
    const text = await file.text();
    const config = JSON.parse(text);

    if (!config.version) {
      message.error('无效的配置文件格式');
      return false;
    }

    if (config.basic_info) {
      basicInfo.value = {
        runner_type: config.basic_info.runner_type || 'r_script',
        script_path: config.basic_info.script_path || '',
        guide_doc: config.basic_info.guide_doc || '',
        video_url: config.basic_info.video_url || '',
        env_type:
          config.basic_info.env_type === 'singularity'
            ? 'sif'
            : config.basic_info.env_type || '',
        env_config: config.basic_info.env_config || {},
        is_long_running: config.basic_info.is_long_running || false,
      };
    }

    if (config.input_files) inputFiles.value = config.input_files;
    if (config.param_items) paramItems.value = config.param_items;
    if (config.output_items) {
      outputItems.value = config.output_items;
      outputRequiredAny.value = config.output_required_any || [];
    }
    if (config.example_items) exampleItems.value = config.example_items;

    message.success(`配置已导入 (来自: ${config.tool_title || '未知'})`);
  } catch (error) {
    console.error('Import failed:', error);
    message.error('配置文件解析失败');
  }
  return false;
};
</script>

<template>
  <Drawer
    v-model:open="visible"
    :title="`配置: ${tool?.title || ''}`"
    width="960"
    :footer-style="{ textAlign: 'right' }"
    class="config-drawer"
  >
    <Tabs v-model:active-key="activeTab">
      <TabPane key="basic" tab="基本信息">
        <BasicInfoTab :basic-info="basicInfo" />
      </TabPane>

      <TabPane key="input" tab="输入文件">
        <InputSchemaTab
          :input-files="inputFiles"
          @add="addInputFile"
          @remove="removeInputFile"
        />
      </TabPane>

      <TabPane key="params" tab="参数配置">
        <ParamSchemaTab
          :active="visible && activeTab === 'params'"
          :param-items="paramItems"
        />
      </TabPane>

      <TabPane key="output" tab="输出配置">
        <OutputSchemaTab
          :output-items="outputItems"
          @add="addOutput"
          @remove="removeOutput"
        />
      </TabPane>

      <TabPane key="example" tab="示例数据">
        <ExampleDataTab
          :example-items="exampleItems"
          @add="addExample"
          @remove="removeExample"
        />
      </TabPane>
    </Tabs>

    <template #footer>
      <div class="footer-actions">
        <Space>
          <Button @click="handleExportConfig">
            <Icon icon="mdi:download" />
            导出 JSON
          </Button>
          <Upload
            :before-upload="handleImportConfig"
            :show-upload-list="false"
            accept=".json"
          >
            <Button>
              <Icon icon="mdi:upload" />
              导入 JSON
            </Button>
          </Upload>
        </Space>
        <Space>
          <Button @click="visible = false">取消</Button>
          <Button type="primary" :loading="loading" @click="handleSave">
            保存配置
          </Button>
        </Space>
      </div>
    </template>
  </Drawer>
</template>

<style scoped>
.config-drawer :deep(.ant-drawer-body) {
  padding: 16px 24px;
}

.footer-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}

:deep(.ant-tabs-content) {
  padding: 8px 0;
}

:deep(.ant-form-item) {
  margin-bottom: 16px;
}

:deep(.ant-table) {
  font-size: 13px;
}

:deep(.ant-table-thead > tr > th) {
  padding: 8px 12px;
  background: var(--workbench-surface-subtle);
}

:deep(.ant-table-tbody > tr > td) {
  padding: 6px 8px;
}
</style>
