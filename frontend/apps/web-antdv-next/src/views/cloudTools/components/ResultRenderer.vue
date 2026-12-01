<script lang="ts" setup>
/**
 * ResultRenderer - 结果可视化分发器（按当前激活 Tab 懒加载）
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue';

// @ts-ignore
import { Icon } from '@iconify/vue';
import {
  Button,
  Empty,
  message,
  Space,
  Spin,
  Table,
  TabPane,
  Tabs,
} from 'antdv-next';

import { getTaskFiles, getTaskFileUrl } from '#/api/analysis-tools';
import {
  fetchAuthenticatedBlob,
  fetchAuthenticatedJson,
  fetchAuthenticatedText,
} from '#/api/request';
import { triggerBlobDownload } from '#/shared';

import { parseResultTable as parseCSV } from './delimited-text';
import ResultChart from './ResultChart.vue';

interface OutputItem {
  key: string;
  path: string;
  title?: string;
  type: 'download' | 'echarts' | 'file' | 'image' | 'pdf' | 'table';
  visible?: boolean;
}

interface OutputConfig {
  outputs?: OutputItem[];
}

const props = defineProps<{
  config: null | OutputConfig;
  outputDir?: string;
  taskId?: string;
}>();

const loading = ref(false);
const activeKey = ref<string>('');
const outputData = ref<Record<string, unknown>>({});
const imageBlobUrls = ref<Record<string, string>>({});
const fetchErrors = ref<Record<string, string>>({});
const loadingKeys = ref<Record<string, boolean>>({});
const loadedKeys = ref<Set<string>>(new Set());
const availableFiles = ref<null | Set<string>>(null);
let fetchSequence = 0;

const outputTitleFallbacks: Record<string, string> = {
  boxplot: '分组箱线图',
  scores_table: '分化潜能评分表',
  umap_phenotype: 'UMAP 表型分布图',
  umap_potency: 'UMAP 潜能分布图',
  umap_relative: 'UMAP 相对评分图',
  umap_score: 'UMAP 评分分布图',
};

const fixMojibake = (value: string | undefined, key: string) => {
  if (!value || !/[ÃÂÅåæçèéäöü]/.test(value)) {
    return value || '';
  }
  if (outputTitleFallbacks[key]) {
    return outputTitleFallbacks[key];
  }
  try {
    const bytes = Uint8Array.from(value, (char) => char.charCodeAt(0) & 0xff);
    const decoded = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    return /[\u4e00-\u9fff]/.test(decoded) ? decoded : value;
  } catch {
    return value;
  }
};

const displayOutputs = computed(() =>
  (props.config?.outputs || [])
    .filter((output) => output.visible !== false)
    .map((output) => ({
      ...output,
      displayTitle: fixMojibake(output.title, output.key) || output.key,
    })),
);

const buildFileUrl = (filePath: string): string => {
  if (props.taskId) {
    return getTaskFileUrl(Number(props.taskId), filePath);
  }
  if (props.outputDir) {
    return `${props.outputDir}/${filePath}`;
  }
  return '';
};

const loadSingleOutput = async (
  output: OutputItem,
  currentSequence: number,
  force = false,
) => {
  if (currentSequence !== fetchSequence) return;
  if (!force && loadedKeys.value.has(output.key)) return;
  if (availableFiles.value && !availableFiles.value.has(output.path)) return;
  if (['download', 'file', 'pdf'].includes(output.type)) return;

  const url = buildFileUrl(output.path);
  if (!url) return;

  loadingKeys.value = { ...loadingKeys.value, [output.key]: true };
  delete fetchErrors.value[output.key];
  try {
    switch (output.type) {
      case 'echarts': {
        const data = await fetchAuthenticatedJson(url, { silentError: true });
        if (currentSequence !== fetchSequence) return;
        outputData.value = { ...outputData.value, [output.key]: data };
        loadedKeys.value.add(output.key);
        break;
      }
      case 'image': {
        const blob = await fetchAuthenticatedBlob(url, { silentError: true });
        if (currentSequence !== fetchSequence) return;
        if (!blob.type.startsWith('image/')) {
          throw new Error('服务器未返回图片，请刷新后重试');
        }
        const existingUrl = imageBlobUrls.value[output.key];
        if (existingUrl) URL.revokeObjectURL(existingUrl);
        imageBlobUrls.value = {
          ...imageBlobUrls.value,
          [output.key]: URL.createObjectURL(blob),
        };
        loadedKeys.value.add(output.key);
        break;
      }
      case 'table': {
        const text = await fetchAuthenticatedText(url, { silentError: true });
        if (currentSequence !== fetchSequence) return;
        outputData.value = {
          ...outputData.value,
          [output.key]: parseCSV(text || ''),
        };
        loadedKeys.value.add(output.key);
        break;
      }
    }
  } catch (error: any) {
    if (currentSequence !== fetchSequence) return;
    const status = error?.response?.status;
    if (status === 401) {
      fetchErrors.value[output.key] = '认证失败，请重新登录';
    } else if (status === 404) {
      fetchErrors.value[output.key] = '结果文件不存在';
    } else if (status) {
      fetchErrors.value[output.key] = `加载失败 (${status})`;
    } else {
      fetchErrors.value[output.key] =
        `加载失败 (${error?.message || '未知错误'})`;
    }
    console.error(`Fetch error for ${output.path}:`, error);
  } finally {
    if (currentSequence === fetchSequence) {
      loadingKeys.value = { ...loadingKeys.value, [output.key]: false };
    }
  }
};

const fetchOutputData = async () => {
  if ((!props.taskId && !props.outputDir) || !props.config?.outputs) return;

  const currentSequence = ++fetchSequence;
  loading.value = true;
  fetchErrors.value = {};
  outputData.value = {};
  loadingKeys.value = {};
  loadedKeys.value = new Set();
  for (const url of Object.values(imageBlobUrls.value)) {
    URL.revokeObjectURL(url);
  }
  imageBlobUrls.value = {};
  availableFiles.value = null;

  try {
    if (props.taskId) {
      const files = await getTaskFiles(Number(props.taskId));
      if (currentSequence !== fetchSequence) return;
      availableFiles.value = new Set(files.map((file) => file.name));
    }

    const firstKey = displayOutputs.value[0]?.key ?? '';
    activeKey.value = firstKey;

    const activeOutput = displayOutputs.value.find(
      (item) => item.key === firstKey,
    );
    if (activeOutput) {
      await loadSingleOutput(activeOutput, currentSequence, true);
    }
  } catch (error) {
    console.error('Failed to fetch output:', error);
    message.error('加载结果数据失败');
  } finally {
    if (currentSequence === fetchSequence) {
      loading.value = false;
    }
  }
};

const handleImageError = (key: string) => {
  const url = imageBlobUrls.value[key];
  if (url) URL.revokeObjectURL(url);
  delete imageBlobUrls.value[key];
  loadedKeys.value.delete(key);
  fetchErrors.value[key] = '图片无法解码，请重试';
};

const downloadFile = async (output: OutputItem) => {
  const path = buildFileUrl(output.path);
  if (!path) return;
  try {
    const blob = await fetchAuthenticatedBlob(path);
    triggerBlobDownload(blob, output.path.split('/').pop() || output.path);
  } catch (error: any) {
    message.error(error?.message || '下载失败');
  }
};

watch(activeKey, (key) => {
  if (!key) return;
  const output = displayOutputs.value.find((item) => item.key === key);
  if (output && !loadedKeys.value.has(key) && !loadingKeys.value[key]) {
    void loadSingleOutput(output, fetchSequence);
  }
});

watch(
  [() => props.taskId, () => props.outputDir, () => props.config],
  () => {
    if (props.taskId || props.outputDir) {
      fetchOutputData();
    }
  },
  { immediate: true },
);

onBeforeUnmount(() => {
  fetchSequence++;
  for (const url of Object.values(imageBlobUrls.value)) {
    URL.revokeObjectURL(url);
  }
  imageBlobUrls.value = {};
});
</script>

<template>
  <div class="result-renderer">
    <Spin :spinning="loading">
      <template v-if="displayOutputs.length">
        <Tabs v-model:active-key="activeKey" size="small">
          <TabPane
            v-for="output in displayOutputs"
            :key="output.key"
            :tab="output.displayTitle"
          >
            <Empty
              v-if="availableFiles && !availableFiles.has(output.path)"
              description="此结果未生成（取决于数据或所选参数），详情请查看任务日志"
            />
            <div v-else-if="fetchErrors[output.key]" class="error-state">
              <Icon icon="lucide:alert-circle" class="error-icon" />
              <span>{{ fetchErrors[output.key] }}</span>
              <Button @click="fetchOutputData">重试</Button>
            </div>
            <div v-else-if="output.type === 'echarts'" class="chart-container">
              <ResultChart
                :option="(outputData[output.key] as Record<string, any>) ?? null"
              />
            </div>
            <div v-else-if="output.type === 'image'" class="image-container">
              <img
                v-if="imageBlobUrls[output.key]"
                :src="imageBlobUrls[output.key]"
                :alt="output.displayTitle"
                class="result-image"
                @error="handleImageError(output.key)"
              />
              <Spin v-else />
            </div>
            <div v-else-if="output.type === 'table'" class="table-container">
              <Table
                v-if="outputData[output.key]"
                :columns="(outputData[output.key] as any)?.columns"
                :data-source="(outputData[output.key] as any)?.data"
                :scroll="{ y: 400 }"
                size="small"
                bordered
              />
              <Spin v-else-if="loadingKeys[output.key]" />
            </div>
            <div
              v-else-if="['download', 'file', 'pdf'].includes(output.type)"
              class="download-container"
            >
              <Space direction="vertical" align="center">
                <Icon icon="lucide:file-down" class="download-icon" />
                <Button type="primary" @click="downloadFile(output)">
                  <Icon icon="lucide:download" />
                  下载 {{ output.displayTitle }}
                </Button>
              </Space>
            </div>
          </TabPane>
        </Tabs>
      </template>

      <Empty v-else description="暂无结果配置" />
    </Spin>
  </div>
</template>

<style scoped>
.result-renderer {
  width: 100%;
  height: 100%;
  padding: 0 16px;
}

.chart-container {
  width: 100%;
  height: 400px;
}

.table-container {
  width: 100%;
  overflow: auto;
}

.download-container {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48px;
}

.download-icon {
  font-size: 64px;
  color: hsl(var(--primary));
  opacity: 0.6;
}

.image-container {
  display: flex;
  justify-content: center;
  width: 100%;
  padding: 16px;
  overflow: auto;
  background-color: var(--workbench-surface-subtle);
  border-radius: 8px;
}

.result-image {
  max-width: 100%;
  max-height: 600px;
  object-fit: contain;
  box-shadow: var(--workbench-shadow-card);
}

.error-state {
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: center;
  justify-content: center;
  padding: 32px;
  color: hsl(var(--destructive));
}

.error-icon {
  font-size: 48px;
}
</style>
