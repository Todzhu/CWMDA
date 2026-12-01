<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { Alert, Button, Image, Modal, Spin, Table, Tag, message } from 'antdv-next';
import { IconifyIcon } from '@vben/icons';
import type { FileItem } from '../types';
import { previewRdsApi } from '#/api/analysis-tools';
import { downloadMyDataFile, previewMyDataText } from '#/api/my-data';
import { formatFileSize, triggerBlobDownload } from '#/shared';

interface Props {
  open: boolean;
  file: FileItem | null;
}

const props = defineProps<Props>();
const emit = defineEmits(['update:open']);

const loading = ref(false);
const errorText = ref('');
const blobUrl = ref('');
const textContent = ref('');
const textTruncated = ref(false);
const totalSize = ref(0);
const rdsPreview = ref<null | {
  assays?: string[];
  columns: Array<{ examples: string | string[]; n_unique: number; name: string; type: string }>;
  n_cells: number;
  n_columns: number;
  n_genes: number;
}>(null);

const revokeBlobUrl = () => {
  if (blobUrl.value) {
    URL.revokeObjectURL(blobUrl.value);
    blobUrl.value = '';
  }
};

const resetPreviewState = () => {
  revokeBlobUrl();
  errorText.value = '';
  textContent.value = '';
  textTruncated.value = false;
  totalSize.value = 0;
  rdsPreview.value = null;
};

const fileExt = computed(() =>
  props.file?.name.split('.').pop()?.toLowerCase() || '',
);

const fileType = computed(() => {
  if (!props.file) return 'unknown';
  const ext = fileExt.value;
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp'].includes(ext)) return 'image';
  if (ext === 'pdf') return 'pdf';
  if (
    ['txt', 'md', 'csv', 'tsv', 'json', 'js', 'ts', 'py', 'r', 'sh', 'yaml', 'yml', 'sql', 'css', 'html', 'xml', 'log'].includes(ext)
  ) {
    return 'text';
  }
  if (['rds', 'rdata', 'rda', 'h5ad'].includes(ext)) return 'rds';
  return 'other';
});

const rdsColumns = [
  { title: 'Feature', dataIndex: 'name', width: 160 },
  { title: '类型', dataIndex: 'type', width: 100 },
  { title: '唯一值', dataIndex: 'n_unique', width: 90, align: 'center' as const },
  { title: '取值示例', dataIndex: 'examplesText', ellipsis: true },
];

const rdsRows = computed(() =>
  (rdsPreview.value?.columns || []).map((col) => ({
    ...col,
    key: col.name,
    examplesText: Array.isArray(col.examples) ? col.examples.join(', ') : col.examples,
  })),
);

const loadPreview = async () => {
  resetPreviewState();
  if (!props.open || !props.file || props.file.type !== 'file') return;

  const fileId = Number(props.file.id);
  const kind = fileType.value;
  if (kind === 'other' || kind === 'unknown') return;

  loading.value = true;
  try {
    if (kind === 'image' || kind === 'pdf') {
      const res = await downloadMyDataFile(fileId);
      const mimeType = kind === 'pdf' ? 'application/pdf' : undefined;
      const blob = mimeType ? new Blob([res as any], { type: mimeType }) : (res as Blob);
      blobUrl.value = URL.createObjectURL(blob);
    } else if (kind === 'text') {
      const preview = await previewMyDataText(fileId);
      textContent.value = preview.content;
      textTruncated.value = preview.truncated;
      totalSize.value = preview.total_size;
    } else if (kind === 'rds') {
      const previewData = await previewRdsApi(
        `/api/v1/sys/my-data/download/${fileId}`,
      );
      if (previewData && previewData.n_cells !== undefined) {
        rdsPreview.value = previewData;
      } else {
        errorText.value = '未能读取该单细胞文件元数据，请下载后查看';
      }
    }
  } catch (e: any) {
    errorText.value = e?.msg || e?.detail || e?.message || '文件预览加载失败';
  } finally {
    loading.value = false;
  }
};

watch(
  () => [props.open, props.file?.id],
  ([open]) => {
    if (open) {
      loadPreview();
    } else {
      resetPreviewState();
    }
  },
  { immediate: true },
);

onBeforeUnmount(() => {
  revokeBlobUrl();
});

const handleCancel = () => {
  emit('update:open', false);
};

const handleDownload = async () => {
  if (!props.file || props.file.type !== 'file') return;

  message.loading({ content: `正在准备下载 ${props.file.name}...`, key: 'download' });
  try {
    const res = await downloadMyDataFile(Number(props.file.id));
    const blob = res instanceof Blob ? res : new Blob([res as any]);
    triggerBlobDownload(blob, props.file.name);
    message.success({ content: '下载开始', key: 'download' });
  } catch (e: any) {
    message.error({ content: e.message || '下载失败', key: 'download' });
  }
};
</script>

<template>
  <Modal
    :open="open"
    :title="file?.name || '文件预览'"
    @cancel="handleCancel"
    :footer="null"
    width="860px"
    centered
    destroyOnClose
  >
    <Spin :spinning="loading">
      <div class="bg-muted/40 flex min-h-[320px] flex-col items-center justify-center rounded-lg p-4">
        <div v-if="errorText" class="text-center py-8">
          <Alert type="error" :message="errorText" show-icon class="mb-4" />
          <Button type="primary" @click="handleDownload">下载原文件</Button>
        </div>

        <!-- 图片预览 -->
        <div v-else-if="fileType === 'image' && blobUrl" class="w-full flex justify-center">
          <Image :src="blobUrl" :preview="true" height="460px" class="object-contain" />
        </div>

        <!-- PDF 预览 -->
        <div v-else-if="fileType === 'pdf' && blobUrl" class="w-full">
          <iframe :src="blobUrl" title="PDF Preview" class="bg-card h-[540px] w-full rounded border-0" />
        </div>

        <!-- 文本/代码/表格前段预览 -->
        <div v-else-if="fileType === 'text'" class="w-full">
          <div v-if="textTruncated" class="mb-2 flex items-center justify-between rounded bg-amber-500/10 px-3 py-1.5 text-xs text-amber-600 dark:text-amber-300">
            <span class="tabular-nums">仅预览前 256 KB 内容（文件总大小 {{ formatFileSize(totalSize) }}）</span>
            <Button type="link" size="small" @click="handleDownload">下载完整文件</Button>
          </div>
          <pre class="workbench-log-terminal h-[460px] w-full">{{ textContent }}</pre>
        </div>

        <!-- 单细胞 RDS/H5AD 元数据预览 -->
        <div v-else-if="fileType === 'rds' && rdsPreview" class="bg-card border-border w-full rounded-lg border p-4">
          <div class="tabular-nums mb-3 flex flex-wrap items-center gap-2">
            <Tag color="blue">{{ rdsPreview.n_cells.toLocaleString() }} 细胞</Tag>
            <Tag color="green">{{ rdsPreview.n_genes.toLocaleString() }} 基因</Tag>
            <Tag color="purple">{{ rdsPreview.n_columns }} Metadata 列</Tag>
            <Button type="link" size="small" class="ml-auto" @click="handleDownload">下载原文件</Button>
          </div>
          <Table
            :columns="rdsColumns"
            :data-source="rdsRows"
            :pagination="rdsRows.length > 8 ? { pageSize: 8, size: 'small' } : false"
            size="small"
            bordered
          />
        </div>

        <!-- 其他不支持在线预览的文件 -->
        <div v-else-if="!loading" class="py-10 text-center">
          <IconifyIcon
            icon="lucide:file"
            class="text-muted-foreground/50 mb-4 text-6xl"
          />
          <p class="text-muted-foreground mb-4">该文件类型暂不支持在线预览</p>
          <Button type="primary" @click="handleDownload">下载文件</Button>
        </div>
      </div>
    </Spin>
  </Modal>
</template>
